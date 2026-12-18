"""Real local Git red/green exercise in a private temporary repository; no remote writes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from check_repository import scan_repository

ROOT = Path(__file__).resolve().parents[1]


def main():
    evidence = ROOT / "artifacts/evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="repository-exercise-") as directory:
        root = Path(directory)
        def git(*args):
            subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, timeout=10)
        git("init", "--quiet")
        config = root / "local.env"
        config.write_text("FAKE_" + "SECRET_FOR_TRAINING=INVALID_EXERCISE_ONLY\n", encoding="utf-8")
        git("add", "local.env")
        (root / ".gitignore").write_text("local.env\n", encoding="utf-8")
        git("add", ".gitignore")
        scanner = ROOT / "tools/check_repository.py"
        def check(label):
            result = subprocess.run([sys.executable, str(scanner), "--repo", str(root)], capture_output=True, text=True, timeout=15)
            (evidence / (label + ".log")).write_text(result.stdout + result.stderr, encoding="utf-8")
            return {"label": label, "returncode": result.returncode, "result": json.loads(result.stdout)}
        red = check("repository-tracked-ignored-red")
        config.write_text("DATABASE_URL=INVALID_PLACEHOLDER\n", encoding="utf-8")
        staged = check("repository-staged-still-red")
        git("add", "local.env")
        green = check("repository-green")
    assert red["returncode"] == 1 and staged["returncode"] == 1 and green["returncode"] == 0
    assert {item["origin"] for item in red["result"]["findings"]} == {"working-tree", "index"}
    assert [item["origin"] for item in staged["result"]["findings"]] == ["index"]
    result = {"runs": [red, staged, green], "remote_performed": False, "scope": "temporary local repository"}
    (evidence / "repository-boundary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Real scanner exit codes: 1, 1, 0; tracked ignored/staged content exercised")


if __name__ == "__main__":
    main()
