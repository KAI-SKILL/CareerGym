# Delivery Risk — reproducible classification with delayed labels

A small, inspectable ML portfolio project using **synthetic teaching data**. It predicts whether a delivery will exceed its promised duration using features available at booking. It exercises data contracts, temporal evaluation, delayed-label gating, a fitted scikit-learn Pipeline, baseline comparison, validation-only threshold selection, artifact integrity and batch inference.

This is a provided teaching reference. Read [AUTHORSHIP.md](AUTHORSHIP.md) before presenting it as your own work. The independent change in [docs/independent-change.md](docs/independent-change.md) is intentionally not implemented.

## Run from this project folder

Python 3.11 or 3.12 is required. Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m delivery_risk inspect --data data/deliveries.csv
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m delivery_risk train --data data/deliveries.csv --out artifacts/run-001
.\.venv\Scripts\python.exe -m delivery_risk verify --artifacts artifacts/run-001
.\.venv\Scripts\python.exe -m delivery_risk predict --model artifacts/run-001/model.joblib --input data/new_deliveries.csv --output artifacts/run-001/new_predictions.csv
Start-Process artifacts/run-001/report.html
```

If only Python 3.11 is installed, use `py -3.11` for the first command. No activation or PowerShell execution-policy change is required. On macOS/Linux use `python3 -m venv .venv` and `.venv/bin/python` for the remaining commands; open the report with a browser. Do not overwrite a previous run: use `run-002` for a deliberate new experiment and explain the change. Re-running supplied code is not a new independent holdout experiment.

## Repository map

| Path | Responsibility |
|---|---|
| `data/deliveries.csv`, `data/DATA_CARD.md` | Frozen 900-row synthetic fixture and feature/label timing |
| `delivery_risk/data.py` | Strict CSV schema, chronology and label-availability gates |
| `delivery_risk/model.py` | Train-only preprocessing, LogisticRegression, Dummy prior and threshold evaluation |
| `delivery_risk/workflow.py` | One run directory, model save/reload, hashes and inference |
| `delivery_risk/report.py` | Computed HTML report |
| `tests/` | Behavior, leakage, missing-data, identity, integrity and CLI checks |
| `docs/acceptance.md` | Delivery checks and evidence requirements |

## Evaluation contract

Booking dates define 60/20/20 chronological windows, without random shuffling. Same-day orders stay together. Training rows must have `label_available_at` at or before the training cutoff; threshold-selection rows must be known at the validation cutoff. The frozen fixture yields **535 training, 177 validation and 180 holdout rows**; five training-window and three validation-window labels are not yet available. Their IDs are retained in the summary and split manifest. The holdout observation cutoff is **2026-07-01**.

The imputer, scaler and encoder are fitted on the eligible training rows only. A logistic model is trained once; a fixed threshold grid is scored only on validation F1. The later holdout reports accuracy, precision, recall, F1, ROC AUC, average precision, Brier score and confusion counts alongside a `DummyClassifier(strategy="prior")` baseline. Zero-denominator metrics use `null` and `metric_defined:false`, rather than inventing a meaningful zero or perfect score.

`actual_transit_days`, `delayed`, `label_available_at`, IDs and booking dates never enter the model's seven-feature allowlist. Prediction CSVs must contain only identity and booking-time features. Unknown regions are encoded safely; blank weight is imputed by the training median. Missing required columns, bad types, duplicate IDs and contradictory labels are errors.

## Artifacts and limits

Each run stores `model.joblib`, `metrics.json`, `dataset_summary.json`, `split_manifest.csv`, `holdout_predictions.csv`, `report.html` and `manifest.json`. The manifest records data/source hashes, dependency versions, row counts, parameters and whether reload predictions were exactly equal. Hash verification detects accidental changes; it is not a signature or a security boundary. **Only load joblib models you created or explicitly trust**: serialization may execute code. The predict command requires the recorded scientific-library versions.

The data is generated, the late-label policy is simplified, and the model is not calibrated or validated on real courier operations. No deployment, fairness audit, cost saving, daily-review capacity optimisation or continual monitoring is claimed. After using holdout feedback to change the model, use a new frozen evaluation dataset for an independent performance claim.

The Chinese guide is [README.zh-CN.md](README.zh-CN.md). Official design references are in [docs/sources.json](docs/sources.json).
