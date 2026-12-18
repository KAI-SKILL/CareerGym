"""Independent B5 acceptance: actual loopback HTTP, never learner simulation.

Feedback is optional self-report, separate from each course's execution evidence.
These checks do not constitute a human trial or a Docker container acceptance.
"""
from __future__ import annotations

import copy
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import create_server
from workspace import APP_VERSION
from lesson import LESSON
from test_b4_acceptance import JS_PRELUDE
from sql_engine import SqlEngine
import sql_lesson

BOOTSTRAPS = {'python': '/api/bootstrap', 'sql': '/api/sql/bootstrap',
              'docker': '/api/docker/bootstrap'}


class B5FeedbackHttpAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / 'workspace'
        self.server = None
        self.start(self.root)

    def tearDown(self):
        self.stop()
        self.temp.cleanup()

    def start(self, root, port=0):
        self.server = create_server(root, port=port)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever,
            kwargs={'poll_interval': .01}, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(2)
            self.server = None

    def request(self, path, payload=None, boot=None):
        headers = {'Origin': f'http://127.0.0.1:{self.port}'}
        if boot:
            headers.update({'X-CareerGym-Token': boot['token'],
                            'X-CareerGym-Workspace': boot['workspace']['id']})
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers['Content-Type'] = 'application/json'
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            conn.request('GET' if payload is None else 'POST', path, body, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read().decode('utf-8'))
        finally:
            conn.close()

    def bootstrap(self, course='python'):
        status, data = self.request(BOOTSTRAPS[course])
        self.assertEqual(status, 200, data)
        return data

    def payload(self, course='python', reporter='learner'):
        return {'course': course, 'reported_by': reporter, 'category': 'instruction',
                'context': {'stage': 'welcome', 'revision': 0},
                'expected_action': '找到下一步并保留原稿',
                'observed': '停在入口，还没有执行课程任务',
                'question': '这里应该先看什么？',
                'client_event_id': str(uuid.uuid4())}

    def post(self, payload, boot=None, expected=200):
        status, data = self.request('/api/feedback', payload, boot or self.bootstrap())
        self.assertEqual(status, expected, data)
        return data

    def test_self_reports_preserve_all_three_course_states_and_distinct_sources(self):
        before = {course: self.bootstrap(course)['state'] for course in BOOTSTRAPS}
        for course in BOOTSTRAPS:
            for reporter in ('learner', 'developer'):
                entry = self.post(self.payload(course, reporter))['entry']
                self.assertEqual(entry['course'], course)
                self.assertEqual(entry['source'], 'self_report')
                self.assertEqual(entry['reported_by'], reporter)
                self.assertNotIn('mastery', entry)
                self.assertNotIn('verified', entry)
        for course in BOOTSTRAPS:
            self.assertEqual(self.bootstrap(course)['state'], before[course])
            status, data = self.request('/api/feedback/export?course=' + course)
            self.assertEqual(status, 200, data)
            self.assertEqual(len(data['entries']), 2)
            self.assertEqual({e['reported_by'] for e in data['entries']}, {'learner', 'developer'})
            self.assertTrue(all(e['course'] == course for e in data['entries']))

    def test_concurrent_duplicate_and_restart_retry_do_not_inflate_feedback(self):
        boot = self.bootstrap()
        payload = self.payload()
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(lambda _: self.request('/api/feedback', payload, boot), range(4)))
        self.assertTrue(all(status == 200 for status, _ in responses), responses)
        self.assertEqual(sum(not data['duplicate'] for _, data in responses), 1)
        ids = {data['entry']['id'] for _, data in responses}
        self.assertEqual(len(ids), 1)
        port = self.port
        self.stop()
        self.start(self.root, port)
        retry = self.post(payload)
        self.assertTrue(retry['duplicate'])
        self.assertEqual({retry['entry']['id']}, ids)
        status, listed = self.request('/api/feedback')
        self.assertEqual(status, 200)
        self.assertEqual(len(listed['entries']), 1)

    def test_reused_event_with_changed_content_conflicts_without_overwriting(self):
        payload = self.payload('sql')
        original = self.post(payload)['entry']
        changed = copy.deepcopy(payload)
        changed['observed'] = '后来修改的解释，不应覆盖初次观察'
        self.post(changed, expected=409)
        status, listed = self.request('/api/feedback?course=sql')
        self.assertEqual(status, 200)
        self.assertEqual(listed['entries'], [original])

    def test_invalid_or_forged_evidence_payloads_never_create_records(self):
        boot = self.bootstrap()
        before = boot['state']
        mutations = [
            {'course': 'unknown'}, {'reported_by': 'verified_observer'},
            {'source': 'human_trial'}, {'mastery': True},
            {'context': {'stage': '../../other', 'revision': 0}},
            {'context': {'stage': 'welcome', 'revision': True}},
            {'observed': 'x' * 4001},
            {'expected_action': '', 'observed': '', 'question': ''},
        ]
        for mutation in mutations:
            with self.subTest(mutation=list(mutation)):
                payload = self.payload()
                payload.update(mutation)
                self.post(payload, boot, expected=400)
        self.assertEqual(self.request('/api/feedback')[1]['entries'], [])
        self.assertEqual(self.bootstrap()['state'], before)

    def test_feedback_uses_server_version_and_redacts_recognizable_credentials(self):
        payload = self.payload('docker', 'developer')
        payload['app_version'] = 'forged-client-version'
        payload['observed'] = 'password=do-not-export-me Bearer secret-token-value'
        entry = self.post(payload)['entry']
        self.assertEqual(entry['app_version'], APP_VERSION)
        self.assertTrue(entry['redactions_applied'])
        status, exported = self.request('/api/feedback/export')
        self.assertEqual(status, 200)
        wire = json.dumps(exported)
        disk = ''.join(p.read_text() for p in (self.root/'feedback'/'entries').glob('*.json'))
        for secret in ('do-not-export-me', 'secret-token-value'):
            self.assertNotIn(secret, wire)
            self.assertNotIn(secret, disk)
        self.assertEqual(entry['source'], 'self_report')

    def test_same_port_different_root_cannot_read_or_write_using_old_workspace(self):
        old = self.bootstrap()
        self.post(self.payload(), old)
        port = self.port
        self.stop()
        self.start(self.base/'other', port)
        fresh = self.bootstrap()
        mixed = copy.deepcopy(fresh)
        mixed['workspace']['id'] = old['workspace']['id']
        for path, payload in [('/api/feedback', None), ('/api/feedback/export', None),
                              ('/api/feedback', self.payload())]:
            status, data = self.request(path, payload, mixed)
            self.assertEqual(status, 409, data)
        self.assertEqual(self.request('/api/feedback', boot=fresh)[1]['entries'], [])

    def test_unreadable_optional_feedback_preserves_original_and_course_access(self):
        self.post(self.payload())
        paths = list((self.root/'feedback'/'entries').glob('*.json'))
        self.assertEqual(len(paths), 1)
        broken = b'{incomplete saved feedback'
        paths[0].write_bytes(broken)
        status, data = self.request('/api/feedback')
        self.assertEqual(status, 200)
        self.assertEqual(data['entries'], [])
        self.assertEqual(data['unreadable_count'], 1)
        for course in BOOTSTRAPS:
            self.bootstrap(course)
        self.assertEqual(paths[0].read_bytes(), broken)

    def test_python_typed_primer_and_retry_survive_restart_without_task_passes(self):
        boot = self.bootstrap()
        diagnostic = {'answers': {'dictionary': {'value': "row['status']", 'correct': True}},
                      'completed': False,
                      'function_primer': {'value': '5', 'retry_value': '8', 'retry_draft': '8'}}
        status, saved = self.request('/api/save', {'expected_revision': boot['state']['revision'],
            'diagnostic': diagnostic}, boot)
        self.assertEqual(status, 200, saved)
        self.assertEqual(saved['state']['tasks'], boot['state']['tasks'])
        port = self.port
        self.stop()
        self.start(self.root, port)
        reopened = self.bootstrap()['state']
        self.assertEqual(reopened['diagnostic'], diagnostic)
        self.assertEqual(reopened['tasks'], boot['state']['tasks'])
        self.assertEqual(reopened['attempts'], [])


