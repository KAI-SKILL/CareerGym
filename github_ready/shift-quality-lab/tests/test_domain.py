from copy import deepcopy
import pytest
from shift_quality.report import build_report
from shift_quality.presentation import chinese_summary


def row(shift_id="S1", minutes=60, status="completed", employee_id="E1", site_id="SITE-A"):
    return dict(shift_id=shift_id, employee_id=employee_id, site_id=site_id, minutes=minutes, status=status)


def reject_content(report):
    # Rejection ordering is deliberately not an assertion. Contents and multiplicity matter.
    from collections import Counter
    import json
    return Counter(json.dumps(item, sort_keys=True) for item in report["rejected"])


def test_empty_input():
    assert build_report([]) == {"accepted": [], "rejected": [], "summary": {
        "accepted_count": 0, "rejected_count": 0, "completed_count": 0,
        "cancelled_count": 0, "worked_minutes": 0}}


def test_normal_same_employee_two_shifts():
    result = build_report([row("S1", 60), row("S2", 30, site_id="SITE-B"), row("S3", 90, "cancelled")])
    assert [r["shift_id"] for r in result["accepted"]] == ["S1", "S2", "S3"]
    assert result["summary"] == {"accepted_count": 3, "rejected_count": 0, "completed_count": 2,
                                 "cancelled_count": 1, "worked_minutes": 90}


def test_duplicate_first_valid_wins():
    result = build_report([row("S1", 60), row("S1", 30)])
    assert result["accepted"] == [row("S1", 60)]
    assert result["summary"]["worked_minutes"] == 60
    assert reject_content(result) == reject_content({"rejected": [{"record": 2, "code": "DUPLICATE_SHIFT", "row": row("S1", 30)}]})


def test_invalid_then_valid_same_id():
    result = build_report([row("S1", -1), row("S1", 30)])
    assert result["accepted"] == [row("S1", 30)]
    assert result["summary"]["worked_minutes"] == 30
    assert reject_content(result) == reject_content({"rejected": [{"record": 1, "code": "MINUTES", "row": row("S1", -1)}]})


def test_empty_status_is_rejected():
    result = build_report([row(status="")])
    assert result["accepted"] == []
    assert result["summary"]["worked_minutes"] == 0
    assert result["rejected"][0]["code"] == "STATUS"


@pytest.mark.parametrize("status", ["unknown", "COMPLETED", " completed", None, False, 1, [], {}])
def test_status_strict(status):
    assert build_report([row(status=status)])["rejected"][0]["code"] == "STATUS"


@pytest.mark.parametrize("minutes", [-1, 1441, True, 60.0, "60", None])
def test_minutes_strict(minutes):
    assert build_report([row(minutes=minutes)])["rejected"][0]["code"] == "MINUTES"


@pytest.mark.parametrize("minutes", [0, 1440])
def test_minutes_inclusive_boundaries(minutes):
    assert build_report([row(minutes=minutes)])["summary"]["worked_minutes"] == minutes


def test_no_cross_call_state_and_input_unchanged():
    source = [row("S1", 60)]
    before = deepcopy(source)
    first = build_report(source)
    second = build_report(source)
    # Both calls checked against literal business facts, not just against one another.
    assert first["accepted"] == [row("S1", 60)]
    assert second["accepted"] == [row("S1", 60)]
    assert second["summary"]["worked_minutes"] == 60
    first["accepted"][0]["minutes"] = 999
    assert source == before
    assert second["accepted"][0]["minutes"] == 60


def test_reordered_distinct_ids_preserve_input_order_and_total():
    result = build_report([row("S2", 30), row("S1", 60), row("BAD", -1)])
    assert [r["shift_id"] for r in result["accepted"]] == ["S2", "S1"]
    assert result["summary"]["worked_minutes"] == 90
    assert result["summary"]["rejected_count"] == 1


def test_rejection_content_not_order():
    result = build_report([row("B", -1), row("C", status="unknown")])
    expected = {"rejected": [{"record": 2, "code": "STATUS", "row": row("C", status="unknown")},
                             {"record": 1, "code": "MINUTES", "row": row("B", -1)}]}
    assert reject_content(result) == reject_content(expected)


def test_two_callers_same_facts():
    output = chinese_summary([row("S1", 60), row("S2", 30, "cancelled")])
    assert output["report"]["summary"]["worked_minutes"] == 60
    assert output["message"] == "接受 2 条，拒绝 0 条，完成工时 60 分钟。"


@pytest.mark.parametrize("identifier", ["", "  ", None, 2])
def test_identifier_missing_or_wrong_type(identifier):
    assert build_report([row(employee_id=identifier)])["rejected"][0]["code"] == "IDENTIFIER"
