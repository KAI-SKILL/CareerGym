"""Output construction and atomic JSON publication, separate from domain validation."""
import json
import os
from pathlib import Path
import tempfile
from .domain import clean_records


def summarize(accepted, rejected_count):
    """Count accepted actual records; cancelled records never contribute worked minutes."""
    completed = [row for row in accepted if row["status"] == "completed"]
    return {"accepted_count": len(accepted), "rejected_count": rejected_count,
            "completed_count": len(completed), "cancelled_count": len(accepted) - len(completed),
            "worked_minutes": sum(row["minutes"] for row in completed)}


def build_report(rows):
    """Memory adapter: pure structured report, retaining cancelled audit records."""
    result = clean_records(rows)
    result["summary"] = summarize(result["accepted"], len(result["rejected"]))
    return result


def atomic_write_json(path, value, overwrite=False):
    """Publish a complete UTF-8 JSON document. No overwrite unless explicitly allowed."""
    path = Path(path)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=".report-", suffix=".tmp",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            # Atomic create-if-absent on supported local filesystems. No check-then-replace race.
            # If hard links are unavailable, fail closed instead of silently weakening safety.
            os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return text
