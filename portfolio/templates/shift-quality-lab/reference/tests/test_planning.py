from copy import deepcopy
import json
from pathlib import Path
import pytest
from shift_quality.planning import summarize_plan, change_status
from shift_quality.report import build_report


def assignment(aid="A1", eid="E1", status="active"):
    return {"assignment_id": aid, "employee_id": eid, "shift_id": "S1", "status": status}


@pytest.mark.parametrize("demand,capacity,active,cancelled,shortage,excess,over", [
    (0, 1, 0, 0, 0, 0, 0), (2, 3, 0, 0, 2, 0, 0), (2, 3, 1, 0, 1, 0, 0),
    (1, 3, 2, 0, 0, 1, 0), (1, 1, 2, 0, 0, 1, 1), (1, 2, 0, 1, 1, 0, 0)])
def test_six_hand_calculated_boundaries(demand, capacity, active, cancelled, shortage, excess, over):
    rows = [assignment(f"A{i}", f"E{i}") for i in range(active)]
    rows += [assignment(f"C{i}", f"CE{i}", "cancelled") for i in range(cancelled)]
    result = summarize_plan({"S1": {"required_headcount": demand, "capacity": capacity}}, rows)
    assert result["shifts"]["S1"] == {"required_headcount": demand, "capacity": capacity,
        "active": active, "cancelled": cancelled, "shortage": shortage, "over_demand": excess,
        "over_capacity": over, "feasible": over == 0}


def test_shortage_zero_at_exact_demand():
    result = summarize_plan({"S1": {"required_headcount": 1, "capacity": 2}}, [assignment()])
    assert result["shifts"]["S1"]["shortage"] == 0


@pytest.mark.parametrize("demand,capacity", [(True, 2), (1, False), (-1, 2), (3, 2), (1.0, 2), (1, "2")])
def test_invalid_requirement_types(demand, capacity):
    with pytest.raises(ValueError, match="DEMAND_CAPACITY"):
        summarize_plan({"S1": {"required_headcount": demand, "capacity": capacity}}, [])


def test_cancel_restore_same_identity_and_no_mutation():
    requirements = {"S1": {"required_headcount": 1, "capacity": 2}}
    original = [assignment()]
    cancelled = change_status(requirements, original, "A1", "cancelled")
    restored = change_status(requirements, cancelled, "A1", "active")
    assert original == [assignment()]
    assert cancelled == [assignment(status="cancelled")]
    assert restored == [assignment()]
    assert summarize_plan(requirements, restored)["shifts"]["S1"]["active"] == 1
    assert build_report([])["summary"]["worked_minutes"] == 0  # planning produced no actual record
    assert "worked_minutes" not in summarize_plan(requirements, restored)


def test_allow_over_demand_but_refuse_over_capacity():
    requirements = {"S1": {"required_headcount": 1, "capacity": 2}}
    rows = [assignment(), assignment("A2", "E2", "cancelled"), assignment("A3", "E3", "cancelled")]
    two = change_status(requirements, rows, "A2", "active")
    assert summarize_plan(requirements, two)["shifts"]["S1"]["over_demand"] == 1
    before = deepcopy(two)
    with pytest.raises(ValueError, match="CAPACITY_EXCEEDED"):
        change_status(requirements, two, "A3", "active")
    assert two == before


@pytest.mark.parametrize("rows", [[assignment(), assignment("A2", "E1", "cancelled")],
                                  [assignment(), assignment("A1", "E2")]])
def test_duplicate_identity_or_employee_shift(rows):
    with pytest.raises(ValueError, match="DUPLICATE_ASSIGNMENT"):
        summarize_plan({"S1": {"required_headcount": 1, "capacity": 3}}, rows)


@pytest.mark.parametrize("status", ["completed", "", True, None])
def test_assignment_status_contract(status):
    with pytest.raises(ValueError, match="ASSIGNMENT_STATUS"):
        summarize_plan({"S1": {"required_headcount": 1, "capacity": 3}}, [assignment(status=status)])


def test_fixture_plan_separate_from_actual_fixture():
    root = Path(__file__).resolve().parents[1]
    plan = json.loads((root / "fixtures/planning.json").read_text(encoding="utf-8"))
    result = summarize_plan(plan["requirements"], plan["assignments"])
    assert len(result["shifts"]) == 6
    assert result["shifts"]["P-cancelled"]["shortage"] == 1
    assert result["feasible"] is False
    assert all("worked_minutes" not in item for item in result["shifts"].values())


def test_missing_assignment_status_is_contract_error():
    missing = assignment()
    del missing["status"]
    with pytest.raises(ValueError, match="ASSIGNMENT_STATUS"):
        summarize_plan({"S1": {"required_headcount": 1, "capacity": 2}}, [missing])
