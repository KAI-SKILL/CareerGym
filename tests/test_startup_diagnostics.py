"""Version-gate and direct-invocation regressions; not Windows CMD execution."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('careergym_startup_test', ROOT / 'run.py')
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class StartupDiagnostics(unittest.TestCase):
    def test_old_interpreter_shows_actual_runtime_and_existing_python_remedy(self):
        output = io.StringIO()
        with patch.object(sys, 'version_info', (3, 10, 9)), \
             patch.object(sys, 'version', '3.10.9 test'), \
             patch.object(sys, 'executable', 'C:/old Python/python.exe'), \
             contextlib.redirect_stdout(output):
            result = launcher.main()
        self.assertEqual(result, 1)
        self.assertIn('Python: 3.10.9', output.getvalue())
        self.assertIn('C:/old Python/python.exe', output.getvalue())
        self.assertIn('python run.py', output.getvalue())
        self.assertNotIn('Install Python, then retry', output.getvalue())

    def test_31111_version_gate_accepts_help_without_creating_workspace(self):
        # Tests the guard only, using the actual test host's Python runtime.
        output = io.StringIO()
        with patch.object(sys, 'version_info', (3, 11, 11)), \
             patch.object(sys, 'argv', ['run.py', '--help']), \
             contextlib.redirect_stdout(output), \
             self.assertRaises(SystemExit) as stopped:
            launcher.main()
        self.assertEqual(stopped.exception.code, 0)
        self.assertIn('--no-browser', output.getvalue())
        self.assertNotIn('too old', output.getvalue())

    def test_invalid_argument_keeps_argument_error_instead_of_install_message(self):
        output, error = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['run.py', '--port', 'not-a-port']), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(error), \
             self.assertRaises(SystemExit) as stopped:
            launcher.main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn('invalid int value', error.getvalue())
        self.assertNotIn('too old', output.getvalue())


if __name__ == '__main__':
    unittest.main()
