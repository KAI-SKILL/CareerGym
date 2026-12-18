"""Optional real PowerShell/HTTP component checks; these do not run Docker.

Set CAREERGYM_PWSH to a PowerShell executable, or install pwsh/Windows
PowerShell on PATH. A skip means this component was not executed.
"""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

PWSH = os.environ.get('CAREERGYM_PWSH') or shutil.which('pwsh') or shutil.which('powershell')
HELPER = Path(__file__).resolve().parents[1] / 'docker_lab' / 'tools' / 'LabTools.ps1'


class PollHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests += 1
        mode = self.server.mode
        if mode == 'slow_body':
            self.send_response(200)
            self.send_header('Content-Length', '1000')
            self.end_headers()
            try:
                for _ in range(20):
                    self.wfile.write(b'a'); self.wfile.flush(); time.sleep(0.2)
            except OSError:
                pass
            return
        status = 503 if mode == 'unavailable' else 200
        payload = json.dumps({'status': 'ready' if status == 200 else 'not_ready',
                              'detail': self.server.secret}).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        try:
            self.wfile.write(payload)
        except OSError:
            pass


@unittest.skipUnless(PWSH, 'PowerShell executable unavailable; no helper runtime claim')
class PowerShellHelperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='cg PowerShell 中文 ')
        self.root = Path(self.tmp.name)
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), PollHandler)
        self.http.daemon_threads = True
        self.http.mode = 'ready'; self.http.requests = 0
        self.http.secret = 'private-synthetic-password-9217'
        self.port = self.http.server_port
        (self.root / 'compose.yaml').write_text('services: {}\n', encoding='utf-8')
        (self.root / '.env').write_text(
            f'COMPOSE_PROJECT_NAME=cg-d01-1234abcd\nAPP_PORT={self.port}\nLAB_DB_PASSWORD={self.http.secret}\n', encoding='utf-8')
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.http.shutdown(); self.http.server_close(); self.thread.join(2)
        self.tmp.cleanup()

    def ps(self, script, timeout=12):
        env = dict(os.environ, CG_TEST_HELPER=str(HELPER), CG_TEST_ROOT=str(self.root))
        prelude = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding; . $env:CG_TEST_HELPER; Set-Location -LiteralPath $env:CG_TEST_ROOT; "
        result = subprocess.run([PWSH, '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', prelude + script],
                                capture_output=True, text=True, encoding='utf-8', env=env, timeout=timeout)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip())

    def test_context_reads_actual_port_without_exposing_password(self):
        context = self.ps('Get-LabContext | ConvertTo-Json -Compress')
        self.assertEqual(context['BaseUri'], f'http://127.0.0.1:{self.port}')
        self.assertEqual(context['Root'], str(self.root))
        self.assertNotIn(self.http.secret, json.dumps(context))

    def test_attempt_survives_reopen_and_requires_explicit_new_round(self):
        first = self.ps('New-LabAttempt | ConvertTo-Json -Compress')
        reopened = self.ps('Get-LabAttempt -Required | ConvertTo-Json -Compress')
        self.assertEqual(first, reopened)
        denied = self.ps("$blocked=$false; try { New-LabAttempt | Out-Null } catch { $blocked=$true }; @{blocked=$blocked} | ConvertTo-Json -Compress")
        self.assertTrue(denied['blocked'])
        second = self.ps('New-LabAttempt -NewRound | ConvertTo-Json -Compress')
        self.assertNotEqual(first['NoteId'], second['NoteId'])
        self.assertTrue((self.root / '.lab' / 'attempts' / (first['AttemptId'] + '.json')).is_file())

    def test_missing_or_invalid_attempt_is_not_silently_regenerated(self):
        absent = self.ps("$x=Get-LabAttempt; @{absent=($null -eq $x)} | ConvertTo-Json -Compress")
        self.assertTrue(absent['absent'])
        work = self.root / '.lab'; work.mkdir(exist_ok=True)
        (work / 'attempt.json').write_text('{bad json', encoding='utf-8')
        denied = self.ps("$blocked=$false; try { Get-LabAttempt -Required | Out-Null } catch { $blocked=$true }; @{blocked=$blocked} | ConvertTo-Json -Compress")
        self.assertTrue(denied['blocked'])
        self.assertEqual((work / 'attempt.json').read_text(), '{bad json')

    def test_success_requires_real_expected_response_and_redacts_evidence(self):
        result = self.ps('$lab=Get-LabContext; Wait-LabHttp -Uri ($lab.BaseUri+"/health/ready") -ExpectedStatus 200 -TimeoutSeconds 2 -MaxAttempts 2 | ConvertTo-Json -Compress')
        self.assertEqual(result['Status'], 200)
        evidence = Path(result['EvidencePath']).read_text(encoding='utf-8')
        self.assertNotIn(self.http.secret, evidence)
        self.assertTrue(json.loads(evidence)['Matched'])
        self.assertGreater(self.http.requests, 0)

    def test_wrong_status_stops_and_records_failure(self):
        self.http.mode = 'unavailable'
        result = self.ps('$lab=Get-LabContext; $blocked=$false; try { Wait-LabHttp -Uri ($lab.BaseUri+"/health/ready") -ExpectedStatus 200 -TimeoutSeconds 2 -MaxAttempts 2 | Out-Null } catch { $blocked=$true }; @{blocked=$blocked} | ConvertTo-Json -Compress')
        self.assertTrue(result['blocked'])
        record = json.loads(next((self.root / 'evidence').glob('*.json')).read_text())
        self.assertFalse(record['Matched']); self.assertEqual(record['LastStatus'], 503)
        self.assertEqual(record['Attempts'], 2)

    def test_slow_body_is_not_success_from_headers_and_deadline_is_bounded(self):
        self.http.mode = 'slow_body'
        result = self.ps('$lab=Get-LabContext; $watch=[Diagnostics.Stopwatch]::StartNew(); $blocked=$false; try { Wait-LabHttp -Uri ($lab.BaseUri+"/health/ready") -ExpectedStatus 200 -TimeoutSeconds 1 -MaxAttempts 1 | Out-Null } catch { $blocked=$true }; @{blocked=$blocked;seconds=$watch.Elapsed.TotalSeconds} | ConvertTo-Json -Compress')
        self.assertTrue(result['blocked'])
        self.assertLess(result['seconds'], 3.0)
        record = json.loads(next((self.root / 'evidence').glob('*.json')).read_text())
        self.assertFalse(record['Matched']); self.assertIsNotNone(record['LastError'])


if __name__ == '__main__':
    unittest.main()
