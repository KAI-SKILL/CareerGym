"""Render a portable report from computed metrics, without success guarantees."""
import html
import json


def render_report(summary, metrics):
    columns = ("accuracy", "precision", "recall", "f1", "roc_auc", "average_precision", "brier")
    rows = []
    for key, title in (("holdout_model", "Logistic regression — validation threshold"),
                       ("holdout_dummy_prior", "Dummy prior — threshold 0.5")):
        values = metrics[key]
        rows.append("<tr><th>" + title + "</th>" + "".join("<td>undefined</td>" if values[k] is None else f"<td>{values[k]:.4f}</td>" for k in columns) + "</tr>")
    matrix = metrics["holdout_model"]["confusion_matrix_tn_fp_fn_tp"]
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Delivery Risk — Evaluation</title><style>body{font:18px/1.6 system-ui;background:#f5f5ef;color:#173b39;margin:32px auto;max-width:1100px;padding:20px}table{border-collapse:collapse;display:block;overflow:auto;background:white}th,td{padding:12px;border:1px solid #ccd6d0;text-align:left}code,pre{background:#e5ebe3;padding:12px;overflow:auto}h1{font-size:36px}.note{border-left:5px solid #bd9540;padding:12px}</style>
<h1>Delivery Risk: a reproducible synthetic-data experiment</h1>
<p class="note">Synthetic teaching data only. These measured scores do not establish real delivery performance or commercial impact. Repeated inspection turns a holdout into development data; use a new frozen dataset for a new claim.</p>
<h2>Frozen evaluation</h2><p>Fit preprocessing and model on train only. Choose F1 threshold on validation only. Evaluate the final frozen model on the later holdout.</p>
<table><thead><tr><th>Model</th>""" + "".join(f"<th>{k}</th>" for k in columns) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>" + f"<p>Selected threshold: {metrics['threshold_selection']['selected']:.2f}. Holdout confusion counts [TN, FP, FN, TP]: {matrix}.</p>" + "<h2>Dataset and split evidence</h2><pre>" + html.escape(json.dumps(summary, indent=2)) + "</pre><h2>What to explain in a review</h2><ul><li>Why actual_transit_days and delayed never enter features.</li><li>Why the imputation median uses training rows only.</li><li>Which errors matter, and how a different threshold changes them.</li><li>Why synthetic scores cannot justify production deployment.</li></ul></html>"
