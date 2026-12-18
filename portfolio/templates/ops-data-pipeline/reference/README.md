# Auditable operations data pipeline

A reproducible **synthetic-data learning project**: validate CSV files, quarantine bad records, transactionally load versioned orders into SQLite, and produce a current-state SQL report with source and query fingerprints.

This is a provider-authored reference for guided building. It is not evidence that the repository owner independently designed the pipeline or delivered it for a real employer. Read [AUTHORSHIP.md](AUTHORSHIP.md) and record your own tested changes before using it as an independently developed portfolio project.

## Business question

An operations analyst receives corrected order exports. How much paid order value is currently recorded, which rows were rejected, and can another person reproduce the result without double-counting a rerun?

- Grain: one current order, identified by `order_id`; larger integer `revision` replaces the current state while old accepted versions remain.
- Amounts: integer NZD cents. Only current `paid` orders contribute paid value; a zero-valued paid order still counts. `refunded` means fully refunded, not an additional negative order.
- Batch contract: **one source; SHA-256 of exact file bytes is the batch identity**. Renaming a file does not create another batch. This is intentionally narrower than a multi-source `(source_system,batch_id)` protocol.
- A same-order, same-revision, different-payload conflict rolls back the whole batch. Row field errors and unknown customers are quarantined with source lines.

## Run on Windows PowerShell

Open the project folder in a terminal; Python 3.11+ is required. No third-party packages, GPU or database server are needed.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m ops_pipeline inspect --input data/orders_initial.csv
.\.venv\Scripts\python.exe -m ops_pipeline init --db artifacts/ops.db --customers data/customers.csv
.\.venv\Scripts\python.exe -m ops_pipeline ingest --db artifacts/ops.db --input data/orders_initial.csv
.\.venv\Scripts\python.exe -m ops_pipeline report --db artifacts/ops.db --out artifacts/report-initial
Start-Process artifacts/report-initial/index.html
```

Use the virtual environment's executable directly; activation and PowerShell execution-policy changes are unnecessary. On Linux/macOS use `python3 -m venv .venv`, then replace `.\.venv\Scripts\python.exe` with `./.venv/bin/python`.

The initial report has 7 current orders, 4 paid orders, 23,500 cents paid value and 4 quarantined rows. Three bad rows fail field checks; the otherwise well-formed unknown-customer row fails registry checking.

## Replay, fail, and revise

```powershell
.\.venv\Scripts\python.exe -m ops_pipeline ingest --db artifacts/ops.db --input data/orders_initial.csv
.\.venv\Scripts\python.exe -m ops_pipeline ingest --db artifacts/ops.db --input data/orders_conflict.csv
$LASTEXITCODE
.\.venv\Scripts\python.exe -m ops_pipeline summary --db artifacts/ops.db
.\.venv\Scripts\python.exe -m ops_pipeline ingest --db artifacts/ops.db --input data/orders_corrections.csv
.\.venv\Scripts\python.exe -m ops_pipeline report --db artifacts/ops.db --out artifacts/report-corrected
.\.venv\Scripts\python.exe -m ops_pipeline verify --db artifacts/ops.db
```

Replay returns `already_ingested`. The intentional conflict exits **2** and the whole attempted batch is rolled back; paid value remains 23,500. Corrections update three existing orders and insert one: current paid value becomes **21,400**, with **8 current / 5 paid** orders. Existing report directories are never overwritten; choose a new output name.

## Verify before delivery

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tools/verify_project.py
```

The finite verification script actually invokes the CLI ten times in a fresh temporary database, including expected failure and replay, then writes `artifacts/verification/latest.json` and a rendered HTML report. Those files are generated evidence, not stored success declarations. Tests cover rollback, historical revisions, malformed CSV, strict cents, zero-paid customers, formula-text handling and HTML escaping. The GitHub Actions workflow is configured for Ubuntu/Windows and Python 3.11/3.12; only a completed remote run proves those CI combinations passed.

## Repository layout

- `ops_pipeline/contract.py`: CSV and value contract.
- `ops_pipeline/schema.sql`, `storage.py`: customer registry, version ledger, current pointers, runs and quarantine.
- `ops_pipeline/daily.sql`, `customers.sql`: visible SQL report definitions.
- `ops_pipeline/reporting.py`: consistent read snapshot, report bundle, integrity verification.
- `ops_pipeline/__main__.py`: finite commands and explicit exit codes.
- `data/`: invented, hand-checkable fixtures and provenance.
- `tests/`: executable failure and regression cases.
- `tools/verify_project.py`: fresh-directory delivery smoke run.
- `docs/`: contract, acceptance, independent change, evidence and contribution record.

## What this project does not prove

No production deployment, real customer usage, revenue improvement, large-scale performance, Power BI model or cloud warehouse is claimed. The source files supplied here remain in Git; this implementation does not build an immutable raw landing zone or recover a raw-write/manifest-write crash. It has no source-system watermark, message identity, scheduler, multi-source batch identity, partial refunds or historical `--as-of-run` report. The last item is the independent change exercise in [docs/independent_change.md](docs/independent_change.md), with requirements but no solution.

Use [docs/acceptance.md](docs/acceptance.md) to review an actual handoff and [README.zh-CN.md](README.zh-CN.md) for the learning path.
