"""UTF-8/BOM CSV adapter; source locations are independent of business validation."""
import csv
from pathlib import Path
import re
from .domain import REQUIRED


class InputError(ValueError):
    """File-level errors abort the batch; record errors remain in the quality report."""


def read_csv(path):
    """Return records with integer minutes when valid, logical and physical locations."""
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError("EMPTY_FILE: missing CSV header")
            if len(set(header)) != len(header):
                raise InputError("DUPLICATE_COLUMNS: header names must be unique")
            if not set(REQUIRED).issubset(header):
                raise InputError("MISSING_COLUMNS: " + ",".join(sorted(set(REQUIRED)-set(header))))
            if set(header) - set(REQUIRED) - {"notes"}:
                raise InputError("UNKNOWN_COLUMNS: only optional notes is supported")
            rows = []
            previous = reader.line_num
            for number, values in enumerate(reader, 1):
                start, end = previous + 1, reader.line_num
                previous = end
                row = dict(zip(header, values))
                if len(values) != len(header):
                    # Missing/extra fields are a record-level contract violation.
                    row["_shape_error"] = True
                raw_minutes = row.get("minutes")
                if isinstance(raw_minutes, str) and re.fullmatch(r"[0-9]+", raw_minutes):
                    row["minutes"] = int(raw_minutes)
                row["source"] = {"record": number, "physical_start": start, "physical_end": end}
                if row.pop("_shape_error", False):
                    row["minutes"] = None
                rows.append(row)
            return rows
    except (OSError, UnicodeError, csv.Error) as error:
        raise InputError(f"READ_ERROR: {error}") from error
