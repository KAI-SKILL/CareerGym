"""Explicit SQLite transactions keep tickets, replay receipts and audit atomic."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .models import TicketCreate, TicketPatch
from .rules import can_transition, classify


SCHEMA_VERSION = 1


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int, **details):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details


class Repository:
    def __init__(self, db_path):
        self.db_path = Path(db_path)

    @contextmanager
    def connection(self, write=False):
        con = sqlite3.connect(self.db_path, timeout=5, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                con.execute("BEGIN IMMEDIATE")
            yield con
            if write:
                con.commit()
        except BaseException:
            if con.in_transaction:
                con.rollback()
            raise
        finally:
            con.close()

    def initialize(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection(write=True) as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise RuntimeError("Unsupported database schema; keep the original file")
            con.execute("""CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY, payload_json TEXT NOT NULL,
                priority TEXT NOT NULL, priority_reason TEXT NOT NULL, status TEXT NOT NULL,
                version INTEGER NOT NULL CHECK(version >= 1),
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            con.execute("""CREATE TABLE IF NOT EXISTS idempotency (
                key TEXT PRIMARY KEY, request_hash TEXT NOT NULL,
                response_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
            con.execute("""CREATE TABLE IF NOT EXISTS audit (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT NOT NULL REFERENCES tickets(id),
                event_type TEXT NOT NULL, request_id TEXT NOT NULL,
                before_json TEXT, after_json TEXT NOT NULL, occurred_at TEXT NOT NULL)""")
            con.execute("CREATE INDEX IF NOT EXISTS audit_ticket ON audit(ticket_id, sequence)")
            con.execute("CREATE INDEX IF NOT EXISTS tickets_order ON tickets(created_at, id)")
            con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def health(self):
        with self.connection() as con:
            con.execute("SELECT 1 FROM tickets LIMIT 1").fetchone()
            return {"status": "ok", "schema_version": con.execute("PRAGMA user_version").fetchone()[0]}

    @staticmethod
    def _ticket(row):
        return {**json.loads(row["payload_json"]), "id": row["id"],
                "priority": row["priority"], "priority_reason": row["priority_reason"],
                "status": row["status"], "version": row["version"], "created_at": row["created_at"],
                "updated_at": row["updated_at"]}

    def _get(self, con, ticket_id):
        row = con.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise ServiceError("not_found", "Ticket does not exist", 404)
        return self._ticket(row)

    def get(self, ticket_id):
        with self.connection() as con:
            return self._get(con, ticket_id)

    @staticmethod
    def _audit(con, ticket_id, event_type, request_id, before, after, stamp):
        con.execute("INSERT INTO audit(ticket_id,event_type,request_id,before_json,after_json,occurred_at) VALUES(?,?,?,?,?,?)",
                    (ticket_id, event_type, request_id,
                     canonical(before) if before is not None else None, canonical(after), stamp))

    def create(self, item: TicketCreate, key: str, request_id: str):
        payload = item.model_dump()
        fingerprint = hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()
        with self.connection(write=True) as con:
            previous = con.execute("SELECT * FROM idempotency WHERE key=?", (key,)).fetchone()
            if previous:
                if previous["request_hash"] != fingerprint:
                    raise ServiceError("idempotency_conflict", "This key belongs to a different request", 409)
                return json.loads(previous["response_json"]), True
            ticket_id, stamp = uuid4().hex, now()
            priority, reason = classify(item)
            con.execute("INSERT INTO tickets VALUES(?,?,?,?,?,?,?,?)",
                        (ticket_id, canonical(payload), priority, reason, "open", 1, stamp, stamp))
            ticket = self._get(con, ticket_id)
            self._audit(con, ticket_id, "created", request_id, None, ticket, stamp)
            con.execute("INSERT INTO idempotency VALUES(?,?,?,?)",
                        (key, fingerprint, canonical(ticket), stamp))
            return ticket, False

    def patch(self, ticket_id: str, patch: TicketPatch, request_id: str):
        changes = patch.changes.model_dump(exclude_unset=True)
        with self.connection(write=True) as con:
            before = self._get(con, ticket_id)
            if before["version"] != patch.expected_version:
                raise ServiceError("version_conflict", "Read the current ticket before editing again", 409,
                                   current_version=before["version"])
            payload = {k: before[k] for k in TicketCreate.model_fields}
            payload.update({k: v for k, v in changes.items() if k != "status"})
            item = TicketCreate.model_validate(payload)
            status = changes.get("status", before["status"])
            if not can_transition(before["status"], status):
                raise ServiceError("transition_conflict", "Reopen a resolved ticket before work resumes", 409)
            normalized = {**item.model_dump(), "status": status}
            old_payload = {**{k: before[k] for k in TicketCreate.model_fields}, "status": before["status"]}
            if normalized == old_payload:
                raise ServiceError("no_change", "The request does not change any editable value", 409)
            priority, reason = classify(item)
            stamp = now()
            con.execute("UPDATE tickets SET payload_json=?,priority=?,priority_reason=?,status=?,version=version+1,updated_at=? WHERE id=? AND version=?",
                        (canonical(item.model_dump()), priority, reason, status, stamp, ticket_id, patch.expected_version))
            after = self._get(con, ticket_id)
            self._audit(con, ticket_id, "updated", request_id, before, after, stamp)
            return after

    def list(self, *, priority=None, status=None, limit=20, offset=0):
        clauses, values = [], []
        if priority:
            clauses.append("priority=?"); values.append(priority)
        if status:
            clauses.append("status=?"); values.append(status)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connection() as con:
            # Count and page share one read snapshot, even if another request writes.
            con.execute("BEGIN")
            total = con.execute("SELECT COUNT(*) FROM tickets" + where, values).fetchone()[0]
            rows = con.execute("SELECT * FROM tickets" + where + " ORDER BY created_at,id LIMIT ? OFFSET ?",
                               [*values, limit, offset]).fetchall()
            items = [self._ticket(row) for row in rows]
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def audit(self, ticket_id):
        with self.connection() as con:
            self._get(con, ticket_id)
            return {"items": [{"sequence": row["sequence"], "event_type": row["event_type"],
                    "request_id": row["request_id"], "before": json.loads(row["before_json"]) if row["before_json"] else None,
                    "after": json.loads(row["after_json"]), "occurred_at": row["occurred_at"]}
                    for row in con.execute("SELECT * FROM audit WHERE ticket_id=? ORDER BY sequence", (ticket_id,))]}
