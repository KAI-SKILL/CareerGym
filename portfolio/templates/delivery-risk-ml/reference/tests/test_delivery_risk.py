import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import joblib
import numpy as np
from delivery_risk.data import (FEATURES, NUMERIC, OUTCOME, load_data,
                               split_chronologically, split_windows, sha256)
from delivery_risk.model import build_pipeline, fit_and_evaluate, select_threshold
from delivery_risk.workflow import train, verify, predict

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "deliveries.csv"


class DataContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "data.csv"

    def changed(self, field, value, *, duplicate=False):
        with DATA.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle); names = reader.fieldnames; rows = list(reader)
        rows[0][field] = value
        if duplicate: rows[1]["order_id"] = rows[0]["order_id"]
        with self.path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=names); writer.writeheader(); writer.writerows(rows)
        return self.path

    def test_frozen_fixture_and_temporal_boundaries(self):
        frame = load_data(DATA)
        parts = split_chronologically(frame.sample(frac=1, random_state=1))
        self.assertEqual([len(p) for p in split_windows(frame).values()], [540, 180, 180])
        self.assertEqual(len(parts["holdout"]), 180)
        self.assertLess(len(parts["train"]), 540)
        self.assertLess(parts["train"].order_date.max(), parts["validation"].order_date.min())
        self.assertLess(parts["validation"].order_date.max(), parts["holdout"].order_date.min())
        sets = [set(p.order_id) for p in parts.values()]
        self.assertFalse(sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2])

    def test_bad_value_and_missing_required_numeric_rejected(self):
        for field, value in [("distance_km", "NaN"), ("booked_hour", "1.0"), ("carrier_backlog", "-1"), ("distance_km", "")]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                load_data(self.changed(field, value))

    def test_duplicate_identity_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            load_data(self.changed("region", "Region_A", duplicate=True))

    def test_label_must_match_completed_outcome(self):
        original = int(load_data(DATA).iloc[0].delayed)
        with self.assertRaisesRegex(ValueError, "disagrees"):
            load_data(self.changed("delayed", str(1-original)))

    def test_prediction_rejects_target_or_post_outcome(self):
        with self.assertRaisesRegex(ValueError, "columns"):
            load_data(DATA, labelled=False)

    def test_missing_weight_is_allowed_but_feature_allowlist_excludes_outcomes(self):
        frame = load_data(DATA)
        self.assertGreater(frame.weight_kg.isna().sum(), 0)
        self.assertFalse(set(FEATURES) & set(OUTCOME))
        self.assertNotIn("order_id", FEATURES)

    def test_date_groups_do_not_cross_split(self):
        frame = load_data(DATA)
        frame.loc[1, "order_date"] = frame.loc[0, "order_date"]
        parts = split_chronologically(frame)
        group = [n for n, p in parts.items() if {"SYN-0001", "SYN-0002"} <= set(p.order_id)]
        self.assertEqual(len(group), 1)

    def test_late_labels_never_enter_training_or_threshold_selection(self):
        frame = load_data(DATA)
        frame.loc[0, "label_available_at"] = "2027-01-01"
        frame.loc[550, "label_available_at"] = "2027-01-01"
        parts = split_chronologically(frame)
        self.assertNotIn(frame.loc[0, "order_id"], set(parts["train"].order_id))
        self.assertNotIn(frame.loc[550, "order_id"], set(parts["validation"].order_id))
        windows = split_windows(frame)
        for name in ("train", "validation"):
            self.assertTrue((parts[name].label_available_at <= windows[name].order_date.max()).all())

    def test_reordered_columns_work_and_missing_feature_rejected(self):
        with DATA.open(newline="", encoding="utf-8") as handle:
            reader=csv.DictReader(handle); rows=list(reader); names=list(reversed(reader.fieldnames))
        with self.path.open("w",newline="",encoding="utf-8") as handle:
            writer=csv.DictWriter(handle,fieldnames=names); writer.writeheader(); writer.writerows(rows)
        self.assertEqual(len(load_data(self.path)), 900)
        names.remove("distance_km")
        with self.path.open("w",newline="",encoding="utf-8") as handle:
            writer=csv.DictWriter(handle,fieldnames=names,extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
        with self.assertRaisesRegex(ValueError,"columns"):load_data(self.path)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = split_chronologically(load_data(DATA))

    def test_imputer_learns_training_median_only(self):
        train_part = self.parts["train"].copy()
        model = build_pipeline().fit(train_part[FEATURES], train_part.delayed)
        learned = model["preprocess"].named_transformers_["numeric"]["imputer"].statistics_
        self.assertEqual(learned[NUMERIC.index("weight_kg")], train_part.weight_kg.median())
        mutated = self.parts["holdout"][FEATURES].copy()
        mutated.loc[:, "weight_kg"] = 199
        model.predict_proba(mutated)
        self.assertEqual(learned[NUMERIC.index("weight_kg")], train_part.weight_kg.median())

    def test_holdout_changes_do_not_select_threshold_or_fit_parameters(self):
        model1, threshold1, metrics1, _ = fit_and_evaluate(self.parts)
        changed = {name: p.copy() for name, p in self.parts.items()}
        changed["holdout"].loc[:, "delayed"] = 1 - changed["holdout"].delayed
        model2, threshold2, metrics2, _ = fit_and_evaluate(changed)
        self.assertEqual(threshold1, threshold2)
        self.assertEqual(metrics1["threshold_selection"], metrics2["threshold_selection"])
        np.testing.assert_array_equal(model1["classifier"].coef_, model2["classifier"].coef_)
        self.assertNotEqual(metrics1["holdout_model"], metrics2["holdout_model"])

    def test_unknown_region_scores_without_refitting(self):
        model = build_pipeline().fit(self.parts["train"][FEATURES], self.parts["train"].delayed)
        new = self.parts["validation"][FEATURES].iloc[:2].copy(); new.loc[:, "region"] = "NewRegion"
        probs = model.predict_proba(new)
        self.assertEqual(probs.shape, (2, 2))
        self.assertTrue(np.isfinite(probs).all())

    def test_threshold_objective_uses_actual_validation_labels(self):
        threshold, scores = select_threshold([0, 0, 1, 1], [.1, .2, .3, .4])
        self.assertEqual(max(r["f1"] for r in scores), 1)
        self.assertGreater(threshold, .2); self.assertLessEqual(threshold, .3)

    def test_zero_denominator_is_explicitly_undefined(self):
        from delivery_risk.model import evaluate
        metrics=evaluate([0,1],[.1,.1],.5)
        self.assertIsNone(metrics["precision"])
        self.assertFalse(metrics["metric_defined"]["precision"])
        self.assertEqual(metrics["denominators"]["precision"],0)
        self.assertEqual(metrics["recall"],0)


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.output = Path(cls.temp.name) / "run"
        cls.result = train(DATA, cls.output)

    def test_training_produces_computed_evidence_and_trusted_reload(self):
        self.assertTrue(self.result["synthetic"])
        self.assertFalse(self.result["production_validated"])
        manifest = json.loads((self.output / "manifest.json").read_text())
        self.assertEqual(manifest["dataset_sha256"], sha256(DATA))
        actual = split_chronologically(load_data(DATA))
        self.assertEqual((manifest["train_rows"], manifest["validation_rows"], manifest["holdout_rows"]), tuple(len(actual[k]) for k in ("train","validation","holdout")))
        self.assertTrue(manifest["reload_predictions_identical"])
        self.assertEqual(verify(self.output)["checked_files"], 6)
        metrics = json.loads((self.output / "metrics.json").read_text())
        self.assertEqual(metrics["threshold_selection"]["dataset"], "validation")
        self.assertEqual(sum(metrics["holdout_model"]["confusion_matrix_tn_fp_fn_tp"]), 180)
        self.assertEqual(metrics["holdout_dummy_prior"]["rows"], 180)

    def test_repeat_training_cannot_replace_evidence(self):
        old = (self.output / "manifest.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "already exists"):
            train(DATA, self.output)
        self.assertEqual(old, (self.output / "manifest.json").read_bytes())

    def test_actual_prediction_and_no_silent_overwrite(self):
        out = Path(self.temp.name) / "prediction.csv"
        result = predict(self.output / "model.joblib", ROOT / "data/new_deliveries.csv", out)
        self.assertEqual(result["rows"], 3)
        with out.open() as handle: rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(0 <= float(r["risk_probability"]) <= 1 for r in rows))
        with self.assertRaisesRegex(ValueError, "exists"):
            predict(self.output / "model.joblib", ROOT / "data/new_deliveries.csv", out)

    def test_tampered_artifact_rejected_before_loading(self):
        out = Path(self.temp.name) / "tampered"
        shutil.copytree(self.output, out)
        (out / "model.joblib").write_bytes(b"not a model")
        with self.assertRaisesRegex(ValueError, "artifact changed"):
            predict(out / "model.joblib", ROOT / "data/new_deliveries.csv", Path(self.temp.name) / "bad.csv")

    def test_cli_invalid_input_exits_nonzero_without_output(self):
        run = subprocess.run([sys.executable, "-m", "delivery_risk", "inspect", "--data", "does-not-exist.csv"],
                             cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertEqual(json.loads(run.stderr)["status"], "error")


if __name__ == "__main__":
    unittest.main()
