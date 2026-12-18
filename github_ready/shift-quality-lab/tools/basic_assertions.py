"""Run before pytest: independently hand-calculated facts, nonzero on AssertionError."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shift_quality.report import build_report


def row(sid="S1", minutes=60, status="completed"):
    return {"shift_id": sid, "employee_id": "E1", "site_id": "SITE-A", "minutes": minutes, "status": status}


def main():
    assert build_report([])["summary"] == {"accepted_count": 0, "rejected_count": 0,
        "completed_count": 0, "cancelled_count": 0, "worked_minutes": 0}
    duplicate = build_report([row(), row(minutes=30)])
    assert duplicate["accepted"] == [row()]
    assert duplicate["summary"]["worked_minutes"] == 60
    assert duplicate["rejected"][0]["code"] == "DUPLICATE_SHIFT"
    unknown = build_report([row(status="unknown")])
    assert unknown["summary"]["accepted_count"] == 0
    assert unknown["rejected"][0]["code"] == "STATUS"
    retry = build_report([row(minutes=-1), row(minutes=30)])
    assert retry["accepted"] == [row(minutes=30)], "invalid first row must not reserve its ID"
    assert retry["summary"]["worked_minutes"] == 30
    normal = build_report([row(), row("S2", 30), row("S3", 90, "cancelled")])
    assert normal["summary"] == {"accepted_count": 3, "rejected_count": 0,
        "completed_count": 2, "cancelled_count": 1, "worked_minutes": 90}
    print("5 independent baseline scenarios passed")


if __name__ == "__main__":
    main()
