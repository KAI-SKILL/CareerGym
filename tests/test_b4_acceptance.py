"""Independent B4 cross-workspace acceptance using real loopback HTTP.

These tests check state isolation, reconnects and evidence boundaries. They do
not run or claim Docker container validation. Frontend checks execute shipped
JavaScript with controlled responses, not screenshots or a mirrored reducer.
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
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import create_server


BOOTSTRAPS = {'python':'/api/bootstrap', 'sql':'/api/sql/bootstrap',
              'docker':'/api/docker/bootstrap'}
NODE = shutil.which('node')

JS_PRELUDE = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class MemoryStorage {
 constructor(){this.data=new Map();}
 get length(){return this.data.size;}
 key(i){return [...this.data.keys()][i]??null;}
 getItem(k){return this.data.get(k)??null;}
 setItem(k,v){this.data.set(String(k),String(v));}
 removeItem(k){this.data.delete(k);}
}
globalThis.localStorage=new MemoryStorage();
globalThis.location={href:'http://127.0.0.1:8765/',origin:'http://127.0.0.1:8765',assign(url){this.assigned=url;}};
globalThis.document={querySelectorAll(){return [];}};
vm.runInThisContext(fs.readFileSync(process.env.CG_COMMON,'utf8'),{filename:'web/common.js'});
const boot=(id='workspace_alpha',course='python',revision=0,token='token-one')=>({workspace:{id,course},state:{revision},token});
const response=data=>({ok:true,status:200,json:async()=>data});
const runtime=(course='python')=>CareerGym.createRuntime({course,bootstrap:'/api/'+course+'/bootstrap'});
'''


@unittest.skipUnless(NODE,'Node executable unavailable; JavaScript integration was not executed')
class SharedRuntimeAcceptance(unittest.TestCase):
    def js(self, script):
        result=subprocess.run([NODE,'-e',JS_PRELUDE+'\n(async()=>{\n'+script+
            '\n})().catch(e=>{console.error(e);process.exitCode=1;});'],
            env=dict(os.environ,CG_COMMON=str(ROOT/'web/common.js')),
            capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)

    def test_invalid_json_and_unknown_completion_never_retry_mutation(self):
        self.js(r'''
const r=runtime();r.acceptBootstrap(boot());let calls=0;
globalThis.fetch=async()=>{calls++;return {ok:true,status:200,json:async()=>{throw Error('partial body');}};};
await assert.rejects(()=>r.request('/api/save',{code:'unconfirmed'}),e=>e.code==='invalid_response');
assert.equal(calls,1);
globalThis.fetch=async()=>{calls++;throw Error('connection lost after server committed');};
await assert.rejects(()=>r.request('/api/run',{mode:'submit'}),e=>e.code==='connection_unknown');
assert.equal(calls,2,'An uncertain mutation must not be transparently replayed');
''')

    def test_invalid_or_older_state_cannot_acknowledge_a_save(self):
        self.js(r'''
for(const state of [undefined,{}, {revision:-1},{revision:1.5}])assert.throws(()=>CareerGym.validateState(state,4));
assert.throws(()=>CareerGym.validateState({revision:3},4),e=>e.code==='stale_response');
assert.equal(CareerGym.validateState({revision:5},4).revision,5);
''')

    def test_acknowledgement_removes_only_fields_still_equal_to_sent_snapshot(self):
        self.js(r'''
const sent={code:'v1',files:{'a.csv':'old'},prediction:{n:2}};
const current={code:'v2',files:{'a.csv':'new'},prediction:{n:2},selected_file:'b.csv'};
assert.deepEqual(CareerGym.acknowledgePatch(current,sent),{code:'v2',files:{'a.csv':'new'},selected_file:'b.csv'});
assert.deepEqual(sent,{code:'v1',files:{'a.csv':'old'},prediction:{n:2}},'request snapshot remains unchanged');
''')

    def test_storage_separates_root_course_and_live_tab_owners(self):
        self.js(r'''
const a=runtime(),a2=runtime(),sql=runtime('sql'),other=runtime();
a.acceptBootstrap(boot());a2.acceptBootstrap(boot());sql.acceptBootstrap(boot('workspace_alpha','sql'));other.acceptBootstrap(boot('workspace_beta'));
a.storage.write('draft',{dirty:true,at:'2026-01-01',code:'tab-one draft'});
a2.storage.write('draft',{dirty:false,at:'2026-01-02',code:'tab-two saved'});
assert.equal(a2.storage.read('draft').code,'tab-one draft','clean tab cannot erase another dirty draft');
assert.equal(sql.storage.read('draft'),null);assert.equal(other.storage.read('draft'),null);
assert.notEqual(a.storage.key('draft'),a2.storage.key('draft'));
''')

    def test_recovery_consumption_does_not_remove_a_newer_tab_edit(self):
        self.js(r'''
const a=runtime(),b=runtime();a.acceptBootstrap(boot());b.acceptBootstrap(boot());
a.storage.write('draft',{dirty:true,code:'version one'});
const old=b.storage.read('draft');
a.storage.write('draft',{dirty:true,code:'version two'});
assert.equal(b.storage.consume('draft',old),false);
assert.equal(b.storage.read('draft').code,'version two');
''')

    def test_backup_listing_is_retrievable_complete_read_only_and_scope_isolated(self):
        self.js(r'''
const a=runtime('docker'),same=runtime('docker'),other=runtime('docker'),sql=runtime('sql');
a.acceptBootstrap(boot('workspace_alpha','docker'));same.acceptBootstrap(boot('workspace_alpha','docker'));
other.acceptBootstrap(boot('workspace_beta','docker'));sql.acceptBootstrap(boot('workspace_alpha','sql'));
const original={dirty:true,projects:{one:{compose:'services: {}',prediction:'中文原稿'}},patches:{one:{port:18089}},meta:{stage:'observe'}};
a.storage.backup('conflict-original',original);const count=localStorage.length;
const rows=same.storage.listBackups();assert.equal(rows.length,1);assert.deepEqual(rows[0].value,original);
assert.equal(rows[0].label,'conflict-original');assert.ok(rows[0].created_at);
assert.deepEqual(other.storage.listBackups(),[]);assert.deepEqual(sql.storage.listBackups(),[]);
rows[0].value.projects.one.compose='changed local return';assert.deepEqual(a.storage.listBackups()[0].value,original);
assert.equal(localStorage.length,count,'Inspecting backups must not consume or delete them');
''')

    def test_backup_browser_downloads_complete_record_without_mutating_draft(self):
        self.js(r'''
const r=runtime('docker');r.acceptBootstrap(boot('workspace_alpha','docker'));
const original={dirty:true,patches:{one:{compose:'full original yaml',prediction:'recover me'}},meta:{stage:'write_note'}};
r.storage.backup('<source label>',original);const before=[...localStorage.data.entries()];
let handler,blob,clicked=false;const link={dataset:{backupIndex:'0'}};
const button={addEventListener:(_,fn)=>handler=fn,removeEventListener(){}};
const dialog={open:false,showModal(){this.open=true;}},title={},content={querySelectorAll:()=>[link]};
const nodes={'#browser-backups':button,'#detail-dialog':dialog,'#dialog-title':title,'#dialog-content':content};
document.querySelector=selector=>nodes[selector];document.createElement=()=>({click(){clicked=true;}});
URL.createObjectURL=value=>{blob=value;return 'blob:test-backup';};URL.revokeObjectURL=()=>{};
globalThis.setTimeout=fn=>{fn();return 1;};
r.bindBackupBrowser();handler();assert.equal(dialog.open,true);assert.ok(content.innerHTML.includes('&lt;source label&gt;'));
link.onclick();assert.equal(clicked,true);assert.deepEqual(JSON.parse(await blob.text()),original);
assert.deepEqual([...localStorage.data.entries()],before,'Download cannot clear any recovery source');
''')

    def test_docker_job_cache_reopens_only_for_same_workspace_and_course(self):
        self.js(r'''
const a=runtime('docker'),reopened=runtime('docker'),copied=runtime('docker'),sql=runtime('sql');
a.acceptBootstrap(boot('workspace_alpha','docker'));reopened.acceptBootstrap(boot('workspace_alpha','docker'));
copied.acceptBootstrap(boot('workspace_beta','docker'));sql.acceptBootstrap(boot('workspace_alpha','sql'));
a.storage.write('job',{id:'original-job',status:'running',project_id:'original-project'});
assert.equal(reopened.storage.read('job').id,'original-job');
assert.equal(copied.storage.read('job'),null);assert.equal(sql.storage.read('job'),null);
''')

    def test_workspace_switch_locks_writes_and_preserves_original_cache(self):
        self.js(r'''
const r=runtime();r.acceptBootstrap(boot());r.storage.write('draft',{dirty:true,code:'original private draft'});
const oldKey=r.storage.key('draft');let sent=0;globalThis.fetch=async()=>{sent++;return response({});};
assert.throws(()=>r.acceptBootstrap(boot('workspace_beta','python',0,'new-token')),e=>e.code==='workspace_changed');
await assert.rejects(()=>r.request('/api/save',{code:'must stay original'}),e=>e.code==='workspace_changed');
assert.equal(sent,0);assert.equal(r.storage.key('draft'),oldKey);
assert.equal(r.storage.read('draft').code,'original private draft');
''')

    def test_same_workspace_restart_uses_new_token_and_workspace_header(self):
        self.js(r'''
const r=runtime();r.acceptBootstrap(boot());r.acceptBootstrap(boot('workspace_alpha','python',5,'token-new'));
let sent;globalThis.fetch=async(path,options)=>{sent={path,options};return response({state:{revision:6}});};
await r.request('/api/save',{expected_revision:5});
assert.equal(sent.options.headers['X-CareerGym-Token'],'token-new');
assert.equal(sent.options.headers['X-CareerGym-Workspace'],'workspace_alpha');
''')

    def test_late_bootstrap_response_cannot_roll_back_token_and_revision(self):
        self.js(r'''
const r=runtime(),pending=[];globalThis.fetch=()=>new Promise(resolve=>pending.push(resolve));
const first=r.bootstrap().then(value=>({value}),error=>({error}));
const second=r.bootstrap().then(value=>({value}),error=>({error}));
pending[1](response(boot('workspace_alpha','python',8,'token-new')));
assert.equal((await second).value.state.revision,8);
pending[0](response(boot('workspace_alpha','python',3,'token-old')));
const old=await first;assert.ok(old.error,'Out-of-order bootstrap must not be adopted');
let sent;globalThis.fetch=async(path,options)=>{sent=options;return response({state:{revision:9}});};
await r.request('/api/save',{});assert.equal(sent.headers['X-CareerGym-Token'],'token-new');
''')

    def test_rejected_incomplete_course_state_does_not_poison_reconnect_revision(self):
        self.js(r'''
const shape=state=>{if(typeof state?.tasks?.one?.code!=='string')throw Error('incomplete course state');};
const valid=(revision,token)=>({...boot('workspace_alpha','python',revision,token),state:{revision,tasks:{one:{code:'original'}}}});
const r=CareerGym.createRuntime({course:'python',bootstrap:'/api/bootstrap',validateState:shape});
r.acceptBootstrap(valid(5,'token-old'));r.storage.write('draft',{dirty:true,code:'must survive'});
globalThis.fetch=async()=>response({state:{revision:999}});
const incomplete=await r.request('/api/save',{expected_revision:5});
assert.throws(()=>shape(incomplete.state)); // course rejects it, so never confirms this state
globalThis.fetch=async()=>response(valid(5,'token-new'));
assert.equal((await r.bootstrap()).state.revision,5,'A rejected high revision must not lock out a real reconnect');
assert.equal(r.storage.read('draft').code,'must survive');
let sent;globalThis.fetch=async(_,options)=>{sent=options;return response({});};
await r.request('/api/save',{});assert.equal(sent.headers['X-CareerGym-Token'],'token-new');
''')

    def test_incomplete_bootstrap_cannot_replace_token_or_poison_current_revision(self):
        self.js(r'''
const shape=state=>{if(typeof state?.tasks?.one?.code!=='string')throw Error('incomplete course state');};
const good={...boot('workspace_alpha','python',5,'token-old'),state:{revision:5,tasks:{one:{code:'draft'}}}};
const r=CareerGym.createRuntime({course:'python',bootstrap:'/api/bootstrap',validateState:shape});r.acceptBootstrap(good);
globalThis.fetch=async()=>response(boot('workspace_alpha','python',999,'untrusted-token'));
await assert.rejects(()=>r.bootstrap());
let sent;globalThis.fetch=async(_,options)=>{sent=options;return response({});};
await r.request('/api/save',{});assert.equal(sent.headers['X-CareerGym-Token'],'token-old');
globalThis.fetch=async()=>response(good);assert.equal((await r.bootstrap()).state.revision,5);
''')

    def test_navigation_captures_link_before_async_event_current_target_is_cleared(self):
        self.js(r'''
let handler;const link={getAttribute:()=>'/sql',addEventListener:(_,fn)=>handler=fn,removeEventListener(){}};
document.querySelectorAll=()=>[link];
const r=runtime();r.acceptBootstrap(boot());const errors=[];
r.bindNavigation({save:async()=>{},onError:e=>errors.push(e)});
const event={currentTarget:link,preventDefault(){}};
const promise=handler(event);event.currentTarget=null;await promise;
assert.deepEqual(errors,[]);assert.equal(location.assigned,'http://127.0.0.1:8765/sql');
''')

    def test_queue_recovers_after_failure_without_reordering_following_saves(self):
        self.js(r'''
const enqueue=CareerGym.serialQueue(),events=[];
const one=enqueue(async()=>{events.push('one');throw Error('save conflict');}).catch(()=>{});
const two=enqueue(async()=>{events.push('two');return 'second';});
const three=enqueue(async()=>{events.push('three');return 'third';});
await one;assert.equal(await two,'second');assert.equal(await three,'third');
assert.deepEqual(events,['one','two','three']);
''')


class CrossWorkspaceHttpAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='b4-cross-workspace-')
        self.base = Path(self.temp.name)
        self.root = self.base/'first'
        self.server = None
        self.thread = None
        self.start(self.root)

    def tearDown(self):
        self.stop()
        self.temp.cleanup()

    def start(self, root, port=0):
        self.server = create_server(root, port=port)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever,
            kwargs={'poll_interval':.01}, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server is not None:
            self.server.shutdown(); self.server.server_close()
            self.thread.join(2)
            self.server = None

    def request(self, path, payload=None, token=None, workspace=None):
        headers = {'Origin':f'http://127.0.0.1:{self.port}'}
        if token is not None: headers['X-CareerGym-Token'] = token
        if workspace is not None: headers['X-CareerGym-Workspace'] = workspace
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers['Content-Type'] = 'application/json'
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            conn.request('GET' if payload is None else 'POST', path, body, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read().decode('utf-8'))
        finally: conn.close()

    def bootstrap(self, course='python'):
        status, data = self.request(BOOTSTRAPS[course])
        self.assertEqual(status, 200, data)
        self.assertIsInstance(data.get('workspace'), dict, data.keys())
        self.assertTrue(data['workspace'].get('id'))
        self.assertEqual(data['workspace'].get('course'), course)
        return data

    def write(self, path, payload, boot, expected=200):
        status, result = self.request(path, payload, boot['token'], boot['workspace']['id'])
        self.assertEqual(status, expected, result)
        return result

    def test_bootstrap_identity_is_shared_root_but_course_specific(self):
        boots = {name:self.bootstrap(name) for name in BOOTSTRAPS}
        self.assertEqual(len({b['workspace']['id'] for b in boots.values()}), 1)
        self.assertEqual(len({b['workspace']['course'] for b in boots.values()}), 3)
        self.assertEqual(len({b['token'] for b in boots.values()}), 1)

    def test_same_port_restart_rotates_token_preserving_workspace_and_draft(self):
        old = self.bootstrap()
        self.write('/api/save', {'expected_revision':old['state']['revision'],
            'task':{'id':'practice','code':'# learner draft before restart\n'}}, old)
        port = self.port; self.stop(); self.start(self.root, port)
        fresh = self.bootstrap()
        self.assertEqual(old['workspace']['id'], fresh['workspace']['id'])
        self.assertNotEqual(old['token'], fresh['token'])
        self.assertEqual(fresh['state']['tasks']['practice']['code'], '# learner draft before restart\n')
        status, denied = self.request('/api/save', {'expected_revision':fresh['state']['revision'],
            'task':{'id':'practice','code':'# stale-token overwrite\n'}}, old['token'], old['workspace']['id'])
        self.assertEqual(status,403,denied)
        self.assertEqual(self.bootstrap()['state'],fresh['state'])

    def test_same_port_different_directory_rejects_old_workspace_even_with_new_token(self):
        old = self.bootstrap('sql')
        port = self.port; self.stop(); self.start(self.base/'second', port)
        fresh = self.bootstrap('sql')
        self.assertNotEqual(old['workspace']['id'], fresh['workspace']['id'])
        status, denied = self.request('/api/sql/save', {'expected_revision':fresh['state']['revision'],
            'task':{'id':'report','sql':'SELECT 9981 AS alien_draft;'}}, fresh['token'], old['workspace']['id'])
        self.assertIn(status,(403,409),denied)
        self.assertEqual(self.bootstrap('sql')['state'],fresh['state'])

    def test_completed_docker_job_and_recorded_history_survive_restart_without_replay(self):
        old=self.bootstrap('docker')
        result=self.write('/api/docker/action',{'expected_revision':old['state']['revision'],
            'action':'check_environment'},old)
        jid=result['job']['id'];deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            status,job=self.request('/api/docker/job?id='+jid)
            self.assertEqual(status,200,job)
            if job['job']['status'] in ('completed','failed'):break
            time.sleep(.01)
        self.assertEqual(job['job']['status'],'completed')
        aid=job['attempt']['id'];before=copy.deepcopy(job['attempt'])
        port=self.port;self.stop();self.start(self.root,port)
        fresh=self.bootstrap('docker')
        self.assertEqual(fresh['workspace']['id'],old['workspace']['id'])
        status,restored=self.request('/api/docker/job?id='+jid)
        self.assertEqual(status,200,restored)
        self.assertEqual(restored['job']['status'],'completed')
        self.assertEqual(restored['job']['attempt_id'],aid)
        self.assertEqual(restored['attempt'],before)
        self.assertIsNone(fresh['state']['running_job'])
        self.assertIn(aid,{row['id'] for row in fresh['state']['history']})
        self.assertEqual(len(fresh['state']['history']),1,'Reopening an old job must not execute it again')
        status,record=self.request('/api/docker/attempt?id='+aid)
        self.assertEqual(status,200,record)
        self.assertEqual(record['attempt'],before)

    def test_copied_data_directory_gets_distinct_workspace_identity(self):
        old = self.bootstrap()
        self.write('/api/save', {'expected_revision':old['state']['revision'],
            'task':{'id':'practice','code':'# explicitly copied existing draft\n'}}, old)
        self.stop(); copied = self.base/'copied'; shutil.copytree(self.root,copied)
        self.start(copied)
        new = self.bootstrap()
        self.assertNotEqual(old['workspace']['id'],new['workspace']['id'])
        self.assertEqual(new['state']['tasks']['practice']['code'],'# explicitly copied existing draft\n')
        self.assertTrue(Path(new['state']['tasks']['practice']['code_path']).is_relative_to(copied))

    def test_copied_docker_project_cannot_modify_original_files_or_start_commands(self):
        old=self.bootstrap('docker')
        prepared=self.write('/api/docker/prepare',{'expected_revision':old['state']['revision']},old)
        pid=prepared['project']['id'];source=Path(prepared['project']['path'])/'compose.yaml'
        original=source.read_bytes()
        self.stop();copied=self.base/'copied-docker';shutil.copytree(self.root,copied);self.start(copied)
        fresh=self.bootstrap('docker')
        self.assertEqual(fresh['state']['projects'][pid]['ownership']['status'],'unavailable')
        for endpoint,extra in [('/api/docker/save',{'project':{'id':pid,'compose':'services: {}'}}),
                               ('/api/docker/action',{'project_id':pid,'action':'start'})]:
            result=self.write(endpoint,{'expected_revision':fresh['state']['revision'],**extra},fresh,409)
            self.assertEqual(result['error']['code'],'project_ownership')
        self.assertEqual(source.read_bytes(),original)
        result=self.write('/api/docker/new-task',{'expected_revision':fresh['state']['revision']},fresh)
        self.assertEqual(result['project']['ownership']['status'],'owned')
        self.assertTrue(Path(result['project']['path']).is_relative_to(copied))

    def test_three_workbenches_keep_separate_drafts_help_and_revisions(self):
        py,sql,docker = (self.bootstrap(name) for name in ('python','sql','docker'))
        self.write('/api/save', {'expected_revision':py['state']['revision'],
            'task':{'id':'practice','code':'# Python-only revision\n'}}, py)
        self.assertEqual(self.bootstrap('sql')['state'],sql['state'])
        self.assertEqual(self.bootstrap('docker')['state'],docker['state'])
        self.write('/api/sql/save', {'expected_revision':sql['state']['revision'],
            'task':{'id':'report','sql':'SELECT 19 AS sql_only;'}}, sql)
        self.write('/api/sql/help', {'task_id':'report','level':3}, sql)
        prepared = self.write('/api/docker/prepare', {'expected_revision':docker['state']['revision']}, docker)
        pid = prepared['project']['id']
        self.write('/api/docker/save', {'expected_revision':prepared['state']['revision'],
            'project':{'id':pid,'prediction':'Docker-only hypothesis'}}, docker)
        actual = self.bootstrap()
        self.assertEqual(actual['state']['tasks']['practice']['code'],'# Python-only revision\n')
        self.assertFalse(actual['state']['tasks']['practice']['answer_viewed'])
        self.assertTrue(self.bootstrap('sql')['state']['tasks']['report']['answer_viewed'])
        project = self.bootstrap('docker')['state']['projects'][pid]
        self.assertEqual(project['prediction'],'Docker-only hypothesis')
        self.assertFalse(project['answer_viewed'])
        self.assertEqual(project['validation']['status'],'incomplete')

    def test_concurrent_same_revision_saves_accept_exactly_one_per_workbench(self):
        for course in BOOTSTRAPS:
            with self.subTest(course=course):
                boot = self.bootstrap(course)
                if course=='docker':
                    p = self.write('/api/docker/prepare', {'expected_revision':boot['state']['revision']}, boot)
                    boot['state'] = p['state']; item_id = p['project']['id']
                else: item_id = 'practice' if course=='python' else 'report'
                path = '/api/save' if course=='python' else '/api/'+course+'/save'
                barrier = threading.Barrier(3); outcomes=[]
                def save(value):
                    patch = {'id':item_id, ('prediction' if course=='docker' else 'code' if course=='python' else 'sql'):value}
                    payload = {'expected_revision':boot['state']['revision'],
                               'project' if course=='docker' else 'task':patch}
                    barrier.wait()
                    outcomes.append(self.request(path,payload,boot['token'],boot['workspace']['id']))
                threads = [threading.Thread(target=save,args=(value,)) for value in ('draft-A','draft-B')]
                for t in threads:t.start()
                barrier.wait()
                for t in threads:t.join(5)
                self.assertTrue(all(not t.is_alive() for t in threads))
                self.assertEqual(sorted(status for status,_ in outcomes),[200,409],outcomes)

    def test_corrupt_one_course_does_not_disable_other_workbenches_or_overwrite_file(self):
        self.stop()
        for broken in BOOTSTRAPS:
            with self.subTest(course=broken):
                root = self.base/('corrupt-'+broken)
                self.start(root)
                for course in BOOTSTRAPS:self.bootstrap(course)
                self.stop()
                path = root/('state.json' if broken=='python' else broken+'/state.json')
                invalid = b'{ preserve malformed original '
                path.write_bytes(invalid)
                self.start(root)
                status, data = self.request(BOOTSTRAPS[broken])
                self.assertEqual(status,503,data)
                self.assertIn('error',data)
                for course in BOOTSTRAPS:
                    if course!=broken:self.bootstrap(course)
                self.assertEqual(path.read_bytes(),invalid)
                self.stop()


if __name__=='__main__':
    unittest.main()
