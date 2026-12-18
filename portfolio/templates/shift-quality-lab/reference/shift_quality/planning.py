"""Planning is separate from actual worked time. Snapshot + safe status transition."""
from copy import deepcopy


def summarize_plan(requirements, assignments):
    """Validate snapshot; return per-shift counts and explicit capacity violations.

    Shape/identity errors raise ValueError. An already-overbooked snapshot remains
    observable, but is marked infeasible. No extra actual hours/cost are created.
    """
    if not isinstance(requirements, dict) or not isinstance(assignments, list):
        raise ValueError("PLAN_TYPE")
    result = {}
    for shift_id, requirement in requirements.items():
        if not isinstance(shift_id, str) or not shift_id.strip() or not isinstance(requirement, dict):
            raise ValueError("REQUIREMENT")
        demand, capacity = requirement.get("required_headcount"), requirement.get("capacity")
        if type(demand) is not int or type(capacity) is not int or not 0 <= demand <= capacity:
            raise ValueError("DEMAND_CAPACITY")
        result[shift_id] = {"required_headcount": demand, "capacity": capacity, "active": 0, "cancelled": 0}
    identities, employee_shifts = set(), set()
    for assignment in assignments:
        if not isinstance(assignment, dict):
            raise ValueError("ASSIGNMENT")
        if any(not isinstance(assignment.get(field), str) or not assignment[field].strip()
               for field in ("assignment_id", "employee_id", "shift_id")):
            raise ValueError("ASSIGNMENT_ID")
        if assignment.get("status") not in ("active", "cancelled"):
            raise ValueError("ASSIGNMENT_STATUS")
        aid, sid, eid = (assignment[field] for field in ("assignment_id", "shift_id", "employee_id"))
        if sid not in result:
            raise ValueError("UNKNOWN_SHIFT")
        if aid in identities or (sid, eid) in employee_shifts:
            raise ValueError("DUPLICATE_ASSIGNMENT")
        identities.add(aid)
        employee_shifts.add((sid, eid))
        result[sid][assignment["status"]] += 1
    for item in result.values():
        item["shortage"] = max(item["required_headcount"] - item["active"], 0)
        item["over_demand"] = max(item["active"] - item["required_headcount"], 0)
        item["over_capacity"] = max(item["active"] - item["capacity"], 0)
        item["feasible"] = item["over_capacity"] == 0
    return {"shifts": result, "feasible": all(item["feasible"] for item in result.values())}


def change_status(requirements, assignments, assignment_id, status):
    """Return a fresh snapshot; restore/cancel uses same identity, forbids overcapacity."""
    if status not in ("active", "cancelled"):
        raise ValueError("ASSIGNMENT_STATUS")
    summarize_plan(requirements, assignments)
    updated = deepcopy(assignments)
    matches = [row for row in updated if row["assignment_id"] == assignment_id]
    if len(matches) != 1:
        raise ValueError("UNKNOWN_ASSIGNMENT")
    matches[0]["status"] = status
    if not summarize_plan(requirements, updated)["feasible"]:
        raise ValueError("CAPACITY_EXCEEDED")
    return updated
