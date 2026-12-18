"""Greedy, bounded exhaustive search, and genuine OR-Tools CP-SAT."""
from itertools import product
import math
import time
from .contract import validate_problem, overlap, ContractError
from .checker import verify

ENUMERATION_LIMIT = 100_000


def candidates(problem, slot):
    return [e for e in problem["employees"] if slot["type"] in e["qualifications"] and slot["id"] in e["available_slots"]]


def finish(problem, method, status, started, rows=None, **extra):
    result = {"method": method, "status": status, "candidate_available": rows is not None,
              "assignments": rows if rows is not None else [], "cost": None,
              "cost_unit": problem["cost_unit"], "schema_version": problem["schema_version"],
              "enabled_rules": list(problem["enabled_rules"]), **extra}
    if rows is not None:
        employees = {e["id"]: e for e in problem["employees"]}
        result["cost"] = sum(employees[r["employee_id"]]["costs"][r["slot_id"]] for r in rows)
        result["verification"] = verify(problem, result)
        if status in {"feasible", "optimal"} and not result["verification"]["valid"]:
            raise RuntimeError("solver candidate failed independent verification")
    else:
        result["verification"] = None
    result["elapsed_seconds"] = time.perf_counter() - started
    return result


def greedy(problem):
    validate_problem(problem)
    started = time.perf_counter()
    rows, uncovered = [], []
    assigned = {e["id"]: [] for e in problem["employees"]}
    for slot in problem["slots"]:
        chosen = None
        for employee in candidates(problem, slot):
            previous = assigned[employee["id"]]
            if "max_assignments" in problem["enabled_rules"] and len(previous) >= employee["max_assignments"]:
                continue
            if any(overlap(slot, old) for old in previous):
                continue
            chosen = employee
            break
        if chosen is None:
            uncovered.append({"slot_id": slot["id"], "reason": "no eligible employee remains under this greedy prefix; not an infeasibility proof"})
        else:
            assigned[chosen["id"]].append(slot)
            rows.append({"slot_id": slot["id"], "employee_id": chosen["id"]})
    return finish(problem, "greedy", "partial" if uncovered else "feasible", started, rows,
                  uncovered=uncovered, employee_order=[e["id"] for e in problem["employees"]], slot_order=[s["id"] for s in problem["slots"]], randomized=False)


def enumerate_micro(problem):
    validate_problem(problem)
    started = time.perf_counter()
    options = [candidates(problem, s) for s in problem["slots"]]
    combinations = math.prod(len(values) for values in options)
    if any(not values for values in options):
        return finish(problem, "enumerate", "infeasible", started, combinations=0, examined=0, reason="at least one slot has no qualified available candidate")
    if combinations > ENUMERATION_LIMIT:
        return finish(problem, "enumerate", "not_solved", started, combinations=combinations, examined=0, limit=ENUMERATION_LIMIT, reason="enumeration limit exceeded; feasibility unknown")
    best, best_cost, examined = None, None, 0
    for choice in product(*options):
        rows = [{"slot_id": s["id"], "employee_id": e["id"]} for s, e in zip(problem["slots"], choice)]
        cost = sum(e["costs"][s["id"]] for s, e in zip(problem["slots"], choice))
        checked = verify(problem, {"assignments": rows, "cost": cost})
        examined += 1
        if checked["valid"] and (best_cost is None or cost < best_cost):
            best, best_cost = rows, cost
    return finish(problem, "enumerate", "optimal" if best is not None else "infeasible", started, best,
                  combinations=combinations, examined=examined, limit=ENUMERATION_LIMIT, reason="exhaustive search completed")


def cp_status_name(status, cp_model):
    mapping = {cp_model.OPTIMAL: "optimal", cp_model.FEASIBLE: "feasible", cp_model.INFEASIBLE: "infeasible", cp_model.MODEL_INVALID: "model_invalid", cp_model.UNKNOWN: "unknown"}
    if status not in mapping:
        raise RuntimeError(f"unrecognized OR-Tools status: {status}")
    return mapping[status]


def solve_cp_sat(problem, time_limit=10.0, seed=17):
    validate_problem(problem)
    if isinstance(time_limit, bool) or not isinstance(time_limit, (float, int)) or not math.isfinite(time_limit) or time_limit < 0 or time_limit > 60:
        raise ContractError("time_limit must be finite in [0,60] seconds")
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ContractError("seed must be integer in [0,2^31)")
    import ortools
    from ortools.sat.python import cp_model

    started = time.perf_counter()
    parameters = {"max_time_in_seconds": time_limit, "random_seed": seed, "num_search_workers": 1}
    if not problem["slots"]:
        return finish(problem, "cp-sat", "optimal", started, [], execution="trivial_empty_proof", solver_version=ortools.__version__, parameters=parameters, model_size={"binary_variables": 0, "constraints": 0}, best_objective_bound=0)
    model = cp_model.CpModel()
    employees, slots = problem["employees"], problem["slots"]
    x = {(e["id"], s["id"]): model.new_bool_var(f"x_{i}_{j}") for i, e in enumerate(employees) for j, s in enumerate(slots)}
    for slot in slots:
        model.add(sum(x[e["id"], slot["id"]] for e in employees) == 1)
        for e in employees:
            if slot["type"] not in e["qualifications"] or slot["id"] not in e["available_slots"]:
                model.add(x[e["id"], slot["id"]] == 0)
    for e in employees:
        if "max_assignments" in problem["enabled_rules"]:
            model.add(sum(x[e["id"], s["id"]] for s in slots) <= e["max_assignments"])
        for i, left in enumerate(slots):
            for right in slots[i+1:]:
                if overlap(left, right):
                    model.add(x[e["id"], left["id"]] + x[e["id"], right["id"]] <= 1)
    model.minimize(sum(e["costs"][s["id"]] * x[e["id"], s["id"]] for e in employees for s in slots))
    size = {"binary_variables": len(x), "constraints": len(model.proto.constraints)}
    solver = cp_model.CpSolver()
    for key, value in parameters.items():
        setattr(solver.parameters, key, value)
    raw_status = solver.solve(model)
    status = cp_status_name(raw_status, cp_model)
    rows = None
    if status in {"optimal", "feasible"}:
        rows = [{"slot_id": s["id"], "employee_id": e["id"]} for s in slots for e in employees if solver.value(x[e["id"], s["id"]]) == 1]
    result = finish(problem, "cp-sat", status, started, rows, execution="ortools.CpSolver.solve", solver_version=ortools.__version__, parameters=parameters,
                    model_size=size, raw_status=solver.status_name(raw_status), solver_wall_seconds=solver.wall_time,
                    best_objective_bound=solver.best_objective_bound if rows is not None else None,
                    branches=solver.num_branches, conflicts=solver.num_conflicts)
    if rows is not None and result["cost"] != round(solver.objective_value):
        raise RuntimeError("decoded objective does not match solver objective")
    return result
