"""Actual HTTP persistence and evidence checks, against a temporary workspace."""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import create_server
from lesson import ANSWERS


class HttpIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp.name)
        self.start_server()
        status, self.boot = self.request('GET', '/api/bootstrap')
        self.assertEqual(status, 200)
        self.token = self.boot['token']

    def start_server(self):
        self.server = create_server(self.data_dir, host='127.0.0.1', port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def tearDown(self):
        self.stop_server()
        self.temp.cleanup()

    def request(self, method, path, payload=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=40)
        hdr = {'Content-Type': 'application/json'}
        if hasattr(self, 'token'):
            hdr['X-CareerGym-Token'] = self.token
        hdr.update(headers or {})
        conn.request(method, path, None if payload is None else json.dumps(payload), hdr)
        response = conn.getresponse()
        body = response.read()
        kind = response.getheader('Content-Type', '')
        conn.close()
        if 'application/json' in kind:
            body = json.loads(body)
        return response.status, body

    def save_code(self, code, state=None, task_id='practice'):
        state = state or self.request('GET','/api/bootstrap')[1]['state']
        status, body = self.request('POST','/api/save', {
            'expected_revision': state['revision'], 'task': {'id':task_id, 'code':code}})
        self.assertEqual(status, 200, body)
        return body['state']

    def test_real_file_run_submit_stale_and_reopen(self):
        state = self.save_code(ANSWERS['practice'])
        task = state['tasks']['practice']
        path = Path(task['paths'][task['selected_file']])
        self.assertTrue(path.is_file())
        self.assertIn('A01', path.read_text(encoding='utf-8'))
        status, run = self.request('POST','/api/run',{'task_id':'practice','mode':'run'})
        self.assertEqual(status,200,run)
        self.assertEqual(run['attempt']['actual'], {'order_count':3,'unit_count':10})
        self.assertNotEqual(run['state']['tasks']['practice']['status'], 'passed')
        status, submitted = self.request('POST','/api/run',{'task_id':'practice','mode':'submit'})
        self.assertEqual(status,200,submitted)
        self.assertEqual(submitted['attempt']['status'],'passed')
        original_attempt_id = submitted['attempt']['id']
        state = self.save_code(ANSWERS['practice']+'\n# a learner edit\n', submitted['state'])
        self.assertEqual(state['tasks']['practice']['status'],'needs_recheck')
        saved_code = state['tasks']['practice']['code']
        self.stop_server()
        self.start_server()
        status, reboot = self.request('GET','/api/bootstrap')
        self.token = reboot['token']
        self.assertEqual(reboot['state']['tasks']['practice']['code'],saved_code)
        self.assertEqual(reboot['state']['tasks']['practice']['status'],'needs_recheck')
        status, attempt = self.request('GET','/api/attempt?id='+original_attempt_id)
        self.assertEqual(status,200,attempt)
        self.assertEqual(attempt['attempt']['status'],'passed')
        self.assertEqual(attempt['attempt']['snapshot']['code'],ANSWERS['practice'])

    def test_help_is_monotonic_and_new_instance_is_separate(self):
        status, helped = self.request('POST','/api/help',{'task_id':'practice','level':'answer'})
        self.assertEqual(status,200,helped)
        self.assertTrue(helped['state']['tasks']['practice']['answer_viewed'])
        state = helped['state']
        status, saved = self.request('POST','/api/save',{'expected_revision':state['revision'], 'task':{'id':'practice','answer_viewed':False,'help_level':0}})
        if status == 200:
            self.assertTrue(saved['state']['tasks']['practice']['answer_viewed'])
        else:
            self.assertIn(status,(400,422))
        status, fresh = self.request('POST','/api/new-task',{})
        self.assertEqual(status,200,fresh)
        self.assertFalse(fresh['state']['tasks'][fresh['task_id']]['answer_viewed'])
        self.assertTrue(fresh['state']['tasks']['practice']['answer_viewed'])

    def test_conflict_preserves_first_save(self):
        old = self.boot['state']
        first = self.save_code('# first change',old)
        status, body = self.request('POST','/api/save',{'expected_revision':old['revision'],'task':{'id':'practice','code':'# stale tab'}})
        self.assertEqual(status,409,body)
        self.assertEqual(body['error']['details']['state']['tasks']['practice']['code'],'# first change')

    def test_request_origin_and_token(self):
        status,_ = self.request('POST','/api/new-task',{}, {'X-CareerGym-Token':''})
        self.assertEqual(status,403)
        status,_ = self.request('POST','/api/new-task',{}, {'Origin':'https://unrelated.example'})
        self.assertEqual(status,403)
        status,_ = self.request('GET','/api/bootstrap',headers={'Host':'unrelated.example'})
        self.assertEqual(status,403)

    def test_download_and_bad_path(self):
        task=self.boot['state']['tasks']['practice']
        status,data=self.request('GET','/api/download?task_id=practice&file='+task['selected_file'])
        self.assertEqual(status,200)
        self.assertEqual(data.decode('utf-8'),task['files'][task['selected_file']])
        status,_=self.request('GET','/api/download?task_id=practice&file=../../server.py')
        self.assertIn(status,(400,403,404))


if __name__ == '__main__':
    unittest.main()
