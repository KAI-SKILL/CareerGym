# Delivery acceptance: run it, inspect it, explain it

| Gate | How to check | Required observation | Evidence to retain |
|---|---|---|---|
| Reproducible environment | New folder, Python3.11+, create a new venv | No copied .venv and no third-party install required | Interpreter version and exact command |
| Source contract | inspect initial CSV | 11 rows: 8 shape-valid, 3 rejected | Inspection JSON and your explanation |
| Customer contract | init then ingest | 7 accepted, 4 quarantined including C999 | Run JSON and quarantine.csv |
| Metric grain | Initial report | 7 current / 4 paid orders; 23,500 cents | Your arithmetic and daily/customer CSV |
| Replay | Ingest exact file again and rename an identical copy | Same run id, no added run or quarantine, same metrics | Before/after summaries |
| Atomic conflict | Ingest orders_conflict.csv | Exit2, VersionConflict, ORD-009 absent and old report state retained | Failure output and subsequent summary |
| Correction | Ingest corrections | 3 updated + 1 inserted; 8 current / 5 paid; 21,400 cents | Corrected manifest and old-version query |
| Query semantics | Check customer table | All5 customers retained; C005 has0 paid orders; C003 zero-priced paid order counts | SQL explanation and report |
| Version/accounting integrity | verify | ok:true, no issues | JSON tied to tested DB |
| Automated failures | unittest and verify_project.py | All tests pass; ten real CLI calls complete | Actual logs, not a hand-edited pass flag |
| Clean handoff | Fresh clone or ZIP in a different folder | Same fixture results; no dependency on old artifacts | Commands from clean folder, commit SHA |
| Contribution | Review AUTHORSHIP and contribution.md | Supplied and independent changes distinguished | Your commits, decisions and tests |
| Remote CI | GitHub Actions after push | Actual workflow result for each configured OS/Python combination | Workflow URL, commit SHA and result |

This reference has no user authentication or remote service, no production scale benchmark, and no Power BI/cloud warehouse. Its SHA-256 batch identity is a declared single-source simplification; different logical batches with identical bytes are intentionally the same delivery here. It does not fulfil the broader raw-storage/batch-id recovery protocol or message watermarks. Only files from the synthetic data folder may be published by default.

The independent as-of-run feature is a separate acceptance gate in independent_change.md. Passing the reference tests does not satisfy it. Windows and remote CI remain unverified until those environments actually run; a YAML file is not a result.
