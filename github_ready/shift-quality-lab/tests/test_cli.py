import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
from shift_quality.report import atomic_write_json

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, cwd=None):
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    return subprocess.run([sys.executable, "-m", "shift_quality", *map(str, args)], cwd=cwd or ROOT,
                          env=env, capture_output=True, text=True, timeout=15)


def test_cli_json_streams_and_rerun_elsewhere(tmp_path):
    source = ROOT / "fixtures/shifts.csv"
    before = source.read_bytes()
    out = tmp_path / "report.json"
    result = cli("--input", source, "--output", out, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["summary"]["worked_minutes"] == 135
    assert json.loads(result.stdout) == json.loads(out.read_text(encoding="utf-8"))
    assert result.stderr.strip() == "accepted=5 rejected=4"
    assert source.read_bytes() == before


def test_existing_output_unchanged_and_explicit_overwrite(tmp_path):
    out = tmp_path / "report.json"
    out.write_bytes(b"old report bytes")
    args = ["--input", ROOT / "fixtures/shifts.csv", "--output", out]
    result = cli(*args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "ERROR:" in result.stderr
    assert out.read_bytes() == b"old report bytes"
    assert list(tmp_path.glob(".report-*.tmp")) == []
    replaced = cli(*args, "--overwrite")
    assert replaced.returncode == 0
    assert json.loads(out.read_text(encoding="utf-8"))["summary"]["accepted_count"] == 5


def test_file_failure_has_no_report(tmp_path):
    out = tmp_path / "report.json"
    result = cli("--input", tmp_path / "absent.csv", "--output", out)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "READ_ERROR" in result.stderr
    assert not out.exists()


def test_never_overwrite_input_even_explicit(tmp_path):
    source = tmp_path / "source.csv"
    source.write_bytes((ROOT / "fixtures/shifts.csv").read_bytes())
    before = source.read_bytes()
    result = cli("--input", source, "--output", source, "--overwrite")
    assert result.returncode == 2 and "INPUT_OUTPUT_CONFLICT" in result.stderr
    assert source.read_bytes() == before


def test_atomic_write_failure_preserves_previous(tmp_path, monkeypatch):
    out = tmp_path / "report.json"
    out.write_bytes(b"previous")
    def denied(*args):
        raise PermissionError("simulated before publication")
    monkeypatch.setattr(os, "replace", denied)
    with pytest.raises(PermissionError):
        atomic_write_json(out, {"value": 1}, overwrite=True)
    assert out.read_bytes() == b"previous"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["report.json"]


def test_atomic_no_clobber_race(tmp_path, monkeypatch):
    out = tmp_path / "report.json"
    real_link = os.link
    def racing_writer(source, destination):
        out.write_text("another complete writer", encoding="utf-8")
        real_link(source, destination)
    monkeypatch.setattr(os, "link", racing_writer)
    with pytest.raises(FileExistsError):
        atomic_write_json(out, {"value": 1})
    assert out.read_text(encoding="utf-8") == "another complete writer"
    assert list(tmp_path.glob(".report-*.tmp")) == []


def test_help_has_explicit_paths():
    result = cli("--help")
    assert result.returncode == 0
    assert "--input" in result.stdout and "--output" in result.stdout and "--overwrite" in result.stdout