@unittest.skipUnless(shutil.which('node'), 'Node unavailable: actual frontend behavior was not checked')
class B5PythonFrontendAcceptance(unittest.TestCase):
    def js(self, script):
        # Reuse only the established minimal DOM/network fixture. Production
        # functions are exposed by the fixture, never reimplemented here.
        fixture = (ROOT/'tests/frontend_python_state.js').read_text()
        fixture = fixture.split('const tests=[];')[0]
        marker = 'changed,adopt,saveInside'
        self.assertIn(marker, fixture)
        fixture = fixture.replace(marker,
            'setLesson(value){lesson=value;},setDiagnosticIndex(value){diagnosticIndex=value;},'
            'answerMatches,diagnosticCorrect,answerDiagnostic,bindPrimer,' + marker)
        script = fixture + '\n(async()=>{\n' + script + '\n})().catch(e=>{console.error(e);process.exitCode=1;});'
        result = subprocess.run([shutil.which('node'), '-e', script], cwd=ROOT/'tests',
            env=dict(os.environ, CG_LESSON=json.dumps(LESSON)), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_typed_diagnostic_is_not_satisfied_by_old_choice_or_executable_text(self):
        self.js(r'''
const h=harness();const lesson=JSON.parse(process.env.CG_LESSON);h.app.setLesson(lesson);
const q=lesson.diagnostics[0];
assert.equal(h.app.diagnosticCorrect(q,{choice:1,correct:true}),false);
assert.equal(h.app.answerMatches(q.input," row [ \"status\" ] "),true);
assert.equal(h.app.answerMatches(q.input,"row['confirmed']"),false);
assert.equal(h.app.answerMatches(q.input,"row.status"),false);
assert.equal(h.app.answerMatches(q.input,"row['status']; throw Error('executed')"),false);
assert.equal(h.app.answerMatches(lesson.diagnostics[1].input,'6'),true);
assert.equal(h.app.answerMatches(lesson.diagnostics[1].remediation.retry.input,'6'),false);
assert.equal(h.app.answerMatches(lesson.diagnostics[1].remediation.retry.input,'8'),true);
assert.equal(h.app.answerMatches(lesson.diagnostics[2].input,'True'),true);
assert.equal(h.app.answerMatches(lesson.diagnostics[2].input,'False'),false);
assert.equal(h.app.answerMatches(lesson.diagnostics[2].input,'TRUE'),false);
const before=JSON.stringify(h.app.state.tasks);
h.app.answerDiagnostic("row['confirmed']",false);
assert.equal(h.app.state.diagnostic.answers.dictionary.correct,false);
h.app.answerDiagnostic("row['quantity']",true);
assert.equal(h.app.state.diagnostic.answers.dictionary.retry_correct,true);
assert.equal(h.app.state.diagnostic.completed,false);
assert.equal(JSON.stringify(h.app.state.tasks),before);
''')

    def test_primer_input_and_retry_are_in_actual_save_payload(self):
        self.js(r'''
const h=harness();h.app.setLesson(JSON.parse(process.env.CG_LESSON));h.app.bindPrimer();
h.element('#primer-input').value='5';h.element('#primer-form').onsubmit({preventDefault(){}});
h.element('#primer-retry-input').value='8';h.element('#primer-retry-form').onsubmit({preventDefault(){}});
assert.equal(h.element('#function-primer').open,true);
const saving=h.app.saveInside();await tick();const payload=JSON.parse(h.requests[0].options.body);
assert.equal(payload.diagnostic.function_primer.value,'5');
assert.equal(payload.diagnostic.function_primer.retry_value,'8');
assert.equal(payload.diagnostic.completed,false);
const saved=copy(h.app.state);saved.revision++;h.nextReply({state:saved});await saving;
assert.equal(h.app.dirty,false);assert.deepEqual(h.app.state.attempts,[]);
''')

    def test_clear_prediction_changes_only_prediction_preserving_code_files_and_history(self):
        self.js(r'''
const h=harness();h.app.setLesson(JSON.parse(process.env.CG_LESSON));
h.app.state.tasks.a.prediction={order_count:3,unit_count:10,selected_order_ids:['A01']};
h.app.state.attempts=[{id:'past-attempt',prediction:{order_count:3}}];
const before=copy(h.app.state);h.app.bindWorkspace();h.element('#clear-prediction').onclick();
assert.equal(h.app.state.tasks.a.code,before.tasks.a.code);
assert.deepEqual(copy(h.app.state.tasks.a.files),before.tasks.a.files);
assert.deepEqual(copy(h.app.state.attempts),before.attempts);
assert.deepEqual(copy(h.app.state.tasks.a.prediction),{order_count:'',unit_count:'',selected_order_ids:[]});
const saving=h.app.saveInside();await tick();const payload=JSON.parse(h.requests[0].options.body);
assert.deepEqual(Object.keys(payload.task).sort(),['id','prediction']);
const saved=copy(h.app.state);saved.revision++;h.nextReply({state:saved});await saving;
''')


@unittest.skipUnless(shutil.which('node'), 'Node unavailable: shared browser storage was not checked')
class B5FeedbackStorageAcceptance(unittest.TestCase):
    def js(self, script):
        result = subprocess.run([shutil.which('node'), '-e', JS_PRELUDE + '\n' + script],
            env=dict(os.environ, CG_COMMON=str(ROOT/'web/common.js')),
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_feedback_drafts_are_owned_by_tab_and_isolated_by_course_and_workspace(self):
        self.js(r'''
const a=runtime(),b=runtime(),sql=runtime('sql'),other=runtime();
a.acceptBootstrap(boot());b.acceptBootstrap(boot());sql.acceptBootstrap(boot('workspace_alpha','sql'));other.acceptBootstrap(boot('workspace_beta'));
a.storage.write('feedback-draft',{dirty:true,at:'2026-01-01',client_event_id:'one',observed:'original draft'});
b.storage.write('feedback-draft',{dirty:false,at:'2026-01-02',client_event_id:'two',observed:'saved second tab'});
assert.notEqual(a.storage.key('feedback-draft'),b.storage.key('feedback-draft'));
assert.equal(b.storage.read('feedback-draft').observed,'original draft');
assert.equal(sql.storage.read('feedback-draft'),null);assert.equal(other.storage.read('feedback-draft'),null);
assert.equal(a.storage.read('draft'),null,'feedback cannot replace a course editor draft');
b.storage.write('feedback-draft',{dirty:true,at:'2026-01-03',client_event_id:'two',observed:'new second tab'});
assert.equal(a.storage.read('feedback-draft').observed,'original draft');
assert.equal(b.storage.read('feedback-draft').observed,'new second tab');
''')

    def test_confirmed_feedback_cannot_consume_newer_original_page_edits(self):
        self.js(r'''
const a=runtime(),b=runtime();a.acceptBootstrap(boot());b.acceptBootstrap(boot());
a.storage.write('feedback-draft',{dirty:true,client_event_id:'one',observed:'initial'});
const recovered=b.storage.read('feedback-draft');
a.storage.write('feedback-draft',{dirty:true,client_event_id:'one',observed:'edited during request'});
assert.equal(b.storage.consume('feedback-draft',recovered),false);
assert.equal(a.storage.read('feedback-draft').observed,'edited during request');
const latest=b.storage.read('feedback-draft');assert.equal(b.storage.consume('feedback-draft',latest),true);
assert.equal(a.storage.read('feedback-draft'),null);
''')


class B5SqlObservationAcceptance(unittest.TestCase):
    def test_teaching_contrasts_execute_real_sql_without_becoming_target_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = SqlEngine(Path(directory))
            try:
                definitions = {step['id']: step for step in sql_lesson.STEPS}
                for task_id, count, ids in [('null_city', 0, []),
                        ('left_on', 6, [1, 1, 2, 2, 3, 4]), ('having', 1, [104])]:
                    with self.subTest(task=task_id):
                        query = definitions[task_id]['probes'][0]['sql']
                        engine.save({'expected_revision': engine.get_state()['revision'],
                                     'task': {'id': task_id, 'sql': query}})
                        attempt = engine.run(task_id, 'run')['attempt']
                        self.assertIsNone(attempt['error'])
                        self.assertEqual(len(attempt['actual']['rows']), count)
                        self.assertEqual([row[0] for row in attempt['actual']['rows']], ids)
                        self.assertEqual(attempt['status'], 'failed')
                        self.assertFalse(attempt['explanation_verified'])
                        self.assertNotEqual(engine.get_state()['tasks'][task_id]['status'], 'passed')
            finally:
                engine.close()


@unittest.skipUnless(shutil.which('node'), 'Node unavailable: SQL interaction was not checked')
class B5SqlFrontendAcceptance(unittest.TestCase):
    def js(self, script):
        fixture = (ROOT/'tests/frontend_state.js').read_text().split('let count=0;')[0]
        fixture = fixture.replace('help:${help},patch:',
            'help:${help},replace:offerSQLReplacement,lookback:showPreviousResult,result:resultHTML,'
            'backups:()=>runtime.storage.listBackups(),patch:')
        fixture = fixture.replace('focus(){},replaceWith(){}',
            'focus(){},showModal(){this.open=true;},close(){this.open=false;},replaceWith(){}')
        fixture = fixture.replace('return{h,requests,state,collection:', 'return{h,nodes,context,requests,state,collection:')
        result = subprocess.run([shutil.which('node'), '-e', fixture + '\n(async()=>{\n' + script +
            '\n})().catch(e=>{console.error(e);process.exitCode=1;});'], cwd=ROOT/'tests',
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_explicit_carry_backs_up_before_replacing_and_does_not_execute_or_copy_passes(self):
        self.js(r'''
const a=harness('sql');const before=clone(a.h.get());
a.h.replace('SELECT 9;','carry my previous query');assert.equal(a.h.get().tasks.one.sql,'first');
a.nodes.get('#confirm-sql-replace').onclick();assert.equal(a.h.get().tasks.one.sql,'SELECT 9;');
assert.equal(a.requests.length,0);assert.equal(a.h.get().tasks.one.status,before.tasks.one.status);
assert.equal(a.h.get().tasks.one.last_result,null);assert.equal(a.h.backups()[0].value.tasks.one.sql,'first');
const b=harness('sql');b.context.localStorage.setItem=()=>{throw Error('quota')};
b.h.replace('SELECT 8;','copy');b.nodes.get('#confirm-sql-replace').onclick();
assert.equal(b.h.get().tasks.one.sql,'first');assert.equal(b.requests.length,0);
''')

    def test_observation_mismatch_is_visually_distinct_from_execution_error_or_submit_failure(self):
        self.js(r'''
const a=harness('sql');const attempt={id:'a',task_id:'one',mode:'run',status:'failed',
created_at:'2026-11-16',actual:{columns:['customer_id'],rows:[]},expected:{columns:['customer_id'],rows:[[3]]},checks:[],
snapshot:{revision:0,sql:'SELECT customer_id FROM customers WHERE city = NULL',snapshot_id:'base'},summary:'target differs'};
const before=clone(attempt);const rendered=a.h.result(attempt);
assert.doesNotMatch(rendered,/class="result-card (?:success|failure)"/);
assert.match(a.h.result({...attempt,mode:'submit'}),/class="result-card failure"/);
assert.match(a.h.result({...attempt,error:{type:'SQLiteError',message:'unknown column'}}),/class="result-card failure"/);
assert.deepEqual(attempt,before);assert.equal(a.h.get().tasks.one.status,'draft');
''')

    def test_previous_result_is_read_only_and_never_fabricated_when_missing(self):
        self.js(r'''
const a=harness('sql');const state=clone(a.state);state.tasks.previous={...state.tasks.one,id:'previous',title:'previous'};a.h.set(state);
await a.h.lookback('previous');assert.equal(a.requests.length,0);
assert.doesNotMatch(a.nodes.get('#dialog-content').innerHTML,/<table/);
const record={id:'old',task_id:'previous',created_at:'2026-11-16',status:'failed',actual:{columns:['observed_value'],rows:[[937]]},snapshot:{revision:0,sql:'SELECT 937 AS observed_value',snapshot_id:'base',snapshot_version:'version-1'}};
state.tasks.previous.last_result=record;a.h.set(state);const before=clone(a.h.get());
await a.h.lookback('previous');const html=a.nodes.get('#dialog-content').innerHTML;
assert.match(html,/937/);assert.match(html,/SELECT 937 AS observed_value/);assert.match(html,/version-1/);
assert.deepEqual(a.h.get(),before);assert.equal(a.requests.length,0);
''')


if __name__ == '__main__':
    unittest.main()
