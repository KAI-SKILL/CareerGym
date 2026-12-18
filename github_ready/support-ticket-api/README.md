# Support Ticket API — reproducible backend portfolio exercise

A local FastAPI service with strict request contracts, deterministic ticket priority, SQLite persistence, create-request replay, optimistic version checks and transactional audit events. The data and business scenario are synthetic. This is a guided course reference; independent contribution is recorded separately in [AUTHORSHIP.md](AUTHORSHIP.md).

## What a reviewer can inspect

- POST /tickets creates one ticket and an audit event atomically. Repeating the same Idempotency-Key with the same normalized request returns the original response; a changed request returns 409.
- PATCH /tickets/{id} requires expected_version. A stale request cannot silently overwrite a newer edit. Valid edits recompute priority and persist the before/after audit event in the same transaction.
- Strict Pydantic input rejects bool-as-integer, string-as-number, missing fields and unknown fields. Service state and processing status are separate concepts.
- The priority rules preserve outage precedence, the ten-person boundary, critical-service precedence and approved-maintenance downgrade.
- Unit/in-process HTTP checks cover rejection and rollback. A separate smoke script starts a real loopback HTTP server and restarts it against the same database.

## Run from this repository

Python 3.11 or newer is required. Exact dependency versions are in requirements.txt. They are the versions used by the provided developer check, not a promise that future dependency updates are safe. No CareerGym runtime is needed after the project is exported.

Windows PowerShell:

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tools\smoke.py --output evidence\http-smoke.json
.\.venv\Scripts\python.exe -m ticket_api --db runtime\tickets.sqlite3 --port 8000
```

POSIX:

```sh
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tools/smoke.py --output evidence/http-smoke.json
.venv/bin/python -m ticket_api --db runtime/tickets.sqlite3 --port 8000
```

The smoke script replaces its output report on every completed run: success writes status=passed, failure writes status=failed and returns a nonzero exit code. Startup failures include the process log. Generated evidence and course backups stay outside Git by default; publish only a reviewed evidence summary.

The final command keeps the server running. Open http://127.0.0.1:8000/docs, or use a **second terminal in this project directory**:

```powershell
.\.venv\Scripts\python.exe tools\demo_client.py --base-url http://127.0.0.1:8000 --output evidence\manual-demo.json
```

On POSIX replace the interpreter with .venv/bin/python and use forward slashes. The demo client creates a synthetic ticket, reads its current version, updates it if still open and reads the audit trail. Repeating it uses the same create key and does not create another ticket. Ctrl+C stops the manually launched server. Restarting with the same --db preserves data; do not delete the database as a normal recovery step.

## HTTP contract

| Route | Contract |
|---|---|
| GET /health | Reads the actual SQLite database and schema version |
| POST /tickets | Required Idempotency-Key header: 8–128 letters, digits, dot, underscore or hyphen; returns 201 first create, 200 exact logical replay |
| GET /tickets | priority/status filters; limit 1–100; nonnegative offset; deterministic created_at/id order |
| GET /tickets/{id} | Current persisted record; valid unknown ID is 404 |
| PATCH /tickets/{id} | expected_version plus nonempty changes; 409 for stale version, no-op or forbidden lifecycle transition |
| GET /tickets/{id}/audit | Ordered successful create/update events with before/after snapshots |

Validation errors return 422. Domain conflicts use an error object with code/message/details. The X-Request-ID response header links successful writes to audit events. A replay receipt is the **original creation response** even if the ticket was edited afterwards; GET the ticket to obtain its current version.

Processing states are open, in_progress and resolved. A resolved ticket must move to open before moving to in_progress. An explicit null change is not omission. The API does not expose arbitrary SQL, database file paths or server exception text.

## Structure

| Path | Responsibility |
|---|---|
| ticket_api/models.py | Strict input and update contract |
| ticket_api/rules.py | Priority and lifecycle decisions |
| ticket_api/repository.py | Parameterized SQL, explicit transactions, replay receipts and audit |
| ticket_api/app.py | HTTP routes, status codes and request correlation |
| ticket_api/__main__.py | Loopback-only server entry point |
| tests/ | Contract, policy, repository and HTTP regressions |
| tools/smoke.py | Actual TCP service start, failure checks and restart evidence |
| docs/ | Requirements, delivery criteria, independent change and contribution record |

## Delivery and independent work

Follow [the delivery criteria](docs/acceptance.md). The complete build procedure is in [README.zh-CN.md](README.zh-CN.md); the course handbook additionally applies source files one stage at a time. The next independent requirement is [duplicate-ticket merge](docs/independent-change.md); its answer is not supplied. Preserve the guided baseline, then make separate commits for your own change, failing test, fix and documentation. A copied reference alone is a learning exercise, not an independently built commercial system.

## Limits

This is a single-user local learning service. It has no authentication, object-level authorization, TLS, tenant isolation, request-rate controls or production deployment. It uses SQLite, not PostgreSQL; two local threaded write checks do not establish distributed consistency, capacity allocation or throughput. Offset pagination can shift across separate requests when records are added. The idempotency receipt store is retained indefinitely here; retention, quotas and cleanup require an explicit later policy. No production impact or measured business savings are claimed.

Reference documentation is listed in docs/sources.md. Development verification must state its actual platform and revision; commands shown for Windows are not evidence of Windows execution.
