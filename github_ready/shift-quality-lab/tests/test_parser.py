from hashlib import sha256
from pathlib import Path
import pytest
from shift_quality.parser import InputError, read_csv
from shift_quality.report import build_report

ROOT = Path(__file__).resolve().parents[1]


def test_fixture_report_hand_calculated():
    source = ROOT / "fixtures/shifts.csv"
    digest = sha256(source.read_bytes()).hexdigest()
    report = build_report(read_csv(source))
    assert report["summary"] == {"accepted_count": 5, "rejected_count": 4, "completed_count": 4,
                                 "cancelled_count": 1, "worked_minutes": 135}
    assert [r["shift_id"] for r in report["accepted"]] == ["S001", "S002", "S003", "S004", "S006"]
    assert sorted(item["code"] for item in report["rejected"]) == ["DUPLICATE_SHIFT", "IDENTIFIER", "MINUTES", "STATUS"]
    assert report["accepted"][0]["notes"] == "training, synthetic"
    second = report["accepted"][1]
    assert second["notes"] == "line one\nline two"
    assert second["source"] == {"record": 2, "physical_start": 3, "physical_end": 4}
    assert sha256(source.read_bytes()).hexdigest() == digest


def test_bom_optional_notes_and_memory_equivalence(tmp_path):
    source = tmp_path / "bom.csv"
    source.write_text("shift_id,employee_id,site_id,minutes,status\nS1,E1,SITE-A,60,completed\n", encoding="utf-8-sig")
    rows = read_csv(source)
    assert rows[0]["minutes"] == 60
    stripped = [{k: v for k, v in r.items() if k != "source"} for r in rows]
    assert build_report(stripped) == {"accepted": [{"shift_id": "S1", "employee_id": "E1", "site_id": "SITE-A", "minutes": 60, "status": "completed"}], "rejected": [],
        "summary": {"accepted_count": 1, "rejected_count": 0, "completed_count": 1, "cancelled_count": 0, "worked_minutes": 60}}


@pytest.mark.parametrize("content,code", [("", "EMPTY_FILE"), ("shift_id,minutes\n", "MISSING_COLUMNS"),
    ("shift_id,employee_id,site_id,minutes,status,status\n", "DUPLICATE_COLUMNS"),
    ("shift_id,employee_id,site_id,minutes,status,extra\n", "UNKNOWN_COLUMNS"),
    ('shift_id,employee_id,site_id,minutes,status\n"unterminated', "READ_ERROR")])
def test_file_errors(tmp_path, content, code):
    source = tmp_path / "bad.csv"
    source.write_text(content, encoding="utf-8")
    with pytest.raises(InputError, match=code):
        read_csv(source)


def test_missing_file(tmp_path):
    with pytest.raises(InputError, match="READ_ERROR"):
        read_csv(tmp_path / "absent.csv")


def test_header_only_empty_batch(tmp_path):
    source = tmp_path / "empty-batch.csv"
    source.write_text("shift_id,employee_id,site_id,minutes,status\n", encoding="utf-8")
    assert build_report(read_csv(source))["summary"]["accepted_count"] == 0


@pytest.mark.parametrize("value", ["60.0", "-1", "True", " 60", "", "1441"])
def test_csv_minutes_not_coerced(tmp_path, value):
    source = tmp_path / "bad-minutes.csv"
    source.write_text(f"shift_id,employee_id,site_id,minutes,status\nS1,E1,A,{value},completed\n", encoding="utf-8")
    assert build_report(read_csv(source))["rejected"][0]["code"] == "MINUTES"
