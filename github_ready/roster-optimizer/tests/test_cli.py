import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from roster_optimizer.report import output_path
from roster_optimizer.contract import ContractError


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "roster_optimizer", *args], text=True, capture_output=True, timeout=30)

    def test_solve_verify_roundtrip(self):
        result = self.run_cli("solve", "--input", "data/tiny.json", "--method", "cp-sat", "--output", "artifacts/tests/tiny.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        checked = self.run_cli("verify", "--input", "data/tiny.json", "--solution", "artifacts/tests/tiny.json", "--output", "artifacts/tests/check.json")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertTrue(json.loads(Path("artifacts/tests/check.json").read_text())["valid"])

    def test_invalid_solution_returns_one(self):
        path = Path("artifacts/tests/forged.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"status": "optimal", "assignments": [], "cost": 0}))
        result = self.run_cli("verify", "--input", "data/tiny.json", "--solution", str(path), "--output", "artifacts/tests/forged-check.json")
        self.assertEqual(result.returncode, 1, result.stderr)

    def test_missing_input_returns_two(self):
        result = self.run_cli("solve", "--input", "data/no-such-file.json", "--output", "artifacts/tests/missing.json")
        self.assertEqual(result.returncode, 2)

    def test_invalid_type_returns_contract_error_without_traceback(self):
        malformed = json.loads(Path("data/tiny.json").read_text())
        malformed["slots"][0]["type"] = []
        path = Path("artifacts/tests/malformed.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(malformed))
        result = self.run_cli("solve", "--input", str(path), "--output", "artifacts/tests/malformed-output.json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_output_cannot_overwrite_input(self):
        before = Path("data/tiny.json").read_bytes()
        result = self.run_cli("solve", "--input", "data/tiny.json", "--output", "data/tiny.json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(before, Path("data/tiny.json").read_bytes())

    def test_output_traversal_rejected(self):
        with self.assertRaises(ContractError):
            output_path("artifacts/../../unsafe.json")

    def test_solve_refuses_input_overwrite_inside_artifacts(self):
        path = Path("artifacts/tests/input.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        original = Path("data/tiny.json").read_bytes()
        path.write_bytes(original)
        result = self.run_cli("solve", "--input", str(path), "--output", str(path))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_verify_refuses_solution_overwrite(self):
        path = Path("artifacts/tests/solution.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        original = json.dumps({"assignments": [], "cost": 0}).encode()
        path.write_bytes(original)
        result = self.run_cli("verify", "--input", "data/empty.json", "--solution", str(path), "--output", str(path))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_solve_refuses_hardlink_alias_of_input(self):
        source, alias = Path("artifacts/tests/hard-source.json"), Path("artifacts/tests/hard-alias.json")
        source.parent.mkdir(parents=True, exist_ok=True)
        original = Path("data/tiny.json").read_bytes()
        source.write_bytes(original)
        alias.unlink(missing_ok=True)
        try:
            os.link(source, alias)
        except OSError as exc:
            self.skipTest(f"hard links not available on this filesystem: {exc}")
        result = self.run_cli("solve", "--input", str(source), "--output", str(alias))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(alias.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
