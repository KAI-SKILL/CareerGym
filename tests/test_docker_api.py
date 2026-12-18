"""API component checks. These are not Docker lifecycle/volume evidence.

HTTP tests start the real stdlib server. Worker timeout tests inject a temporary
slow worker to check the hard deadline. PostgreSQL transaction semantics are
verified separately by a real service when available, never by these tests.
"""
from contextlib import redirect_stdout
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'docker_lab'


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'api' / filename)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


app = module('cg_lab_api', 'app.py')
worker = module('cg_lab_worker', 'db_worker.py')


class LabApiComponentTests(unittest.TestCase):
    def setUp(self):
        self.server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02})
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, path, body=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=7)
        connection.request('GET' if body is None else 'POST', path,
                           None if body is None else json.dumps(body),
                           {'Content-Type': 'application/json'})
        result = connection.getresponse()
        value = json.loads(result.read())
        status = result.status
        connection.close()
        return status, value

    def test_live_never_invokes_database(self):
        with mock.patch.object(app, 'database_request', side_effect=AssertionError('live called DB')):
            status, body = self.request('/health/live')
        self.assertEqual(status, 200)
        self.assertEqual(body['status'], 'live')
        self.assertEqual(body['instance_id'], app.INSTANCE_ID)

    def test_real_worker_connection_failure_is_bounded_and_redacted(self):
        # A reserved, currently closed local TCP port avoids depending on DNS.
        import socket
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); unused_port = sock.getsockname()[1]
        with mock.patch.dict(os.environ, {'DB_HOST': '127.0.0.1', 'DB_PORT': str(unused_port), 'DB_PASSWORD': 'do-not-leak-test-secret'}):
            output = io.StringIO()
            started = time.monotonic()
            with redirect_stdout(output):
                status, body = self.request('/health/ready')
            elapsed = time.monotonic() - started
        self.assertEqual(status, 503)
        self.assertIn(body['error']['category'], {'connection_refused', 'database_unavailable', 'dependency_missing'})
        self.assertLess(elapsed, 5.0)
        self.assertNotIn('do-not-leak-test-secret', json.dumps(body) + output.getvalue())
        self.assertEqual(self.request('/health/live')[0], 200)

    def test_invalid_note_requests_do_not_access_database(self):
        with mock.patch.object(app, 'database_request', side_effect=AssertionError('invalid input reached DB')):
            for value in ({'id': "x'; DROP TABLE notes;--", 'text': 'x'}, {'id': 'okay-id', 'text': ''}, {'id': 'okay-id', 'text': 'x\x00'}, {'id': 'okay-id', 'text': 'x', 'extra': 1}):
                self.assertEqual(self.request('/api/notes', value)[0], 400)
            self.assertEqual(self.request('/api/notes/%27')[0], 400)

    def test_utf8_note_and_contract_status_passthrough(self):
        note = {'id': 'note-12345678', 'text': '恢复后仍在的记录'}
        for status, payload in [(201, {**note, 'created': True}), (200, {**note, 'created': False}), (409, {'error': {'category': 'note_conflict'}})]:
            with mock.patch.object(app, 'database_request', return_value=(status, payload)) as call:
                actual_status, actual_payload = self.request('/api/notes', note)
            self.assertEqual((actual_status, actual_payload), (status, payload))
            call.assert_called_once_with('create', **note)

    def test_worker_whole_operation_deadline(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / 'slow_worker.py'
            script.write_text('import time; time.sleep(30)', encoding='utf-8')
            started = time.monotonic()
            with mock.patch.object(app, 'WORKER', script), redirect_stdout(io.StringIO()):
                status, body = self.request('/api/notes', {'id': 'note-deadline', 'text': 'same payload on retry'})
            elapsed = time.monotonic() - started
        self.assertEqual(status, 503)
        self.assertEqual(body['error']['category'], 'connection_timeout')
        self.assertEqual(body['write_outcome'], 'unknown_retry_same_id_and_text')
        self.assertLess(elapsed, 5.0)

    def test_error_classifier_never_returns_driver_text(self):
        for detail, expected in [('could not translate host name with secret', 'dns_error'), ('connection refused password=secret', 'connection_refused'), ('connection timeout password=secret', 'connection_timeout'), ('password authentication failed for user secret', 'authentication_failed'), ('arbitrary password=secret', 'database_unavailable')]:
            self.assertEqual(worker.classify(RuntimeError(detail)), expected)


if __name__ == '__main__':
    unittest.main()
