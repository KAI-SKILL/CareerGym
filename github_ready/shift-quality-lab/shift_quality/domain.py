"""Pure actual-shift rules. No file/database/UI access and no mutable global state."""
from copy import deepcopy

REQUIRED = ("shift_id", "employee_id", "site_id", "minutes", "status")


def validation_code(row):
    """Return one stable machine error code, or None; caller input is untouched."""
    if not isinstance(row, dict):
        return "ROW_TYPE"
    for field in ("shift_id", "employee_id", "site_id"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            return "IDENTIFIER"
    if type(row.get("minutes")) is not int or not 0 <= row["minutes"] <= 1440:
        return "MINUTES"
    if row.get("status") not in ("completed", "cancelled"):
        return "STATUS"
    if "notes" in row and not isinstance(row["notes"], str):
        return "NOTES"
    return None


def clean_records(rows):
    """Return accepted/rejected lists; first valid ID wins, accepted preserve input order."""
    accepted, rejected, seen = [], [], set()
    for number, original in enumerate(rows, 1):
        row = deepcopy(original)
        code = validation_code(row)
        if code is None and row["shift_id"] in seen:
            code = "DUPLICATE_SHIFT"
        if code is not None:
            rejected.append({"record": number, "code": code, "row": row})
            continue
        seen.add(row["shift_id"])
        accepted.append(row)
    return {"accepted": accepted, "rejected": rejected}
