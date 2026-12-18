# Shift Allocation with PostgreSQL 17

A reproducible local backend portfolio exercise: two synthetic organisations, three sites, employee allocations, stable assignment identities, authenticated object access, event replay and real concurrent contention for the final shift slot. FastAPI serves actual HTTP on **127.0.0.1**; psycopg 3 persists every allocation and its event receipt in one PostgreSQL transaction.

This is a course/AI-assisted baseline. Running supplied tests establishes observations about this version; independent authorship requires the unsolved change in [docs/independent-change.md](docs/independent-change.md), your own evidence and [MY_CONTRIBUTIONS.md](MY_CONTRIBUTIONS.md). No production usage, employment history or remote CI success is claimed.

## What the project demonstrates

| Concern | Concrete mechanism | Evidence |
|---|---|---|
| Persistence | Request-scoped real PG connection; service restart | HTTP creation, separate SQL read, same ID after restart |
| Atomicity | Allocation mutation and event receipt in one transaction | Real receipt NOT NULL failure; before/after both-table snapshots |
| Capacity | Lock stored shift row before counting active assignments | Two server requests meet a gate before competing; only one succeeds |
| Identity | Random local bearer tokens map to current server-side principal | Forged owner header fails; expired token fails |
| Object access | Stored shift → stored site → current principal grant | Other site/tenant and another employee receive 404 |
| Replay | Global `(source_system,event_id)`; principal/operation/payload match | Same authorized replay, changed payload conflict, revoked replay refusal |
| Stable lifecycle | Cancel/restore update the same row; strict version | Replay does not release twice; restore checks capacity |

`required_headcount` is demand; `capacity` is a hard upper bound. Demand 1/capacity 2 permits two active allocations. Demand 0 does not prohibit an allocation if capacity remains. A cancelled assignment retains its identity; creating it again is a conflict, and restoring it is an explicit operation.

## Run from an exported standalone folder

Requires Python 3.11+, PostgreSQL **17**, and a dedicated synthetic database owned by a non-superuser role. See [complete setup](docs/setup.md), including Windows PowerShell and Bash. Set `B8_PG_DSN` without printing credentials; never use an employer or production database.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
export B8_PG_DSN='host=127.0.0.1 port=5432 dbname=careergym_shift user=careergym_shift'
export B8_PG_SCHEMA='careergym_shift_demo'
# Configure the private PostgreSQL password file as documented in docs/setup.md.
.venv/bin/python tools/check_environment.py
.venv/bin/python tools/init_demo.py
.venv/bin/python tools/serve.py --port 8767
```

In another terminal in the same project folder, run `.venv/bin/python tools/demo_request.py create`. The client reads a private random token from `runtime/demo_tokens.json`; it never prints it. On Windows use `py -3 -m venv .venv`, then `.\.venv\Scripts\python.exe` for every project Python command. The 16-stage course handbook begins at the extracted CareerGym root, creates this folder and copies each reference file progressively.

For a finite automated run, no manually started API is required:

```bash
.venv/bin/python tools/verify.py
```

The verifier checks the environment, runs 25 contract/real-PG tests, reproduces the deliberately unsafe race in its own disposable schema, then starts owned API processes for real HTTP, rollback, permissions, lifecycle and concurrent tests. Runtime, logs and reports stay in ignored `runtime/` and `evidence/`. Verification overwrites a stale result with `running` first, and a missing database produces `environment_blocked` or a nonzero failure, never a SQLite fallback or skipped success. Per-command timeouts and server/database wait limits are finite. Tests create and drop only unique `careergym_shift_test_*` schemas; the demo schema is never reset automatically.

## Layout and reading order

- `shift_api/schema.sql`, `seed.py`: synthetic data, database constraints and generated identities.
- `models.py`, `auth.py`: strict input and server-side authorization.
- `service.py`: locked capacity, stable lifecycle and transactional event receipts.
- `app.py`: HTTP routes and safe errors; `tools/serve.py`: loopback launcher.
- `tests/`: independent expectations for input, PG constraints, atomicity and permissions.
- `tools/smoke.py`: real HTTP process/restart/gate evidence; `tools/unsafe_race.py`: isolated counterexample.
- `docs/`: [contract](docs/api-contract.md), [transaction design](docs/transaction-design.md), [testing](docs/testing.md), [delivery](docs/delivery.md), [requirement coverage](docs/coverage.md).
- `.github/workflows/ci.yml`: Ubuntu PostgreSQL17 service workflow. Its existence is not evidence it has run on GitHub.

## Limits that affect interpretation

The bearer-token mechanism is **local teaching authentication**, not OAuth, OIDC, production identity management, TLS or a tenant-isolation certification. The schema owner can issue direct SQL that bypasses application capacity locking; all application writers follow the lock protocol, and the unsafe lab makes that boundary visible. Production deployment would need a deliberate database privilege strategy, operational identity provider, secret handling, migrations, operational monitoring and threat review.

There is no historic-data migration, pagination/10,000-row benchmark, employee time-overlap calendar, external event ingestion, cloud deployment or atomic cross-shift transfer. See coverage rather than treating this project as all 120 original requirements complete. No Windows or remote GitHub run is inferred from a Linux local run.

Use [GitHub delivery instructions](docs/github.md) and retain honest attribution. Source documentation and retrieval dates are in [sources.json](sources.json).
