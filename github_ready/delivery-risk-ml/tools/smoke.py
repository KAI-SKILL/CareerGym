"""Repeatable engineering smoke check; uses a fresh temporary run every time."""
from pathlib import Path
import json
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from delivery_risk.workflow import train, predict, verify

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="delivery-risk-check-") as directory:
    run = Path(directory) / "run"
    trained = train(root / "data/deliveries.csv", run)
    verified = verify(run)
    scored = predict(run / "model.joblib", root / "data/new_deliveries.csv", Path(directory) / "new.csv")
    print(json.dumps({"status": "passed", "training_rows_total": trained["rows"],
          "threshold": trained["threshold"], "checked_artifacts": verified["checked_files"],
          "prediction_rows": scored["rows"], "synthetic": True,
          "meaning": "engineering smoke, not learner independence or commercial model quality"}))
