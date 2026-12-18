"""Frozen teaching monolith: CSV parsing, validation, SQLite aggregation and publication.

Keep this only as the before-refactor specimen. It is not a second production API.
The new pure domain removes the unnecessary SQL aggregation dependency; SQL adapter
removal is checked against manually written golden values and the old CLI contract.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile


def legacy_report(source):
    required = {"shift_id", "employee_id", "site_id", "minutes", "status"}
    accepted, rejected, seen = [], [], set()
    try:
        with Path(source).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader, None)
            if header is None:
                raise ValueError("EMPTY_FILE: missing CSV header")
            if len(set(header)) != len(header):
                raise ValueError("DUPLICATE_COLUMNS: header names must be unique")
            if not required.issubset(header):
                raise ValueError("MISSING_COLUMNS: " + ",".join(sorted(required-set(header))))
            if set(header)-required-{"notes"}:
                raise ValueError("UNKNOWN_COLUMNS: only optional notes is supported")
            previous = reader.line_num
            for number, cells in enumerate(reader, 1):
                record = dict(zip(header, cells))
                raw = record.get("minutes")
                if isinstance(raw, str) and re.fullmatch(r"[0-9]+", raw):
                    record["minutes"] = int(raw)
                if len(cells) != len(header):
                    record["minutes"] = None
                record["source"] = {"record": number, "physical_start": previous + 1, "physical_end": reader.line_num}
                previous = reader.line_num
                code = None
                if any(not isinstance(record.get(key), str) or not record[key].strip()
                       for key in ("shift_id", "employee_id", "site_id")):
                    code = "IDENTIFIER"
                elif type(record.get("minutes")) is not int or not 0 <= record["minutes"] <= 1440:
                    code = "MINUTES"
                elif record.get("status") not in ("completed", "cancelled"):
                    code = "STATUS"
                elif record["shift_id"] in seen:
                    code = "DUPLICATE_SHIFT"
                if code:
                    rejected.append({"record": number, "code": code, "row": record})
                else:
                    seen.add(record["shift_id"])
                    accepted.append(record)
    except (OSError, UnicodeError, csv.Error) as error:
        raise ValueError(f"READ_ERROR: {error}") from error
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE actuals (minutes INTEGER NOT NULL, status TEXT NOT NULL)")
        connection.executemany("INSERT INTO actuals VALUES (?, ?)", [(r["minutes"], r["status"]) for r in accepted])
        count, minutes = connection.execute("SELECT COUNT(*), COALESCE(SUM(minutes),0) FROM actuals WHERE status='completed'").fetchone()
    finally:
        connection.close()
    return {"accepted": accepted, "rejected": rejected, "summary": {"accepted_count": len(accepted),
        "rejected_count": len(rejected), "completed_count": count, "cancelled_count": len(accepted)-count, "worked_minutes": minutes}}


def main():
    parser = argparse.ArgumentParser(description="Frozen before-refactor CLI")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    temporary = None
    try:
        if args.input.resolve() == args.output.resolve() or (args.output.exists() and args.input.exists() and args.output.samefile(args.input)):
            raise ValueError("INPUT_OUTPUT_CONFLICT: never overwrite source input")
        report = legacy_report(args.input)
        text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, prefix=".report-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if args.overwrite:
            os.replace(temporary, args.output)
        else:
            os.link(temporary, args.output)
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    sys.stdout.write(text)
    print(f"accepted={report['summary']['accepted_count']} rejected={report['summary']['rejected_count']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
