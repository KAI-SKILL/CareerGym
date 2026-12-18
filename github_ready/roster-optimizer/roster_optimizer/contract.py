"""Strict versioned input contract. No solver dependency."""
from datetime import datetime, timezone
import json
from pathlib import Path

BASE_RULES = {"qualification", "availability", "coverage", "no_overlap"}
SUPPORTED_RULES = BASE_RULES | {"max_assignments"}
VERSION = "roster-v1"


class ContractError(ValueError):
    pass


def exact_keys(value, required, optional=(), location="object"):
    if not isinstance(value, dict):
        raise ContractError(f"{location}: expected object")
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise ContractError(f"{location}: missing={sorted(missing)}, unsupported={sorted(extra)}")


def integer(value, location, maximum=1_000_000):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ContractError(f"{location}: expected integer in [0,{maximum}]")
    return value


def identifiers(value, location):
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ContractError(f"{location}: expected list of nonempty strings")
    if len(value) != len(set(value)):
        raise ContractError(f"{location}: duplicate identifiers")
    return set(value)


def instant(value):
    if not isinstance(value, str):
        raise ContractError("time: expected ISO 8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"invalid timestamp: {value}") from exc
    if parsed.tzinfo is None or parsed.second or parsed.microsecond or parsed.utcoffset().total_seconds() % 60:
        raise ContractError("time: explicit UTC offset and whole minutes required")
    return parsed.astimezone(timezone.utc)


def overlap(left, right):
    """Half-open absolute-time intervals; touching endpoints do not overlap."""
    return instant(left["start"]) < instant(right["end"]) and instant(right["start"]) < instant(left["end"])


def validate_problem(problem):
    exact_keys(problem, ["schema_version", "enabled_rules", "cost_unit", "shift_types", "employees", "slots", "metadata"], location="problem")
    if problem["schema_version"] != VERSION:
        raise ContractError(f"unsupported schema_version: {problem['schema_version']!r}")
    rules = identifiers(problem["enabled_rules"], "enabled_rules")
    if rules - SUPPORTED_RULES or BASE_RULES - rules:
        raise ContractError(f"unsupported rules={sorted(rules-SUPPORTED_RULES)}; missing base rules={sorted(BASE_RULES-rules)}")
    if problem["cost_unit"] != "synthetic_point":
        raise ContractError("cost_unit must be synthetic_point, not wages or real savings")
    exact_keys(problem["metadata"], ["synthetic", "description"], location="metadata")
    if problem["metadata"]["synthetic"] is not True or not isinstance(problem["metadata"]["description"], str):
        raise ContractError("metadata must declare synthetic=true and string description")
    types = identifiers(problem["shift_types"], "shift_types")
    if not isinstance(problem["slots"], list) or not isinstance(problem["employees"], list):
        raise ContractError("employees and slots must be arrays")
    for slot in problem["slots"]:
        exact_keys(slot, ["id", "type", "start", "end", "coverage"], location="slot")
        if not isinstance(slot["type"], str) or slot["type"] not in types:
            raise ContractError("slot type not in shift_types")
        if type(slot["coverage"]) is not int or slot["coverage"] != 1:
            raise ContractError("roster-v1 supports coverage=1 only")
        if instant(slot["end"]) <= instant(slot["start"]):
            raise ContractError("slot end must be strictly after start")
    slot_ids = identifiers([s["id"] for s in problem["slots"]], "slot ids")
    for employee in problem["employees"]:
        exact_keys(employee, ["id", "qualifications", "available_slots", "max_assignments", "costs"], location="employee")
        if identifiers(employee["qualifications"], "qualifications") - types:
            raise ContractError("unknown qualification")
        if identifiers(employee["available_slots"], "available_slots") - slot_ids:
            raise ContractError("availability references unknown slot")
        integer(employee["max_assignments"], "max_assignments")
        if not isinstance(employee["costs"], dict) or set(employee["costs"]) != slot_ids:
            raise ContractError("costs must specify every slot exactly once for every employee")
        for cost in employee["costs"].values():
            integer(cost, "costs value")
    identifiers([e["id"] for e in problem["employees"]], "employee ids")
    if len(problem["slots"]) * 1_000_000 >= 2**53:
        raise ContractError("objective exceeds exact numeric range")
    return problem


def no_duplicate_keys(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ContractError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=no_duplicate_keys)
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError(str(exc)) from exc


def load_problem(path):
    return validate_problem(read_json(path))
