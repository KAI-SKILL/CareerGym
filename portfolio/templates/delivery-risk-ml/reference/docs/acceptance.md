# Delivery acceptance

## Reproduction

Use a fresh project virtual environment and install requirements.txt. From the repository root, run unittest, inspect, train into a new directory, verify, and predict using the commands in README. A reviewer must be able to repeat these without the author's absolute paths, API keys, prebuilt model or hidden data. Python 3.11/3.12 are the intended targets; the accompanying reference observation lists the platform actually tested, not every target.

## Required evidence

| Check | Evidence | Failure means |
|---|---|---|
| Data identity and contract | Dataset SHA256, data card, inspect JSON | Wrong schema/duplicates/nonfinite values must return nonzero |
| Temporal and delayed-label boundary | Cutoff dates, split_manifest, waiting label IDs | No training/validation label may be known only after its cutoff |
| Fitted transformations | Test that imputer uses train median; feature allowlist | Outcomes, ID, later dates and global statistics cannot enter features |
| Baseline and threshold | Dummy comparison; validation threshold grid; frozen holdout metrics | No holdout-dependent threshold or training parameter choice |
| Meaningful metric handling | Confusion counts, denominators, null/defined flags | Zero denominator must not look like an evaluated precision score |
| Reproduction | Manifest versions/data/source hashes and saved/reloaded equality | Report cannot be copied from another code/data version |
| Inference contract | Three input rows, output probabilities, unknown region and blank weight | Missing columns/outcomes in input fail rather than quietly guessing |
| Integrity and history | New run directory per deliberate run; verify detects changed model | Do not silently overwrite or relabel old evidence |

Code tests do not certify business usefulness or understanding. An assessor should ask the learner to explain a waiting-label ID, create a deliberate post-outcome leakage example, identify a false negative from the actual holdout CSV, and describe why a probability score is not a calibrated real-world guarantee.

## GitHub-ready handoff

Commit the source, tests, pinned direct requirements, synthetic data, data card, README, acceptance contract and attribution. Run `git status --short` and inspect `git diff --cached` before committing. The repository must exclude `.venv`, `.careergym`, `artifacts`, credentials and model binaries; training regenerates artifacts. Keep an explicit source-commit identifier with any separately shared report. Fill docs/MY_CONTRIBUTIONS.md with what you actually changed, why, how tested and which pieces were supplied. An automated green run is engineering evidence, not proof that the learner independently authored the reference.

## Two separate completion checks

CareerGym `verify` runs unit tests, a fresh temporary-directory smoke experiment, and data inspection. The temporary artifacts are deleted after each smoke run. Its green result verifies that the supplied engineering path is reproducible; it does not prove you saved your own handoff artifacts.

Separately perform handbook phases 10 and 11 into your own new artifacts/run-001 directory, open report.html, run the artifact hash verifier, inspect new_predictions.csv, and retain manifest.json plus an execution record. Match each required evidence row above to your actual run. A reviewer must check that run and your explanation. The independent change requires a separate human assessment, and its initial status remains incomplete.

The GitHub Actions matrix targets Linux/Windows and Python 3.11/3.12. A workflow file is configuration, not proof of a remote green run; link a completed run only after one exists.
