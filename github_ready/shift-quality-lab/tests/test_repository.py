import importlib.util
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("scanner", ROOT / "tools/check_repository.py")
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_tracked_ignored_file_and_staged_content(tmp_path):
    git(tmp_path, "init", "--quiet")
    local = tmp_path / "local.env"
    local.write_text("FAKE_" + "SECRET_FOR_TRAINING=INVALID_EXERCISE_ONLY\n", encoding="utf-8")
    git(tmp_path, "add", "local.env")
    (tmp_path / ".gitignore").write_text("local.env\n", encoding="utf-8")
    git(tmp_path, "add", ".gitignore")
    result = scanner.scan_repository(tmp_path)
    assert {item["origin"] for item in result["findings"]} == {"working-tree", "index"}
    assert {item["file"] for item in result["findings"]} == {"local.env"}
    # Cleaning a working file does not clean already-staged bytes.
    local.write_text("DATABASE_URL=INVALID_PLACEHOLDER\n", encoding="utf-8")
    assert [item["origin"] for item in scanner.scan_repository(tmp_path)["findings"]] == ["index"]
    git(tmp_path, "add", "local.env")
    assert scanner.scan_repository(tmp_path)["findings"] == []


def test_pattern_reports_codes_not_secret_values(tmp_path):
    git(tmp_path, "init", "--quiet")
    (tmp_path / "config.txt").write_text("cache=" + "/" + "Users/" + "synthetic-person/private\n", encoding="utf-8")
    git(tmp_path, "add", "config.txt")
    findings = scanner.scan_repository(tmp_path)["findings"]
    assert len(findings) == 2
    assert all(item["code"] == "PERSONAL_ABSOLUTE_PATH" for item in findings)
    assert all("synthetic-person" not in str(item) for item in findings)
