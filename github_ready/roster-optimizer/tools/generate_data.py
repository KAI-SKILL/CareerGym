"""Print deterministic synthetic fixture data or compare it with the committed inputs.

Default check never modifies tracked data. --output-dir must be an output folder.
"""
from datetime import datetime, timedelta, timezone
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def problem(description, employees, slots, types=("day", "night")):
    return {"schema_version": "roster-v1", "enabled_rules": ["qualification", "availability", "coverage", "no_overlap", "max_assignments"], "cost_unit": "synthetic_point", "shift_types": list(types), "employees": employees, "slots": slots, "metadata": {"synthetic": True, "description": description}}


def slot(identifier, start, kind="day", hours=1):
    return {"id": identifier, "type": kind, "start": start.isoformat(), "end": (start + timedelta(hours=hours)).isoformat(), "coverage": 1}


def employee(identifier, slots, costs, maximum=2, qualifications=("day", "night")):
    return {"id": identifier, "qualifications": list(qualifications), "available_slots": [s["id"] for s in slots], "max_assignments": maximum, "costs": {s["id"]: c for s, c in zip(slots, costs)}}


def fixtures():
    start = datetime(2026, 1, 5, 0, tzinfo=timezone.utc)
    two = [slot("flex", start), slot("exclusive", start + timedelta(hours=1), "night")]
    tiny = problem("Two independent slots; optimum A/flex=1 + B/exclusive=2 => 3 points.", [employee("A", two, [1, 8]), employee("B", two, [5, 2])], two)
    trap = problem("Flexible first, exclusive second. Greedy A/flex fails; B/flex and A/exclusive cost 3.", [employee("A", two, [1, 1], 1), employee("B", two, [2, 2], 1, ("day",))], two)
    empty = problem("Empty instance has one empty assignment at zero cost.", [], [])
    impossible = problem("Night shift without a night-qualified employee is provably infeasible.", [employee("A", two[1:], [1], 1, ("day",))], two[1:])
    many = [slot(f"s{i:02}", start + timedelta(hours=i)) for i in range(17)]
    limit = problem("2^17=131072 combinations; exhaustive limit exceeded but CP-SAT can prove optimum 17.", [employee("A", many, [1]*17, 17), employee("B", many, [2]*17, 17)], many)
    types = ("morning", "afternoon", "night")
    week_slots = [slot(f"d{day+1}-{kind}", start + timedelta(days=day, hours=8*kind_index), kind, 8) for day in range(7) for kind_index, kind in enumerate(types)]
    employees = []
    for i in range(8):
        worker = employee(f"E{i+1:02}", week_slots, [10 + 2*i + ((j+i) % 5) for j in range(21)], 3, types if i >= 2 else types[:2])
        worker["available_slots"] = [s["id"] for j, s in enumerate(week_slots) if (j+i) % 11 != 0]
        employees.append(worker)
    week = problem("Eight fictional employees, seven start dates, three 8-hour shift types; cap is assignment COUNT, never weekly labor hours.", employees, week_slots, types)
    return {"tiny": tiny, "greedy_trap": trap, "empty": empty, "infeasible": impossible, "enum_limit": limit, "week": week}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir")
    args = parser.parse_args()
    for name, value in fixtures().items():
        if args.output_dir:
            from roster_optimizer.report import write_json
            write_json(Path(args.output_dir) / f"{name}.json", value)
        else:
            actual = json.loads((Path("data") / f"{name}.json").read_text(encoding="utf-8"))
            if actual != value:
                raise SystemExit(f"data/{name}.json differs from deterministic generator")
    print("Six synthetic fixtures generated." if args.output_dir else "Six committed synthetic fixtures match the deterministic generator.")


if __name__ == "__main__":
    main()
