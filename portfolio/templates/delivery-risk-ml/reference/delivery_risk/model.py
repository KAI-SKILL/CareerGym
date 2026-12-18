"""One frozen logistic model; the validation set alone chooses its threshold."""
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
                             confusion_matrix, f1_score, precision_score, recall_score,
                             roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from .data import NUMERIC, CATEGORICAL, FEATURES

THRESHOLDS = tuple(round(i / 20, 2) for i in range(1, 20))


def build_pipeline():
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    preprocess = ColumnTransformer([
        ("numeric", numeric, NUMERIC),
        ("category", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL)], remainder="drop")
    return Pipeline([("preprocess", preprocess),
                     ("classifier", LogisticRegression(max_iter=1000, random_state=17))])


def evaluate(y, probabilities, threshold):
    pred = (np.asarray(probabilities) >= threshold).astype(int)
    tn, fp, fn, tp = [int(x) for x in confusion_matrix(y, pred, labels=[0, 1]).ravel()]
    denominators = {"precision": tp+fp, "recall": tp+fn, "f1": 2*tp+fp+fn}
    defined = {key: count > 0 for key, count in denominators.items()}
    both_classes = len(set(y)) == 2
    return {"rows": int(len(y)), "threshold": float(threshold),
            "accuracy": float(accuracy_score(y, pred)),
            "precision": float(precision_score(y, pred, zero_division=0)) if defined["precision"] else None,
            "recall": float(recall_score(y, pred, zero_division=0)) if defined["recall"] else None,
            "f1": float(f1_score(y, pred, zero_division=0)) if defined["f1"] else None,
            "roc_auc": float(roc_auc_score(y, probabilities)) if both_classes else None,
            "average_precision": float(average_precision_score(y, probabilities)) if tp+fn else None,
            "brier": float(brier_score_loss(y, probabilities)),
            "confusion_matrix_tn_fp_fn_tp": [tn, fp, fn, tp], "denominators": denominators,
            "metric_defined": {**defined, "roc_auc": both_classes, "average_precision": tp+fn > 0},
            "undefined_reasons": {key: "zero denominator" for key, ok in defined.items() if not ok}}


def select_threshold(validation_y, validation_probabilities):
    scores = [{"threshold": t, "f1": float(f1_score(validation_y,
              np.asarray(validation_probabilities) >= t, zero_division=0))} for t in THRESHOLDS]
    selected = max(scores, key=lambda item: (item["f1"], -abs(item["threshold"] - .5), item["threshold"]))
    return selected["threshold"], scores


def fit_and_evaluate(parts):
    train, validation, holdout = (parts[name] for name in ("train", "validation", "holdout"))
    pipeline = build_pipeline()
    pipeline.fit(train[FEATURES], train.delayed)
    baseline = DummyClassifier(strategy="prior").fit(train[FEATURES], train.delayed)
    val_probs = pipeline.predict_proba(validation[FEATURES])[:, 1]
    threshold, choices = select_threshold(validation.delayed, val_probs)
    hold_probs = pipeline.predict_proba(holdout[FEATURES])[:, 1]
    baseline_probs = baseline.predict_proba(holdout[FEATURES])[:, 1]
    metrics = {"threshold_selection": {"dataset": "validation", "objective": "f1", "candidates": choices,
               "tie_break": "closest to 0.5, then higher threshold", "selected": threshold},
               "validation_model": evaluate(validation.delayed, val_probs, threshold),
               "holdout_model": evaluate(holdout.delayed, hold_probs, threshold),
               "holdout_dummy_prior": evaluate(holdout.delayed, baseline_probs, .5),
               "holdout_tuned": False, "production_validated": False}
    predictions = holdout[["order_id", "order_date", "region", "delayed"]].copy()
    predictions["risk_probability"] = hold_probs
    predictions["predicted_delayed"] = (hold_probs >= threshold).astype(int)
    return pipeline, threshold, metrics, predictions
