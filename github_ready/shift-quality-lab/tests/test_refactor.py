import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
from shift_quality.parser import read_csv
from shift_quality.report import build_report

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("before_refactor", ROOT / "legacy/report_v0.py")
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)


def canonical(value):
    return {**value, "rejected": sorted(value["rejected"], key=lambda item: json.dumps(item, sort_keys=True))}


def test_legacy_and_refactor_match_independent_golden():
    source = ROOT / "fixtures/shifts.csv"
    # Frozen literal fixture is authored from the hand-calculation table, not generated here.
    golden = json.loads((ROOT / "fixtures/expected_report.json").read_text(encoding="utf-8"))
    assert canonical(legacy.legacy_report(source)) == canonical(golden)
    assert canonical(build_report(read_csv(source))) == canonical(golden)


@pytest.mark.parametrize("content,code", [("", "EMPTY_FILE"), ("shift_id\n", "MISSING_COLUMNS")])
def test_failure_semantics_before_and_after(tmp_path, content, code):
    source = tmp_path / "bad.csv"
    source.write_text(content, encoding="utf-8")
    statuses = []
    for name, entry in [("before", [str(ROOT / "legacy/report_v0.py")]), ("after", ["-m", "shift_quality"])]:
        result = subprocess.run([sys.executable, *entry, "--input", str(source), "--output", str(tmp_path / (name + ".json"))],
                                cwd=ROOT, capture_output=True, text=True, timeout=15)
        statuses.append(result.returncode)
        assert result.stdout == ""
        assert code in result.stderr
        assert not (tmp_path / (name + ".json")).exists()
    assert statuses == [2, 2]


def test_success_cli_contract_before_and_after(tmp_path):
    source = ROOT / "fixtures/shifts.csv"
    golden = json.loads((ROOT / "fixtures/expected_report.json").read_text(encoding="utf-8"))
    for name, entry in [("before", [str(ROOT / "legacy/report_v0.py")]), ("after", ["-m", "shift_quality"])]:
        result = subprocess.run([sys.executable, *entry, "--input", str(source), "--output", str(tmp_path / (name + ".json"))],
                                cwd=ROOT, capture_output=True, text=True, timeout=15)
        assert result.returncode == 0
        assert canonical(json.loads(result.stdout)) == canonical(golden)
        assert result.stderr.strip() == "accepted=5 rejected=4"
