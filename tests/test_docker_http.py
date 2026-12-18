"""Real local HTTP integration; unavailable Docker must remain unverified.

An intentionally missing executable isolates these tests from any user's
Docker projects. These are application tests, not container lifecycle tests.
"""
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from server import create_server


class DockerHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='cg-http-docker-')
        self.root = Path(self.tmp.name)
        self.env_patch = patch.dict(os.environ, {'CAREERGYM_DOCKER': str(self.root / 'missing-docker')})
        self.env_patch.start()
        self.start()

    def start(self):
        self.server = create_server(self.root / 'state', port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start(); self.port = self.server.server_port
        code, self.boot = self.request('GET', '/api/docker/bootstrap')
        self.assertEqual(code, 200, self.boot)
        self.token = self.boot['token']

    def stop(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(5)

    def tearDown(self):
        self.stop(); self.env_patch.stop(); self.tmp.cleanup()

    def request(self, method, path, payload=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        request_headers = {'Content-Type': 'application/json'}
        if hasattr(self, 'token'): request_headers['X-CareerGym-Token'] = self.token
        request_headers.update(headers or {})
        conn.request(method, path, None if payload is None else json.dumps(payload), request_headers)
        response = conn.getresponse(); raw = response.read()
        ctype = response.getheader('Content-Type', ''); code = response.status; conn.close()
        return code, json.loads(raw) if 'application/json' in ctype else raw

    def state(self):
        return self.request('GET', '/api/docker/bootstrap')[1]['state']

    def prepare(self):
        code, out = self.request('POST', '/api/docker/prepare', {'expected_revision': self.state()['revision']})
        self.assertEqual(code, 200, out)
        return out['project']

    def wait_job(self, job):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            code, out = self.request('GET', '/api/docker/job?id=' + job['id'])
            self.assertEqual(code, 200, out)
            if out['job']['status'] in ('completed', 'failed'): return out
            time.sleep(0.03)
        self.fail('Local unavailable-environment job did not finish')

    def test_all_three_courses_assets_and_separate_state(self):
        for path in ('/', '/sql', '/docker', '/docker/', '/docker.js', '/docker.css'):
            self.assertEqual(self.request('GET', path)[0], 200, path)
        self.assertEqual(self.boot['state']['projects'], {})
        self.assertIn('practice', self.request('GET', '/api/bootstrap')[1]['state']['tasks'])
        self.assertIn('report', self.request('GET', '/api/sql/bootstrap')[1]['state']['tasks'])
        self.assertEqual(self.boot['environment']['status'], 'blocked')

    def test_prepare_real_files_async_blocked_action_and_secret_free_export(self):
        project = self.prepare(); folder = Path(project['path'])
        self.assertTrue((folder / 'compose.yaml').is_file())
        self.assertTrue((folder / 'lab-manifest.json').is_file())
        password = dict(line.split('=', 1) for line in (folder / '.env').read_text().splitlines())['LAB_DB_PASSWORD']
        self.assertNotIn(password, json.dumps(project))
        code, out = self.request('POST', '/api/docker/action', {'project_id': project['id'], 'action': 'start', 'expected_revision': self.state()['revision']})
        self.assertEqual(code, 200, out)
        finished = self.wait_job(out['job'])
        self.assertEqual(finished['job']['status'], 'completed')
        self.assertEqual(finished['attempt']['status'], 'incomplete')
        self.assertNotEqual(finished['state']['projects'][project['id']]['validation']['status'], 'passed')
        code, exported = self.request('GET', '/api/docker/export')
        self.assertEqual(code, 200)
        self.assertNotIn(password, json.dumps(exported))

    def test_save_conflict_help_new_project_and_server_restart(self):
        project = self.prepare(); revision = self.state()['revision']
        edit = {'expected_revision': revision, 'project': {'id': project['id'], 'prediction': '请求由API容器发出。', 'explanation': '先收集两条实际记录。'}}
        self.assertEqual(self.request('POST', '/api/docker/save', edit)[0], 200)
        code, conflict = self.request('POST', '/api/docker/save', edit)
        self.assertEqual(code, 409)
        self.assertEqual(conflict['error']['details']['state']['projects'][project['id']]['prediction'], '请求由API容器发出。')
        code, helped = self.request('POST', '/api/docker/help', {'project_id': project['id'], 'level': 3})
        self.assertEqual(code, 200, helped)
        self.assertTrue(helped['state']['projects'][project['id']]['answer_viewed'])
        code, variant = self.request('POST', '/api/docker/new-task', {'expected_revision': self.state()['revision']})
        self.assertEqual(code, 200, variant)
        fresh = variant['project']
        self.assertEqual((fresh['service'], fresh['port']), ('store', 18081))
        self.assertNotEqual(fresh['project_name'], project['project_name'])
        self.assertEqual(fresh['prediction'], ''); self.assertFalse(fresh['answer_viewed'])
        self.stop(); self.start()
        current = self.state()
        self.assertEqual(current['projects'][project['id']]['prediction'], '请求由API容器发出。')
        self.assertTrue(current['projects'][project['id']]['answer_viewed'])
        self.assertEqual(current['projects'][fresh['id']]['environment']['status'], 'unknown')

    def test_nonempty_directory_is_not_overwritten(self):
        target = self.root / 'existing'; target.mkdir(); (target / 'keep.txt').write_text('keep')
        code, out = self.request('POST', '/api/docker/prepare', {'expected_revision': self.state()['revision'], 'path': str(target)})
        self.assertEqual(code, 400, out)
        self.assertEqual((target / 'keep.txt').read_text(), 'keep')
        self.assertFalse((target / 'compose.yaml').exists())

    def test_write_routes_require_same_origin_token_and_known_actions(self):
        for headers in ({'X-CareerGym-Token': 'wrong'}, {'Origin': 'https://unrelated.invalid'}):
            code, _ = self.request('POST', '/api/docker/prepare', {'expected_revision': 0}, headers)
            self.assertEqual(code, 403)
        project = self.prepare()
        code, out = self.request('POST', '/api/docker/action', {'expected_revision': self.state()['revision'], 'project_id': project['id'], 'action': 'system prune'})
        self.assertEqual(code, 400, out)
        self.assertEqual(self.request('GET', '/api/docker/attempt?id=../../state')[0], 404)


if __name__ == '__main__':
    unittest.main()
