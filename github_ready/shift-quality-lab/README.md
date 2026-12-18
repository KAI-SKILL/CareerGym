# Shift Quality Lab

A guided, synthetic Python project for junior QA/test automation, Python development and data-quality roles. Start with independent plain assertions, reproduce four real defects, introduce pytest, isolate fixtures, preserve behavior while refactoring, and deliver a reviewable CLI. [中文说明](README.zh-CN.md).

**Reference implementation, not learner completion.** See [AUTHORSHIP](AUTHORSHIP.md) and fill your own [contribution record](docs/MY_CONTRIBUTIONS.md). The independent company/site employee-count feature is deliberately unsolved.

## Run the exported complete project

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/basic_assertions.py
.\.venv\Scripts\python.exe -m shift_quality --input fixtures/shifts.csv --output artifacts/report.json
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/verify_project.py
```

macOS/Linux:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python tools/basic_assertions.py
./.venv/bin/python -m shift_quality --input fixtures/shifts.csv --output artifacts/report.json
./.venv/bin/python -m pytest -q
./.venv/bin/python tools/verify_project.py
```

Prerequisites: Python 3.11+, Git available on PATH for local repository exercises; install only into the project venv. pytest is pinned to 9.2.0; application code is standard library. For a second CLI run, choose another output or explicitly add `--overwrite`. Existing outputs otherwise remain byte-for-byte intact. Input/output path equality is always rejected.

The supplied CSV has **9 logical records, 5 accepted, 4 rejected, 4 completed, 1 cancelled, 135 worked minutes**. These are hand-calculated fixture expectations, not your recorded run. Accepted order is contractual; rejection order is not. Empty status is invalid; invalid rows do not reserve IDs; cancelled records remain auditable without contributing worked minutes. [Full contract](docs/contract.md).

## Rerun with a different working directory

Run one of these **from the project root**. The child CLI runs inside `artifacts/another-cwd`; its output is `artifacts/another-cwd/report.json`. Only the child process receives PYTHONPATH, so your shell environment is unchanged. Compare the independently parsed summary to 5 accepted / 4 rejected / 135 minutes.

```powershell
.\.venv\Scripts\python.exe -c "import os,subprocess,sys; from pathlib import Path; r=Path.cwd(); d=r/'artifacts'/'another-cwd'; d.mkdir(parents=True,exist_ok=True); subprocess.run([sys.executable,'-m','shift_quality','--input',str(r/'fixtures/shifts.csv'),'--output','report.json','--overwrite'],cwd=d,env=dict(os.environ,PYTHONPATH=str(r)),check=True)"
```

```bash
./.venv/bin/python -c "import os,subprocess,sys; from pathlib import Path; r=Path.cwd(); d=r/'artifacts'/'another-cwd'; d.mkdir(parents=True,exist_ok=True); subprocess.run([sys.executable,'-m','shift_quality','--input',str(r/'fixtures/shifts.csv'),'--output','report.json','--overwrite'],cwd=d,env=dict(os.environ,PYTHONPATH=str(r)),check=True)"
```

## Learning and verification

The CareerGym 16-stage handbook creates a starter under `my_projects/shift-quality-lab`, then copies explicit reference files phase by phase. Initial TODO fails. Each `apply` is supplied material; use `--replace-with-backup` when replacing the initial TODO and inspect `.careergym` backups before discarding edits. Running this complete export bypasses staged assembly but not the independent work.

```bash
# These commands intentionally return exit code 1; logs and isolated copies remain in runtime/mutants.
python tools/run_mutant.py early-dedup --basic
python tools/run_mutant.py empty-status
python tools/run_mutant.py cross-call
python tools/run_mutant.py shortage-boundary
# Correct reference must still return 0.
python tools/basic_assertions.py
python -m pytest -q --reverse-order
```

Use the venv interpreter shown above in place of generic `python`. [Defect workbook](docs/defect-workbook.md) tells you how to inspect and minimally repair a disposable copy. [Refactor workbook](docs/refactor-workbook.md) compares a frozen CSV/SQLite monolith to parser/domain/report layers and independently authored golden output. In-memory and CSV callers share the core; Chinese UI text stays outside the domain.

`tools/verify_project.py` launches actual subprocesses: a full suite, reverse order, **every collected test case individually**, four pytest mutants (each must yield exit 1 with a failure, no errors/skips), early basic-assert mutant, a real failure leaving a private tmp_path and a fresh subsequent test, and local Git tracked/index scanner red-red-green. Logs live only under artifacts/evidence and runtime; final summary under artifacts/verification. Empty collection, skips, environment errors and missing pytest are never counted as a pass. It does not claim independent work or remote CI.

[Planning contract and hand calculations](docs/hand-calculated-cases.md) distinguish required headcount, capacity, active and cancelled assignments. Restoring uses the same assignment_id; writes cannot exceed capacity. Planning never generates actual worked time or cost.

## Deliver and publish honestly

Read [handoff](docs/handoff.md), [configuration boundary](docs/repository-boundary.md), [sources](docs/sources.json), and the [unsolved independent change](docs/independent-change.md). Inspect working and staged content (`git diff`, `git diff --cached`, local scanner); ignore files are not proof that formerly tracked secrets disappeared. Never add real credentials or personal data. Publish only after reviewing the exported source. CI config targets Ubuntu/Windows and Python 3.11/3.12; it is not a claim that a remote run happened.

For GitHub from the reviewed exported folder (replace the explicit placeholder first):

```bash
git init
git add .
git diff --cached
python tools/check_repository.py --repo .
git commit -m "Add guided shift quality lab and documented contributions"
git branch -M main
git remote add origin https://github.com/YOUR_ACCOUNT/shift-quality-lab.git
git push -u origin main
```

Create that empty repository in your own GitHub account first; `YOUR_ACCOUNT` is not a usable destination. Do not paste a token into a command or file. Remote upload requires an authenticated account. These instructions and local verification do not prove a push, remote CI, code review, or learning completion occurred.
