"""Start a real loopback HTTP service, exercise it, restart it, write evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]


def exchange(base, method, path, body=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(base + path, data=data, headers=headers, method=method)
    try:
        response = urlopen(request, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.loads(response.read()), dict(response.headers)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(db, log):
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    process = subprocess.Popen([sys.executable, "-m", "ticket_api", "--db", str(db), "--port", str(port)],
                               cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 15
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                log.flush()
                log.seek(0)
                details = log.read()[-8000:]
                raise RuntimeError("Service exited before readiness:\n" + details)
            try:
                status, body, _ = exchange(base, "GET", "/health")
                if status == 200 and body["status"] == "ok":
                    return process, base
            except (OSError, URLError, ValueError):
                pass
            time.sleep(.05)
        log.flush()
        log.seek(0)
        details = log.read()[-8000:]
        raise RuntimeError("Service did not become ready within 15 seconds:\n" + details)
    except BaseException:
        stop_server(process)
        raise


def stop_server(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def run():
    checks = []
    def check(name, condition, observed):
        checks.append({"name": name, "passed": bool(condition), "observed": observed})
        if not condition:
            raise AssertionError(name + ": " + str(observed))
    started = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix="ticket-api-http-") as folder:
        db = Path(folder) / "tickets.sqlite3"
        with (Path(folder) / "server.log").open("w+", encoding="utf-8") as log:
            process, base = start_server(db, log)
            try:
                item = {"title": "Synthetic smoke incident", "affected": 11, "downtime": True,
                        "critical_service": True, "service_state": "maintenance", "maintenance_approved": True}
                status, first, _ = exchange(base, "POST", "/tickets", item, "smoke-create-001")
                check("created_with_outage_priority", status == 201 and first["priority"] == "urgent",
                      {"status": status, "priority": first.get("priority")})
                status, replay, _ = exchange(base, "POST", "/tickets", item, "smoke-create-001")
                check("identical_retry_replayed_original", status == 200 and replay == first, {"status": status, "same_response": replay == first})
                status, conflict, _ = exchange(base, "POST", "/tickets", {**item, "affected": 1}, "smoke-create-001")
                check("same_key_different_payload_conflicts", status == 409 and conflict["error"]["code"] == "idempotency_conflict", {"status": status})
                status, bad, _ = exchange(base, "POST", "/tickets", {**item, "affected": True}, "smoke-invalid-001")
                check("boolean_not_accepted_as_integer", status == 422, {"status": status})
                path = "/tickets/" + first["id"]
                status, updated, _ = exchange(base, "PATCH", path, {"expected_version": 1, "changes": {"status": "in_progress", "downtime": False}})
                check("versioned_update_recomputes_priority", status == 200 and updated["version"] == 2 and updated["priority_reason"] == "approved_maintenance",
                      {"status": status, "version": updated.get("version"), "reason": updated.get("priority_reason")})
                status, stale, _ = exchange(base, "PATCH", path, {"expected_version": 1, "changes": {"affected": 0}})
                check("stale_write_rejected", status == 409 and stale["error"]["code"] == "version_conflict", {"status": status})
                status, audit, _ = exchange(base, "GET", path + "/audit")
                check("only_successful_changes_audited", status == 200 and len(audit["items"]) == 2 and audit["items"][-1]["before"] == first,
                      {"events": len(audit.get("items", []))})
                status, page, _ = exchange(base, "GET", "/tickets?status=in_progress&limit=1")
                check("filtered_list_contains_single_ticket", status == 200 and page["total"] == 1 and page["items"][0] == updated,
                      {"status": status, "total": page.get("total")})
            finally:
                stop_server(process)
            process, base = start_server(db, log)
            try:
                status, reopened, _ = exchange(base, "GET", path)
                check("restart_preserves_latest_record", status == 200 and reopened == updated, {"status": status, "version": reopened.get("version")})
                status, replay, _ = exchange(base, "POST", "/tickets", item, "smoke-create-001")
                check("restart_preserves_original_replay_receipt", status == 200 and replay == first, {"status": status, "version": replay.get("version")})
            finally:
                stop_server(process)
    return {"schema_version": 1, "project": "support-ticket-api", "kind": "developer_http_smoke",
            "status": "passed", "actual_http": True, "started_at": started,
            "finished_at": datetime.now(timezone.utc).isoformat(), "checks": checks,
            "environment": {"python": sys.version.split()[0], "fastapi": version("fastapi"),
                            "uvicorn": version("uvicorn"), "platform": sys.platform},
            "limits": ["Synthetic local data only", "No authentication or production deployment test",
                       "One local SQLite service; not a distributed load or reliability benchmark",
                       "This report is engineering evidence, not proof of independent learner work"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="evidence/http-smoke.json")
    args = parser.parse_args()
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        report = run()
    except Exception as error:
        detail = type(error).__name__ + ": " + str(error)
        # Replace an older successful report so it cannot describe this failed run.
        report = {"schema_version": 1, "project": "support-ticket-api",
                  "kind": "developer_http_smoke", "status": "failed",
                  "finished_at": datetime.now(timezone.utc).isoformat(), "error": detail}
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("HTTP smoke failed: " + detail, file=sys.stderr)
        return 1
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "checks": len(report["checks"]), "output": str(path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
