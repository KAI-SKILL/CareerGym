"""Finite evidence-producing verification; real pytest, never success inferred from printed words."""
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from run_mutant import MUTANTS, run_mutant

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts/evidence"


def xml_counts(path):
    cases = ET.parse(path).getroot().findall(".//testcase")
    return {"tests": len(cases), "failures": sum(c.find("failure") is not None for c in cases),
            "errors": sum(c.find("error") is not None for c in cases),
            "skipped": sum(c.find("skipped") is not None for c in cases)}


def run(label, arguments, expected_count=None):
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    env.pop("PYTHONPATH", None)
    result = subprocess.run([sys.executable, *arguments], cwd=ROOT, env=env, capture_output=True, text=True, timeout=45)
    (EVIDENCE / (label + ".stdout.log")).write_text(result.stdout, encoding="utf-8")
    (EVIDENCE / (label + ".stderr.log")).write_text(result.stderr, encoding="utf-8")
    record = {"label": label, "command": ["<project-python>", *arguments], "returncode": result.returncode}
    assert result.returncode == 0, f"{label} exited {result.returncode}; inspect artifacts/evidence/{label}.stderr.log"
    if expected_count is not None:
        counts = xml_counts(EVIDENCE / (label + ".xml"))
        assert counts == {"tests": expected_count, "failures": 0, "errors": 0, "skipped": 0}, counts
        record.update(counts)
    return record, result


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    target = ROOT / "artifacts/verification"
    target.mkdir(parents=True, exist_ok=True)
    (target / "latest.json").write_text(json.dumps({"status": "running", "learner_completion": False}) + "\n", encoding="utf-8")
    (target / "index.html").write_text("<!doctype html><meta charset=utf-8><title>Verification running</title><p>Verification running; no current pass.</p>", encoding="utf-8")
    records = []
    record, _ = run("basic", ["tools/basic_assertions.py"])
    records.append(record)
    _, collection = run("collect", ["-m", "pytest", "--collect-only", "-q"])
    nodes = [line.strip() for line in collection.stdout.splitlines() if line.startswith("tests/") and "::" in line]
    assert nodes and len(nodes) == len(set(nodes)), "empty or duplicate collection is not a pass"
    for label, extra in [("full", []), ("reverse", ["--reverse-order"])]:
        record, _ = run(label, ["-m", "pytest", "-q", *extra, f"--junitxml=artifacts/evidence/{label}.xml"], len(nodes))
        records.append(record)
    singles = []
    for index, node in enumerate(nodes, 1):
        label = f"single-{index:03d}"
        record, _ = run(label, ["-m", "pytest", "-q", node, f"--junitxml=artifacts/evidence/{label}.xml"], 1)
        singles.append({"node": node, "returncode": record["returncode"], "tests": record["tests"]})
    basic_mutant, child = run_mutant("early-dedup", basic=True)
    assert child.returncode == 1 and "AssertionError" in child.stderr, "basic mutant must fail an assertion"
    mutations = [basic_mutant]
    for name in MUTANTS:
        mutation, child = run_mutant(name)
        counts = xml_counts(ROOT / mutation["directory"] / "result.xml")
        assert child.returncode == 1, f"mutant {name} must have a real test failure, not collection/environment failure"
        assert counts == {"tests": 1, "failures": 1, "errors": 0, "skipped": 0}, counts
        mutation.update(counts)
        mutations.append(mutation)
    residue_dir = ROOT / "runtime/residue"
    residue_dir.mkdir(parents=True, exist_ok=True)
    failed_test = residue_dir / "test_expected_failure.py"
    failed_test.write_text('def test_leaves_partial(tmp_path):\n    (tmp_path / "report.json").write_text("partial")\n    assert False, "intentional teaching failure"\n', encoding="utf-8")
    failure_xml = EVIDENCE / "residue-red.xml"
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", str(failed_test), f"--junitxml={failure_xml}"],
                            cwd=ROOT, capture_output=True, text=True, timeout=20,
                            env=dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"))
    (EVIDENCE / "residue-red.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 1
    assert xml_counts(failure_xml) == {"tests": 1, "failures": 1, "errors": 0, "skipped": 0}
    green_test = residue_dir / "test_fresh_after_failure.py"
    green_test.write_text('def test_fresh(tmp_path):\n    assert not (tmp_path / "report.json").exists()\n', encoding="utf-8")
    record, _ = run("residue-green", ["-m", "pytest", "-q", str(green_test.relative_to(ROOT)), "--junitxml=artifacts/evidence/residue-green.xml"], 1)
    records.append(record)
    record, _ = run("repository-boundary", ["tools/repository_exercise.py"])
    records.append(record)
    final = {"schema_version": 1, "status": "passed", "scope": "provider implementation verification; not learner completion",
        "python": sys.version.split()[0], "pytest": __import__("pytest").__version__, "platform": sys.platform,
        "collected": len(nodes), "full_and_reverse": True, "single_runs": singles, "runs": records,
        "mutants": mutations, "failure_residue_exit": 1, "remote_ci_executed": False,
        "independent_change_implemented": False}
    target = ROOT / "artifacts/verification"
    target.mkdir(parents=True, exist_ok=True)
    (target / "latest.json").write_text(json.dumps(final, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>Shift quality verification</title><h1>Provider verification</h1><p>Actual subprocess evidence; this is not learner completion.</p><pre>' + html.escape(json.dumps(final, ensure_ascii=False, indent=2)) + '</pre>', encoding="utf-8")
    print(f"VERIFIED: {len(nodes)} full + {len(nodes)} reversed + {len(nodes)} individually; 4 pytest mutants + 1 basic mutant rejected; real residue failure + recovery; local Git 1/1/0")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        target = ROOT / "artifacts/verification"
        target.mkdir(parents=True, exist_ok=True)
        (target / "latest.json").write_text(json.dumps({"status": "failed", "error_type": type(error).__name__, "learner_completion": False}) + "\n", encoding="utf-8")
        (target / "index.html").write_text("<!doctype html><meta charset=utf-8><title>Verification failed</title><p>Verification failed; inspect local evidence logs.</p>", encoding="utf-8")
        raise
