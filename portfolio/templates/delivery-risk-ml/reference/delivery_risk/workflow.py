"""Training artifacts, integrity checks and inference using the same Pipeline."""
from __future__ import annotations
import csv
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import shutil
import tempfile
import joblib
import numpy as np
from .data import FEATURES, load_data, split_chronologically, split_windows, inspect_data, sha256
from .model import fit_and_evaluate
from .report import render_report

PACKAGES = ("scikit-learn", "numpy", "scipy", "pandas", "joblib", "threadpoolctl")


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def train(data_path, output_dir):
    output = Path(output_dir)
    if output.exists():
        raise ValueError("output already exists; choose a new run directory, never overwrite evaluation evidence")
    frame = load_data(data_path)
    parts = split_chronologically(frame)
    summary = inspect_data(data_path)
    model, threshold, metrics, predictions = fit_and_evaluate(parts)
    versions = {name: importlib.metadata.version(name) for name in PACKAGES}
    bundle = {"schema_version": 1, "model": model, "threshold": threshold,
              "features": FEATURES, "versions": versions, "dataset_sha256": sha256(data_path)}
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".training-", dir=output.parent))
    try:
        joblib.dump(bundle, temporary / "model.joblib")
        reloaded = joblib.load(temporary / "model.joblib")  # Only the artifact just written in this process.
        before = model.predict_proba(parts["holdout"][FEATURES])[:, 1]
        after = reloaded["model"].predict_proba(parts["holdout"][FEATURES])[:, 1]
        if not np.array_equal(before, after):
            raise RuntimeError("saved/reloaded model changed predictions")
        write_json(temporary / "metrics.json", metrics)
        write_json(temporary / "dataset_summary.json", summary)
        predictions.to_csv(temporary / "holdout_predictions.csv", index=False)
        (temporary / "report.html").write_text(render_report(summary, metrics), encoding="utf-8")
        split_rows = [{"order_id": row.order_id, "order_date": row.order_date, "split": name}
                      for name, part in parts.items() for row in part.itertuples()]
        for name, window in split_windows(frame).items():
            missing = window[~window.order_id.isin(parts[name].order_id)]
            split_rows.extend({"order_id": row.order_id, "order_date": row.order_date,
                               "split": name + "_waiting_for_label"} for row in missing.itertuples())
        with (temporary / "split_manifest.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["order_id", "order_date", "split"])
            writer.writeheader(); writer.writerows(split_rows)
        manifest = {"schema_version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "dataset_sha256": sha256(data_path), "synthetic": True, "versions": versions,
                    "parameters": {"model": "LogisticRegression", "max_iter": 1000, "random_state": 17,
                                   "threshold_policy": "validation F1 on fixed 0.05..0.95 grid"},
                    "train_rows": len(parts["train"]), "validation_rows": len(parts["validation"]),
                    "holdout_rows": len(parts["holdout"]), "reload_predictions_identical": True,
                    "features": FEATURES, "source_sha256": {p.name: sha256(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
                    "files": {p.name: sha256(p) for p in sorted(temporary.iterdir()) if p.is_file()}}
        write_json(temporary / "manifest.json", manifest)
        temporary.rename(output)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return {"output": str(output), "rows": len(frame), "threshold": threshold,
            "holdout_f1": metrics["holdout_model"]["f1"],
            "baseline_holdout_f1": metrics["holdout_dummy_prior"]["f1"],
            "synthetic": True, "production_validated": False}


def verify(artifact_dir):
    root = Path(artifact_dir)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    expected_names = {"model.joblib", "metrics.json", "dataset_summary.json", "holdout_predictions.csv", "report.html", "split_manifest.csv"}
    if manifest.get("schema_version") != 1 or set(manifest.get("files", {})) != expected_names:
        raise ValueError("invalid artifact manifest")
    for name, digest in manifest["files"].items():
        if sha256(root / name) != digest:
            raise ValueError(f"artifact changed: {name}")
    metrics = json.loads((root / "metrics.json").read_text(encoding="utf-8"))
    if metrics["holdout_tuned"] is not False or metrics["production_validated"] is not False:
        raise ValueError("evaluation boundary flags changed")
    return {"status": "verified", "checked_files": len(expected_names),
            "dataset_sha256": manifest["dataset_sha256"], "meaning": "integrity, not model usefulness or authenticity"}


def predict(model_path, input_path, output_path):
    model_path, output_path = Path(model_path), Path(output_path)
    if model_path.name != "model.joblib":
        raise ValueError("use a model.joblib from this project's own train run")
    verify(model_path.parent)
    manifest = json.loads((model_path.parent / "manifest.json").read_text(encoding="utf-8"))
    for package, version in manifest["versions"].items():
        if importlib.metadata.version(package) != version:
            raise ValueError(f"{package} version differs from training; recreate the pinned environment")
    frame = load_data(input_path, labelled=False)
    if output_path.exists():
        raise ValueError("prediction output exists; use a new file")
    bundle = joblib.load(model_path)  # User must only load a model they trained or explicitly trust.
    if bundle.get("schema_version") != 1 or bundle.get("features") != FEATURES:
        raise ValueError("model contract mismatch")
    probabilities = bundle["model"].predict_proba(frame[FEATURES])[:, 1]
    records = [{"order_id": identifier, "risk_probability": float(probability),
                "threshold": bundle["threshold"], "predicted_delayed": int(probability >= bundle["threshold"])}
               for identifier, probability in zip(frame.order_id, probabilities)]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader(); writer.writerows(records)
    return {"output": str(output_path), "rows": len(records), "model_sha256": sha256(model_path), "synthetic_demo": True}
