from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from fastapi.testclient import TestClient
from ticket_api.app import create_app
from ticket_api.models import TicketCreate, TicketPatch
from ticket_api.repository import Repository


def sample(**changes):
    return {"title": "Synthetic warehouse service incident", "affected": 10,
            "downtime": False, **changes}


class APITests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="ticket-api-")
        self.db = Path(self.folder.name) / "tickets.sqlite3"
        self.app = create_app(self.db)
        self.client = TestClient(self.app).__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.folder.cleanup()

    def create(self, key="test-key-001", **changes):
        return self.client.post("/tickets", json=sample(**changes), headers={"Idempotency-Key": key})

    def patch(self, ticket, changes, expected=None):
        return self.client.patch("/tickets/" + ticket["id"], json={
            "expected_version": ticket["version"] if expected is None else expected, "changes": changes})

    def test_health_and_openapi(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok", "schema_version": 1})
        doc = self.client.get("/openapi.json").json()
        self.assertIn("patch", doc["paths"]["/tickets/{ticket_id}"])

    def test_create_read_and_one_audit_event(self):
        response = self.create()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.headers["Idempotency-Replayed"], "false")
        ticket = response.json()
        self.assertEqual((ticket["priority"], ticket["version"], ticket["status"]), ("high", 1, "open"))
        self.assertEqual(self.client.get(response.headers["Location"]).json(), ticket)
        audit = self.client.get(response.headers["Location"] + "/audit").json()["items"]
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["after"], ticket)
        self.assertEqual(audit[0]["request_id"], response.headers["X-Request-ID"])

    def test_same_key_same_normalized_request_replays_once(self):
        first = self.create()
        replay = self.create(title="  Synthetic warehouse service incident  ", critical_service=False)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.headers["Idempotency-Replayed"], "true")
        self.assertEqual(first.json(), replay.json())
        self.assertEqual(self.client.get("/tickets").json()["total"], 1)
        self.assertEqual(len(self.client.get(first.headers["Location"] + "/audit").json()["items"]), 1)

    def test_same_key_different_request_conflicts_without_write(self):
        ticket = self.create().json()
        denied = self.create(affected=9)
        self.assertEqual(denied.status_code, 409)
        self.assertEqual(denied.json()["error"]["code"], "idempotency_conflict")
        self.assertEqual(self.client.get("/tickets/" + ticket["id"]).json(), ticket)

    def test_idempotency_receipt_remains_original_after_update(self):
        first = self.create().json()
        updated = self.patch(first, {"status": "in_progress"}).json()
        self.assertEqual(updated["version"], 2)
        self.assertEqual(self.create().json(), first)
        self.assertEqual(self.client.get("/tickets/" + first["id"]).json(), updated)

    def test_create_requires_valid_idempotency_key(self):
        for headers in ({}, {"Idempotency-Key": "short"}, {"Idempotency-Key": "spaces not allowed"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.client.post("/tickets", json=sample(), headers=headers).status_code, 422)
        self.assertEqual(self.client.get("/tickets").json()["total"], 0)

    def test_input_types_do_not_coerce(self):
        for changes in ({"affected": True}, {"affected": 10.0}, {"affected": "10"},
                        {"affected": -1}, {"downtime": 1}, {"critical_service": "false"},
                        {"maintenance_approved": "yes"}, {"service_state": "unknown"},
                        {"title": " "}, {"unknown_field": 1}):
            with self.subTest(changes=changes):
                self.assertEqual(self.create(**changes).status_code, 422)
        self.assertEqual(self.client.get("/tickets").json()["total"], 0)

    def test_priority_policy_has_independent_boundary_cases(self):
        cases = [({"affected": 9}, ("normal", "normal")),
                 ({"affected": 10}, ("high", "affected_threshold")),
                 ({"affected": 0, "critical_service": True}, ("high", "critical_service")),
                 ({"affected": 10, "critical_service": True}, ("high", "critical_service")),
                 ({"affected": 10, "service_state": "maintenance", "maintenance_approved": True}, ("normal", "approved_maintenance")),
                 ({"affected": 10, "service_state": "maintenance", "maintenance_approved": False}, ("high", "affected_threshold")),
                 ({"affected": 2, "downtime": True, "service_state": "maintenance", "maintenance_approved": True}, ("urgent", "downtime")),
                 ({"affected": 0, "service_state": "maintenance", "maintenance_approved": True}, ("normal", "normal"))]
        for index, (changes, expected) in enumerate(cases):
            with self.subTest(changes=changes):
                ticket = self.create(key=f"policy-key-{index:03}", **changes).json()
                self.assertEqual((ticket["priority"], ticket["priority_reason"]), expected)

    def test_stale_version_does_not_overwrite_or_append_audit(self):
        first = self.create().json()
        second = self.patch(first, {"status": "in_progress", "affected": 3}).json()
        denied = self.patch(first, {"downtime": True})
        self.assertEqual(denied.status_code, 409)
        self.assertEqual(denied.json()["error"]["details"]["current_version"], 2)
        self.assertEqual(self.client.get("/tickets/" + first["id"]).json(), second)
        self.assertEqual(len(self.client.get("/tickets/" + first["id"] + "/audit").json()["items"]), 2)

    def test_update_recomputes_priority_and_audit_preserves_before(self):
        first = self.create().json()
        response = self.patch(first, {"downtime": True})
        second = response.json()
        self.assertEqual(second["priority"], "urgent")
        audit = self.client.get("/tickets/" + first["id"] + "/audit").json()["items"]
        self.assertEqual(audit[-1]["before"], first)
        self.assertEqual(audit[-1]["after"], second)
        self.assertEqual(audit[-1]["request_id"], response.headers["X-Request-ID"])

    def test_patch_contract_rejects_empty_null_unknown_and_coercion(self):
        ticket = self.create().json()
        for body in ({"expected_version": 1, "changes": {}},
                     {"expected_version": 1, "changes": {"title": None}},
                     {"expected_version": True, "changes": {"affected": 2}},
                     {"expected_version": 1, "changes": {"affected": True}},
                     {"expected_version": 1, "changes": {"id": "forged"}},
                     {"expected_version": 1, "changes": {"title": " "}}):
            with self.subTest(body=body):
                self.assertEqual(self.client.patch("/tickets/" + ticket["id"], json=body).status_code, 422)
        self.assertEqual(self.client.get("/tickets/" + ticket["id"]).json(), ticket)

    def test_noop_and_invalid_lifecycle_transitions_do_not_create_versions(self):
        first = self.create().json()
        self.assertEqual(self.patch(first, {"status": "open"}).status_code, 409)
        resolved = self.patch(first, {"status": "resolved"}).json()
        self.assertEqual(self.patch(resolved, {"status": "in_progress"}).status_code, 409)
        reopened = self.patch(resolved, {"status": "open"}).json()
        self.assertEqual((reopened["status"], reopened["version"]), ("open", 3))

    def test_filter_and_pagination_are_stable(self):
        first = self.create(key="list-key-001", affected=1).json()
        second = self.create(key="list-key-002", downtime=True).json()
        self.create(key="list-key-003", affected=20)
        self.patch(first, {"status": "resolved"})
        self.assertEqual(self.client.get("/tickets?priority=urgent").json()["items"][0]["id"], second["id"])
        self.assertEqual(self.client.get("/tickets?status=resolved").json()["total"], 1)
        page = self.client.get("/tickets?limit=1&offset=1").json()
        self.assertEqual((page["total"], len(page["items"]), page["items"][0]["id"]), (3, 1, second["id"]))
        self.assertEqual(self.client.get("/tickets?limit=101").status_code, 422)
        self.assertEqual(self.client.get("/tickets?priority=urgent%27%20OR%201=1").status_code, 422)

    def test_not_found_and_invalid_path(self):
        self.assertEqual(self.client.get("/tickets/" + "a" * 32).status_code, 404)
        self.assertEqual(self.client.get("/tickets/not-a-ticket").status_code, 422)
        self.assertEqual(self.client.get("/tickets/" + "a" * 32 + "/audit").status_code, 404)

    def test_title_sql_text_is_data_not_a_command(self):
        title = "Synthetic '); DROP TABLE tickets; --"
        response = self.create(title=title)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.get(response.headers["Location"]).json()["title"], title)
        self.assertEqual(self.client.get("/tickets").json()["total"], 1)

    def test_reopen_keeps_records_and_replay_receipt(self):
        ticket = self.create().json()
        with TestClient(create_app(self.db)) as reopened:
            self.assertEqual(reopened.get("/tickets/" + ticket["id"]).json(), ticket)
            response = reopened.post("/tickets", json=sample(), headers={"Idempotency-Key": "test-key-001"})
            self.assertEqual((response.status_code, response.json()), (200, ticket))

    def test_audit_failure_rolls_back_ticket_and_receipt(self):
        with sqlite3.connect(self.db) as con:
            con.execute("CREATE TRIGGER reject_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.app.state.repository.create(TicketCreate(**sample()), "rollback-key", "trace-rollback")
        with sqlite3.connect(self.db) as con:
            for table in ("tickets", "idempotency", "audit"):
                self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_simultaneous_same_key_creates_one_ticket(self):
        repo = self.app.state.repository
        barrier = threading.Barrier(2)
        def invoke(index):
            barrier.wait(timeout=5)
            return repo.create(TicketCreate(**sample()), "concurrent-key", f"trace-{index}")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(invoke, range(2)))
        self.assertEqual(results[0][0], results[1][0])
        self.assertEqual(sorted(replayed for _, replayed in results), [False, True])
        self.assertEqual(repo.list()["total"], 1)

    def test_simultaneous_updates_only_one_expected_version_wins(self):
        repo = self.app.state.repository
        ticket = self.create().json()
        barrier = threading.Barrier(2)
        def invoke(number):
            barrier.wait(timeout=5)
            try:
                return repo.patch(ticket["id"], TicketPatch(expected_version=1, changes={"affected": number}), "update-race")["version"]
            except Exception as error:
                return getattr(error, "code", type(error).__name__)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(invoke, (3, 4)))
        self.assertCountEqual(results, [2, "version_conflict"])
        self.assertEqual(len(repo.audit(ticket["id"])["items"]), 2)


if __name__ == "__main__":
    unittest.main()
