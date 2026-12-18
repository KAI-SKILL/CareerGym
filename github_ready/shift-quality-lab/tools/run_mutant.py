"""Safely reproduce a known defect in a disposable copy; return the REAL child exit code."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = {
    "empty-status": ("domain.py", "        code = validation_code(row)",
        '        if row.get("status") == "":\n            row["status"] = "completed"\n        code = validation_code(row)',
        "tests/test_domain.py::test_empty_status_is_rejected"),
    "cross-call": ("domain.py", "def clean_records(rows):", "_SHARED_SEEN = set()\n\ndef clean_records(rows):",
        "tests/test_domain.py::test_no_cross_call_state_and_input_unchanged"),
    "early-dedup": ("domain.py", "        code = validation_code(row)",
        '        was_seen = row.get("shift_id") in seen\n        seen.add(row.get("shift_id"))\n        code = validation_code(row)\n        if code is None and not was_seen:\n            seen.discard(row["shift_id"])',
        "tests/test_domain.py::test_invalid_then_valid_same_id"),
    "shortage-boundary": ("planning.py", 'max(item["required_headcount"] - item["active"], 0)',
        'max(item["required_headcount"] - item["active"] + 1, 0)',
        "tests/test_planning.py::test_shortage_zero_at_exact_demand")
}


def run_mutant(name, basic=False):
    destination = ROOT / "runtime" / "mutants" / (name + "-" + uuid.uuid4().hex[:10])
    destination.mkdir(parents=True)
    for folder in ("shift_quality", "tests", "tools"):
        shutil.copytree(ROOT / folder, destination / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(ROOT / "pytest.ini", destination / "pytest.ini")
    filename, old, new, target = MUTANTS[name]
    source = destination / "shift_quality" / filename
    original = source.read_text(encoding="utf-8")
    if original.count(old) != 1:
        raise RuntimeError("mutation anchor must occur exactly once")
    changed = original.replace(old, new)
    if name == "cross-call":
        anchor = "    accepted, rejected, seen = [], [], set()"
        if changed.count(anchor) != 1:
            raise RuntimeError("state mutation anchor missing")
        changed = changed.replace(anchor, "    accepted, rejected, seen = [], [], _SHARED_SEEN")
    source.write_text(changed, encoding="utf-8")
    relative = str(destination.relative_to(ROOT))
    command = [sys.executable, "tools/basic_assertions.py"] if basic else [sys.executable, "-m", "pytest", "-q", target, "--junitxml=result.xml"]
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    env.pop("PYTHONPATH", None)
    completed = subprocess.run(command, cwd=destination, capture_output=True, text=True, timeout=45, env=env)
    (destination / "stdout.log").write_text(completed.stdout, encoding="utf-8")
    (destination / "stderr.log").write_text(completed.stderr, encoding="utf-8")
    result = {"mutant": name, "mode": "assert" if basic else "pytest", "returncode": completed.returncode,
              "target": "tools/basic_assertions.py" if basic else target, "directory": relative,
              "actual_child_process": True, "source_modified": False}
    (destination / "run.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result, completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mutant", choices=sorted(MUTANTS))
    parser.add_argument("--basic", action="store_true", help="run early independent assertions instead of pytest")
    args = parser.parse_args()
    result, completed = run_mutant(args.mutant, args.basic)
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    print(json.dumps(result), file=sys.stderr)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
