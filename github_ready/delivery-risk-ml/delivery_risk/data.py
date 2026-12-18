"""CSV contracts and chronological splits, before any fitted transformation."""
from __future__ import annotations
import csv
from datetime import date, timedelta
import hashlib
import math
from pathlib import Path
import re
import pandas as pd

NUMERIC = ["distance_km", "weight_kg", "booked_hour", "carrier_backlog", "promised_days"]
CATEGORICAL = ["service_level", "region"]
FEATURES = NUMERIC + CATEGORICAL
IDENTITY = ["order_id", "order_date"]
OUTCOME = ["actual_transit_days", "delayed", "label_available_at"]
OBSERVATION_CUTOFF = "2026-07-01"  # Frozen offline observation date for this fixture.


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _number(value, name, row, low, high, *, integer=False, missing=False):
    if missing and value == "":
        return float("nan")
    if not isinstance(value, str) or not value or (integer and not re.fullmatch(r"\d+", value)):
        raise ValueError(f"row {row}: invalid {name}")
    try:
        parsed = int(value) if integer else float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"row {row}: invalid {name}") from exc
    if not math.isfinite(parsed) or not low <= parsed <= high:
        raise ValueError(f"row {row}: {name} outside [{low}, {high}]")
    return parsed


def load_data(path, *, labelled=True):
    """Reject wrong shapes; only weight may be blank. Never infer new features."""
    expected = IDENTITY + FEATURES + (OUTCOME if labelled else [])
    rows, ids = [], set()
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("CSV needs unique column headers")
        if set(reader.fieldnames) != set(expected):
            raise ValueError("CSV columns must be exactly: " + ", ".join(expected))
        for line, raw in enumerate(reader, 2):
            if None in raw or any(v is None for v in raw.values()):
                raise ValueError(f"row {line}: ragged CSV")
            identifier = raw["order_id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identifier) or identifier in ids:
                raise ValueError(f"row {line}: missing, invalid or duplicate order_id")
            ids.add(identifier)
            try:
                parsed_date = date.fromisoformat(raw["order_date"])
                if parsed_date.isoformat() != raw["order_date"]:
                    raise ValueError()
            except ValueError as exc:
                raise ValueError(f"row {line}: use YYYY-MM-DD order_date") from exc
            item = {"order_id": identifier, "order_date": parsed_date.isoformat()}
            item["distance_km"] = _number(raw["distance_km"], "distance_km", line, 0.1, 2000)
            item["weight_kg"] = _number(raw["weight_kg"], "weight_kg", line, 0.01, 200, missing=True)
            item["booked_hour"] = _number(raw["booked_hour"], "booked_hour", line, 0, 23, integer=True)
            item["carrier_backlog"] = _number(raw["carrier_backlog"], "carrier_backlog", line, 0, 200, integer=True)
            item["promised_days"] = _number(raw["promised_days"], "promised_days", line, 1, 7, integer=True)
            if raw["service_level"] not in {"standard", "express"}:
                raise ValueError(f"row {line}: service_level must be standard or express")
            if not re.fullmatch(r"[A-Za-z][A-Za-z _-]{0,39}", raw["region"]):
                raise ValueError(f"row {line}: invalid region")
            item.update(service_level=raw["service_level"], region=raw["region"])
            if labelled:
                item["actual_transit_days"] = _number(raw["actual_transit_days"], "actual_transit_days", line, 0, 30, integer=True)
                item["delayed"] = _number(raw["delayed"], "delayed", line, 0, 1, integer=True)
                if item["delayed"] != int(item["actual_transit_days"] > item["promised_days"]):
                    raise ValueError(f"row {line}: delayed disagrees with completed outcome")
                try:
                    label_date = date.fromisoformat(raw["label_available_at"])
                    if label_date.isoformat() != raw["label_available_at"] or label_date < parsed_date + timedelta(days=item["actual_transit_days"]):
                        raise ValueError()
                except ValueError as exc:
                    raise ValueError(f"row {line}: label_available_at must follow delivery completion") from exc
                item["label_available_at"] = label_date.isoformat()
            rows.append(item)
    if not rows:
        raise ValueError("CSV contains no records")
    return pd.DataFrame(rows)


def split_windows(frame):
    """Freeze date windows first, without using target values to choose boundaries."""
    days = sorted(frame["order_date"].unique())
    if days[-1] > OBSERVATION_CUTOFF:
        raise ValueError("orders extend beyond the frozen observation cutoff; define a new dated experiment")
    if len(days) < 30:
        raise ValueError("training needs at least 30 distinct dates")
    a, b = int(len(days) * .6), int(len(days) * .8)
    train = frame[frame.order_date < days[a]].sort_values(["order_date", "order_id"]).copy()
    validation = frame[(frame.order_date >= days[a]) & (frame.order_date < days[b])].sort_values(["order_date", "order_id"]).copy()
    holdout = frame[frame.order_date >= days[b]].sort_values(["order_date", "order_id"]).copy()
    return {"train": train, "validation": validation, "holdout": holdout}


def split_chronologically(frame):
    """Use only labels knowable at each training/validation cutoff."""
    windows = split_windows(frame)
    parts = {}
    for name, window in windows.items():
        cutoff = window.order_date.max() if name != "holdout" else OBSERVATION_CUTOFF
        parts[name] = window[window.label_available_at <= cutoff].copy()
    for name, part in parts.items():
        if set(part.delayed.unique()) != {0, 1}:
            raise ValueError(f"{name} needs both outcome classes; do not silently random-split")
    return parts


def inspect_data(path):
    frame = load_data(path)
    parts = split_chronologically(frame)
    windows = split_windows(frame)
    return {"dataset_sha256": sha256(path), "rows": len(frame), "features": FEATURES,
            "excluded_post_outcome": OUTCOME, "splits": {
                name: {"rows": len(part), "start": part.order_date.min(), "end": part.order_date.max(),
                       "window_rows": len(windows[name]),
                       "label_cutoff": windows[name].order_date.max() if name != "holdout" else OBSERVATION_CUTOFF,
                       "waiting_for_labels": sorted(set(windows[name].order_id) - set(part.order_id)),
                       "positive": int(part.delayed.sum()), "negative": int((part.delayed == 0).sum())}
                for name, part in parts.items()}}
