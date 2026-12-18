"""An explicitly selected virtual environment must actually supply dependencies."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import portfolio_core as portfolio


class ExplicitInterpreterAcceptance(unittest.TestCase):
    def test_explicit_venv_loads_module_absent_from_base_python(self):
        with tempfile.TemporaryDirectory(prefix='CareerGym interpreter ') as tmp:
            project = Path(tmp) / 'project'
            portfolio.create('ops-data-pipeline', project)
            guide = portfolio.load_guide('ops-data-pipeline')
            for phase in guide['phases']:
                portfolio.apply(project, phase['id'], True)
            venv = project / '.venv'
            subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], check=True,
                           capture_output=True, timeout=45)
            python = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
            package_dir = subprocess.run([str(python), '-c',
                'import sysconfig; print(sysconfig.get_path("purelib"))'],
                check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            module = 'careergym_private_venv_probe'
            Path(package_dir, module + '.py').write_text(
                'import json,sys\nfrom pathlib import Path\n'
                'assert sys.prefix != sys.base_prefix\n'
                'Path("artifacts").mkdir(exist_ok=True)\n'
                'Path("artifacts/venv-proof.json").write_text(json.dumps({"isolated":True}))\n',
                encoding='utf-8')
            baseline = subprocess.run([sys.base_prefix + ('/python.exe' if os.name == 'nt' else '/bin/python'),
                '-c', 'import importlib.util; print(importlib.util.find_spec("'+module+'") is None)'],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(baseline.returncode, 0, baseline.stderr)
            self.assertEqual(baseline.stdout.strip(), 'True')
            isolated_guide = copy.deepcopy(guide)
            isolated_guide['verification'] = {'commands': [['-m', module]],
                'expected_artifacts': ['artifacts/venv-proof.json']}
            # Only the test's command registration is replaced. The actual
            # interpreter selection, subprocess, digest and evidence are real.
            with patch.object(portfolio, 'load_guide', return_value=isolated_guide):
                result = portfolio.verify(project, str(python))
            self.assertTrue(result['ok'], result)
            self.assertEqual(json.loads((project/'artifacts/venv-proof.json').read_text()), {'isolated':True})
            self.assertEqual(result['report']['commands'][0]['returncode'], 0)


if __name__ == '__main__':
    unittest.main()
