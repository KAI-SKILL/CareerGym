"""Independent hard-rule/cost checker: imports neither solvers nor OR-Tools."""
from collections import Counter, defaultdict
from .contract import validate_problem, instant


def verify(problem, candidate):
    validate_problem(problem)
    violations = []

    def add(rule, message, **context):
        violations.append({"rule": rule, "message": message, **context})

    if not isinstance(candidate, dict):
        return {"valid": False, "violations": [{"rule": "format", "message": "candidate must be object"}], "checked_rules": problem["enabled_rules"], "calculated_cost": None, "covered_slots": 0}
    if "schema_version" in candidate and candidate["schema_version"] != problem["schema_version"]:
        add("contract", "candidate declares a different or unsupported rule version")
    if "enabled_rules" in candidate:
        declared = candidate["enabled_rules"]
        if not isinstance(declared, list) or not all(isinstance(x, str) for x in declared) or len(set(declared)) != len(declared) or set(declared) != set(problem["enabled_rules"]):
            add("contract", "candidate rule set differs from the requested checked rule set")
    if "cost_unit" in candidate and candidate["cost_unit"] != problem["cost_unit"]:
        add("cost", "candidate cost unit differs from the input contract")
    rows = candidate.get("assignments")
    if not isinstance(rows, list):
        rows = []
        add("format", "assignments must be array")
    employees = {e["id"]: e for e in problem["employees"]}
    slots = {s["id"]: s for s in problem["slots"]}
    seen = Counter()
    per_employee = defaultdict(list)
    calculated_cost = 0
    cost_known = True
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != {"slot_id", "employee_id"} or not all(isinstance(v, str) for v in row.values()):
            add("format", "assignment needs exactly string slot_id and employee_id", row=i)
            cost_known = False
            continue
        slot_id, employee_id = row["slot_id"], row["employee_id"]
        seen[slot_id] += 1
        if slot_id not in slots:
            add("coverage", "unknown slot", slot_id=slot_id)
            cost_known = False
        if employee_id not in employees:
            add("identity", "unknown employee", employee_id=employee_id)
            cost_known = False
        if slot_id not in slots or employee_id not in employees:
            continue
        slot, employee = slots[slot_id], employees[employee_id]
        calculated_cost += employee["costs"][slot_id]
        if slot["type"] not in employee["qualifications"]:
            add("qualification", "employee lacks shift qualification", slot_id=slot_id, employee_id=employee_id)
        if slot_id not in employee["available_slots"]:
            add("availability", "employee unavailable", slot_id=slot_id, employee_id=employee_id)
        per_employee[employee_id].append(slot)
    for slot_id in slots:
        if seen[slot_id] != 1:
            add("coverage", "slot must occur exactly once", slot_id=slot_id, actual=seen[slot_id], required=1)
    for employee_id, assigned_slots in per_employee.items():
        if "max_assignments" in problem["enabled_rules"] and len(assigned_slots) > employees[employee_id]["max_assignments"]:
            add("max_assignments", "employee exceeds count cap", employee_id=employee_id, actual=len(assigned_slots), maximum=employees[employee_id]["max_assignments"])
        for i, left in enumerate(assigned_slots):
            for right in assigned_slots[i+1:]:
                # Direct comparison here is independent of solver eligibility/overlap helpers.
                if instant(left["start"]) < instant(right["end"]) and instant(right["start"]) < instant(left["end"]):
                    add("no_overlap", "overlapping absolute-time intervals", employee_id=employee_id, slots=[left["id"], right["id"]])
    supplied_cost = candidate.get("cost")
    if type(supplied_cost) is not int or supplied_cost < 0:
        add("cost", "cost must be nonnegative integer")
    elif not cost_known or supplied_cost != calculated_cost:
        add("cost", "declared cost differs from independent sum", declared=supplied_cost, calculated=calculated_cost if cost_known else None)
    return {"valid": not violations, "violations": violations, "checked_rules": list(problem["enabled_rules"]), "calculated_cost": calculated_cost if cost_known else None, "cost_unit": problem["cost_unit"], "covered_slots": sum(seen[s] == 1 for s in slots)}
