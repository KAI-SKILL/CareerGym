"""Independent B3 acceptance.

Real loopback HTTP tests and filesystem/state tests are component evidence only.
They do not simulate successful Docker execution or certify the container chain.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from docker_runner import DockerTransport
from docker_engine import DockerEngine
from engine import AppError


class DelayedBodyHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        body = b'{"status":"ready"}'
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.flush()
        try:
            if self.path == '/late-body':
                time.sleep(0.3)
                self.wfile.write(body)
            else:
                for byte in body:
                    self.wfile.write(bytes([byte]))
                    self.wfile.flush()
                    time.sleep(0.04)
        except (BrokenPipeError, ConnectionResetError):
            pass


class DockerHttpDeadlineAcceptance(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), DelayedBodyHandler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()
        self.transport = DockerTransport()

    def tearDown(self):
        self.transport.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(1)

    def test_status_headers_with_timed_out_body_do_not_satisfy_wait(self):
        ready, observations = self.transport.wait_http(
            self.server.server_port, '/late-body', expected=200,
            timeout=0.12, max_attempts=1)
        self.assertFalse(ready, 'HTTP headers alone must not mark an incomplete response successful')
        self.assertTrue(observations)
        self.assertTrue(observations[-1].get('timeout') or observations[-1].get('error'))

    def test_slow_body_cannot_extend_request_deadline_forever(self):
        started = time.monotonic()
        result = self.transport.http(self.server.server_port, '/drip', timeout=0.12)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.45, 'Per-read socket timeout is not a total request deadline')
        self.assertTrue(result.get('timeout') or result.get('error'))


class ProtocolDouble:
    """TEST ONLY: exercise verifier branches, not real container evidence.

    real_docker=True is deliberately set ONLY inside this test fixture so the
    verifier's success branch can be attacked. The production API cannot set it.
    No result of this class may be reported as Docker execution validation.
    """
    real_docker = True

    def __init__(self):
        self.started = False
        self.db_running = False
        self.api_serial = 0
        self.db_serial = 0
        self.volume_serial = 0
        self.host = None
        self.project = None
        self.service = None
        self.root = None
        self.port = None
        self.orphan_network = False
        self.notes = {}
        self.commands = []
        self.http_calls = []

    def close(self):
        pass

    def environment(self):
        return {'status':'ready','installed':True,'daemon':True,'compose':True,
                'linux':True,'summary':'TEST DOUBLE ONLY','records':[]}

    def identity(self):
        return {'api':f'{self.api_serial:064x}', self.service:f'{1000+self.db_serial:064x}'}

    def volume(self):
        return {'Name':self.project+'_pgdata','CreatedAt':f'volume-generation-{self.volume_serial}',
                'Driver':'local','Labels':{'com.docker.compose.project':self.project,
                                          'io.careergym.lab':self.project}}

    def command(self,args,cwd=None,timeout=15,env=None):
        self.commands.append(list(args))
        result={'kind':'command','argv':['TEST_ONLY_DOCKER',*args],'command':'TEST_ONLY_DOCKER '+str(args),
                'cwd':str(cwd),'exit_code':0,'stdout':'','stderr':'','timeout':False,'truncated':False}
        if cwd:
            self.root=Path(cwd)
            manifest=json.loads((self.root/'lab-manifest.json').read_text())
            self.project=manifest['project_name'];self.service=manifest['service']
        if args[0]=='compose':
            tail=args[args.index('-f')+2:]
            if tail[0]=='config':
                text=(self.root/'compose.yaml').read_text()
                host=re.search(r'^\s*DB_HOST:\s*([^\n]+)',text,re.M).group(1).strip().strip('"\'')
                values=dict(line.split('=',1) for line in (self.root/'.env').read_text().splitlines() if '=' in line)
                # Explicit normalized Compose protocol fixture, not a YAML
                # parser and never reported as genuine config validation.
                result['stdout']=json.dumps({'services':{
                    'api':{'environment':{'DB_HOST':host,'DB_PORT':'5432','DB_USER':'learner',
                                         'DB_NAME':'lab','DB_PASSWORD':values['LAB_DB_PASSWORD']},
                           'ports':[{'host_ip':'127.0.0.1','published':values['APP_PORT'],'target':8000,'protocol':'tcp'}]},
                    self.service:{'environment':{'POSTGRES_USER':'learner','POSTGRES_DB':'lab',
                                                 'POSTGRES_PASSWORD':values['LAB_DB_PASSWORD']},
                                  'image':re.search(r'    image: (.+)',text).group(1),
                                  'volumes':[{'type':'volume','source':'pgdata','target':'/var/lib/postgresql/data'},
                                             {'type':'bind','source':str(self.root/'db/init.sql'),
                                              'target':'/docker-entrypoint-initdb.d/001-notes.sql','read_only':True}]}}})
            elif tail[0]=='up':
                if not self.started:
                    self.api_serial+=1;self.db_serial+=1;self.started=True;self.db_running=True
                    if self.volume_serial==0:self.volume_serial=1
                elif '--no-deps' in tail:
                    self.api_serial+=1
                self.host=re.search(r'^\s*DB_HOST:\s*([^\n]+)',(self.root/'compose.yaml').read_text(),re.M).group(1).strip().strip('"\'')
                self.port=dict(line.split('=',1) for line in (self.root/'.env').read_text().splitlines() if '=' in line)['APP_PORT']
            elif tail[0]=='down':
                self.started=False;self.db_running=False
            elif tail[:1]==['stop']:
                self.db_running=False
            elif tail[:1]==['start']:
                self.db_running=True
            elif tail[:1]==['restart']:
                self.api_serial+=1
            elif tail[:1]==['logs']:
                result['stdout']=json.dumps({'event':'db_error','db_host':self.host,'db_port':5432})
            elif tail[:1]==['exec']:
                query=tail[-1]
                if query=='SELECT 1;':result['stdout']='1\n'
                else:
                    note_id=re.search(r"WHERE id='([^']+)'",query).group(1)
                    result['stdout']=json.dumps({'id':note_id,'text':self.notes[note_id]}) if note_id in self.notes else ''
        elif args[0]=='ps':
            if self.started:result['stdout']='\n'.join(self.identity().values())
        elif args[0]=='inspect':
            ids=self.identity();service=next(s for s,cid in ids.items() if cid==args[1])
            data={'Id':ids[service],'Image':'sha256:test-image',
                  'Config':{'Labels':{'com.docker.compose.project':self.project,
                                      'com.docker.compose.service':service,'io.careergym.lab':self.project},
                            'Env':[f'DB_HOST={self.host}','DB_PORT=5432','DB_PASSWORD=never-export-this-secret']},
                  'State':{'Status':'running' if service=='api' or self.db_running else 'exited',
                           'Health':{'Status':'healthy'}},
                  'NetworkSettings':{'Networks':{self.project+'_default':{}}},
                  'HostConfig':{'PortBindings':{'8000/tcp':[{'HostIp':'127.0.0.1','HostPort':self.port}]} if service=='api' else {}},
                  'Mounts':[] if service=='api' else [{'Type':'volume','Name':self.project+'_pgdata','Destination':'/var/lib/postgresql/data'}]}
            result['stdout']=json.dumps([data])
        elif args[:2]==['volume','inspect']:
            if self.volume_serial:result['stdout']=json.dumps([self.volume()])
            else:result.update(exit_code=1,stderr='No such volume')
        elif args[:2]==['network','inspect']:
            if self.started or self.orphan_network:result['stdout']=json.dumps([{'Name':self.project+'_default'}])
            else:result.update(exit_code=1,stderr='No such network')
        return result

    def http(self,port,path,method='GET',payload=None,timeout=5):
        self.http_calls.append({'port':port,'path':path,'method':method,'payload':copy.deepcopy(payload)})
        result={'kind':'http','method':method,'url':f'http://127.0.0.1:{port}{path}',
                'http_status':None,'body':None,'timeout':False,'truncated':False,'text':''}
        if not self.started:return dict(result,error='TEST ONLY: no container')
        if path=='/health/live':
            status,body=200,{'status':'live','instance_id':f'api-instance-{self.api_serial}'}
        elif not self.db_running or self.host!=self.service:
            status,body=503,{'error':{'category':'connection_refused','db_host':self.host,'db_port':5432}}
        elif path=='/health/ready':
            status,body=200,{'status':'ready','db_host':self.host,'instance_id':f'api-instance-{self.api_serial}'}
        elif method=='POST':
            prior=self.notes.get(payload['id'])
            if prior is not None and prior!=payload['text']:
                status,body=409,{'error':{'category':'note_conflict'}}
            else:
                self.notes[payload['id']]=payload['text']
                status,body=(200 if prior is not None else 201),dict(payload)
        else:
            nid=path.rsplit('/',1)[-1]
            status,body=(200,{'id':nid,'text':self.notes[nid]}) if nid in self.notes else (404,{'error':{'category':'note_not_found'}})
        return dict(result,http_status=status,body=body,text=json.dumps(body))

    def wait_http(self,port,path,expected=200,timeout=60,max_attempts=30):
        record=self.http(port,path)
        return record['http_status']==expected,[record]


class DockerStateAcceptance(unittest.TestCase):
    """Filesystem and state isolation; fixture success is NOT real Docker."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='docker-audit-')
        self.root=Path(self.temp.name)
        self.transport=ProtocolDouble()
        self.engine=DockerEngine(self.root,transport=self.transport)
        self.project=self.engine.prepare({'expected_revision':0})['project']
        self.pid=self.project['id']

    def tearDown(self):
        self.engine.close();self.temp.cleanup()

    def state(self):
        return self.engine.get_state()

    def save(self,**fields):
        return self.engine.save({'expected_revision':self.state()['revision'],'project':{'id':self.pid,**fields}})['state']

    def action(self,name):
        job=self.engine.action({'expected_revision':self.state()['revision'],'project_id':self.pid,'action':name})['job']
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            result=self.engine.get_job(job['id'])
            if result['job']['status'] in ('completed','failed'):
                self.assertEqual(result['job']['status'],'completed',result)
                return result['attempt']
            time.sleep(.005)
        self.fail('Bounded test-double action did not finish')

    def complete_protocol_double_chain(self):
        self.action('start')
        initial=self.action('observe')
        self.assertEqual(initial['status'],'passed',initial)
        selected=[r['id'] for r in initial['records'] if r.get('role') in {'ready_failure','direct_sql'}]
        repaired=re.sub(r'(?m)^(\s*DB_HOST:)\s*[^\r\n]+',r'\1 '+self.project['service'],self.project['compose'])
        self.save(compose=repaired,
                  prediction='API请求来自API容器，localhost指向API自己。',
                  explanation='修改文件后用up应用，再分别读取API与SQL。',selected_evidence=selected)
        self.action('apply')
        for name in ('check_ready','write_note','recreate_api','check_api_persistence','down','up',
                     'check_stack_persistence','stop_db','check_outage','start_db','check_recovery'):
            attempt=self.action(name)
            self.assertNotIn(attempt['status'],('failed','incomplete','manual_review'),(name,attempt))
        self.assertEqual(self.action('verify')['status'],'passed','TEST DOUBLE protocol baseline must reach verifier success branch')

    def ready_and_write(self):
        self.assertEqual(self.action('start')['status'],'observed')
        self.save(compose=self.project['compose'].replace('DB_HOST: localhost','DB_HOST: db'))
        self.assertEqual(self.action('apply')['status'],'observed')
        self.assertEqual(self.action('check_ready')['status'],'passed')
        self.assertEqual(self.action('write_note')['status'],'passed')
        return self.state()['projects'][self.pid]['attempt_note']

    def test_prepare_does_not_overwrite_unrelated_directory(self):
        other=self.root/'unrelated';other.mkdir();marker=other/'important.txt';marker.write_text('keep me')
        with self.assertRaises(AppError):
            self.engine.prepare({'expected_revision':self.state()['revision'],'path':str(other)})
        self.assertEqual(marker.read_text(),'keep me')
        self.assertEqual(list(other.iterdir()),[marker])

    def test_main_and_store_projects_keep_separate_help_and_drafts(self):
        self.engine.help({'project_id':self.pid,'level':3})
        self.save(prediction='keep-main-prediction')
        new=self.engine.new_task({'expected_revision':self.state()['revision']})['project']
        self.assertEqual((new['service'],new['port']),('store',18081))
        self.assertIn('DB_HOST: db',new['compose'])
        self.assertEqual(new['prediction'],'')
        self.assertEqual(new['help_level'],0)
        self.assertFalse(new['answer_viewed'])
        old=self.state()['projects'][self.pid]
        self.assertEqual(old['help_level'],3);self.assertTrue(old['answer_viewed'])
        self.assertEqual(old['prediction'],'keep-main-prediction')
        self.assertNotEqual(old['path'],new['path']);self.assertNotEqual(old['project_name'],new['project_name'])

    def test_save_rejects_invalid_port_atomically_and_stale_revision(self):
        old=self.state();compose_path=Path(self.project['path'])/'compose.yaml';text=compose_path.read_text()
        with self.assertRaises(AppError):self.save(port=1,compose='invalid changed draft')
        self.assertEqual(compose_path.read_text(),text);self.assertEqual(self.state(),old)
        self.save(prediction='new')
        with self.assertRaises(AppError):
            self.engine.save({'expected_revision':old['revision'],'project':{'id':self.pid,'prediction':'stale'}})
        self.assertEqual(self.state()['projects'][self.pid]['prediction'],'new')

    def test_unknown_compose_is_retained_but_never_executed(self):
        changed=self.project['compose'].replace('    read_only: true','    privileged: true\n    read_only: true')
        self.save(compose=changed)
        result=self.action('start')
        self.assertEqual(result['status'],'manual_review')
        self.assertFalse(self.transport.started)
        self.assertFalse(any('up' in cmd for cmd in self.transport.commands))
        self.assertEqual((Path(self.project['path'])/'compose.yaml').read_text(),changed)

    def test_provider_file_changes_block_commands(self):
        target=Path(self.project['path'])/'api'/'app.py'
        target.write_text(target.read_text()+'\n# changed provider code\n')
        result=self.action('start')
        self.assertEqual(result['status'],'manual_review');self.assertFalse(self.transport.started)

    def test_nonexistent_and_other_project_evidence_cannot_be_selected(self):
        with self.assertRaises(AppError):self.save(selected_evidence=['docker-00000000000000000000:r000'])
        self.action('start');attempt=self.action('observe')
        rid=next(r['id'] for r in attempt['records'] if r.get('role')=='direct_sql')
        new=self.engine.new_task({'expected_revision':self.state()['revision']})['project']
        with self.assertRaises(AppError):
            self.engine.save({'expected_revision':self.state()['revision'],'project':{'id':new['id'],'selected_evidence':[rid]}})

    def test_export_never_includes_database_credentials_or_raw_inspect_env(self):
        secret=next(x.split('=',1)[1] for x in (Path(self.project['path'])/'.env').read_text().splitlines() if x.startswith('LAB_DB_PASSWORD='))
        self.action('start');self.action('observe')
        exported=json.dumps(self.engine.export(),ensure_ascii=False)
        self.assertNotIn(secret,exported)
        self.assertNotIn('never-export-this-secret',exported)
        self.assertNotIn('_password_hash',exported)

    def test_lost_attempt_file_does_not_silently_generate_new_id(self):
        self.action('start');self.save(compose=self.project['compose'].replace('DB_HOST: localhost','DB_HOST: db'))
        self.action('apply');self.action('check_ready');self.action('write_note')
        original=self.state()['projects'][self.pid]['attempt_note']
        (Path(self.project['path'])/'.lab'/'attempt.json').unlink()
        result=self.action('write_note')
        self.assertNotEqual(result['status'],'passed')
        self.assertEqual(self.state()['projects'][self.pid]['attempt_note'],original)
        self.assertFalse((Path(self.project['path'])/'.lab'/'attempt.json').exists())

    def test_external_volume_replacement_and_reinsert_do_not_reuse_old_persistence_proof(self):
        self.complete_protocol_double_chain()
        self.transport.volume_serial+=1
        self.transport.notes.clear()
        self.action('write_note')
        result=self.action('verify')
        self.assertNotEqual(result['status'],'passed','Replacing a volume and re-inserting the old value must not reuse old persistence proof')

    def test_transport_declared_non_real_never_creates_passed_proof(self):
        self.transport.real_docker=False
        self.action('start')
        result=self.action('observe')
        self.assertEqual(result['status'],'incomplete')
        self.assertFalse(result['real_execution'])
        self.assertNotIn('initial',self.engine.state['projects'][self.pid]['_proof'])

    def test_missing_daemon_blocks_before_any_lab_command_or_http(self):
        self.transport.environment=lambda:{'status':'blocked','installed':True,'daemon':False,
            'compose':True,'linux':None,'summary':'TEST ONLY: daemon unavailable','records':[]}
        for name in ('start','observe','verify'):
            result=self.action(name)
            self.assertEqual(result['status'],'incomplete',result)
        self.assertEqual(self.transport.commands,[])
        self.assertEqual(self.transport.http_calls,[])
        self.assertEqual(self.engine.state['projects'][self.pid]['_proof'],{})

    def test_first_start_refuses_orphan_volume(self):
        self.transport.volume_serial=1
        self.assertEqual(self.action('start')['status'],'manual_review')
        self.assertFalse(self.transport.started)
        self.assertFalse(any('up' in command for command in self.transport.commands))

    def test_first_start_refuses_orphan_network(self):
        self.transport.orphan_network=True
        self.assertEqual(self.action('start')['status'],'manual_review')
        self.assertFalse(self.transport.started)

    def test_saving_and_restart_do_not_apply_new_db_host(self):
        self.action('start')
        self.save(compose=self.project['compose'].replace('DB_HOST: localhost','DB_HOST: db'))
        self.assertEqual(self.state()['projects'][self.pid]['validation']['status'],'stale')
        self.action('restart_api')
        self.assertEqual(self.transport.host,'localhost')
        self.assertNotEqual(self.action('check_ready')['status'],'passed')
        self.assertEqual(self.action('apply')['status'],'observed')
        self.assertEqual(self.action('check_ready')['status'],'passed')

    def test_wrong_project_container_is_rejected_before_http(self):
        self.action('start')
        original=self.transport.command
        def changed(args,**kwargs):
            result=original(args,**kwargs)
            if args[0]=='inspect':
                data=json.loads(result['stdout']);data[0]['Config']['Labels']['io.careergym.lab']='someone-else'
                result['stdout']=json.dumps(data)
            return result
        self.transport.command=changed
        self.assertEqual(self.action('observe')['status'],'manual_review')
        self.assertEqual(self.transport.http_calls,[])

    def test_wrong_volume_owner_is_rejected_before_reading_notes(self):
        self.ready_and_write()
        original=self.transport.volume
        def changed():
            data=original();data['Labels']['io.careergym.lab']='someone-else';return data
        self.transport.volume=changed
        before=len(self.transport.http_calls)
        self.assertEqual(self.action('check_api_persistence')['status'],'manual_review')
        self.assertEqual(len(self.transport.http_calls),before)

    def test_direct_sql_mismatch_cannot_be_replaced_by_http_success(self):
        self.ready_and_write()
        original=self.transport.command
        def changed(args,**kwargs):
            result=original(args,**kwargs)
            if args[0]=='compose' and 'exec' in args and 'WHERE id=' in args[-1]:
                result['stdout']=json.dumps({'id':'wrong-id','text':'wrong-value'})
            return result
        self.transport.command=changed
        result=self.action('write_note')
        self.assertEqual(result['status'],'failed')
        self.assertFalse(next(x for x in result['checks'] if x['name']=='直接SQL一致')['passed'])

    def test_only_ready_and_note_do_not_satisfy_complete_chain(self):
        self.ready_and_write()
        result=self.action('verify')
        self.assertEqual(result['status'],'failed')
        self.assertFalse(next(x for x in result['checks'] if x['name']=='初始故障观察')['passed'])

    def test_fresh_probe_is_distinct_and_keeps_original_attempt_note(self):
        self.complete_protocol_double_chain()
        original=copy.deepcopy(self.state()['projects'][self.pid]['attempt_note'])
        first=self.action('verify');second=self.action('verify')
        self.assertEqual(first['status'],'passed');self.assertEqual(second['status'],'passed')
        self.assertNotEqual(first['verification_probe']['id'],second['verification_probe']['id'])
        self.assertNotEqual(first['verification_probe']['text'],second['verification_probe']['text'])
        self.assertNotEqual(first['verification_probe']['id'],original['NoteId'])
        self.assertEqual(self.state()['projects'][self.pid]['attempt_note'],original)

    def test_external_replacement_cannot_pass_even_if_old_note_was_copied(self):
        self.complete_protocol_double_chain()
        self.transport.volume_serial+=1
        self.assertEqual(self.action('verify')['status'],'failed')

    def test_repeat_write_invalidates_later_persistence_evidence(self):
        self.complete_protocol_double_chain()
        old=copy.deepcopy(self.state()['projects'][self.pid]['attempt_note'])
        self.assertEqual(self.action('write_note')['status'],'passed')
        self.assertEqual(self.state()['projects'][self.pid]['attempt_note'],old)
        self.assertEqual(self.action('verify')['status'],'failed')

    def test_help_is_monotonic_and_save_cannot_clear_it(self):
        self.engine.help({'project_id':self.pid,'level':3})
        self.engine.help({'project_id':self.pid,'level':1})
        self.save(prediction='saved learner thought',help_level=0,answer_viewed=False)
        project=self.state()['projects'][self.pid]
        self.assertEqual(project['help_level'],3);self.assertTrue(project['answer_viewed'])

    def test_reopen_separates_history_from_current_environment(self):
        self.complete_protocol_double_chain()
        previous=self.state()['projects'][self.pid]['validation']
        self.engine.close()
        self.engine=DockerEngine(self.root,transport=self.transport)
        project=self.state()['projects'][self.pid]
        self.assertEqual(project['validation'],previous)
        self.assertEqual(project['environment']['status'],'unknown')

    def test_store_variant_requires_its_own_complete_chain(self):
        self.engine.help({'project_id':self.pid,'level':3})
        self.complete_protocol_double_chain()
        main_id=self.pid;main=copy.deepcopy(self.state()['projects'][main_id])
        self.project=self.engine.new_task({'expected_revision':self.state()['revision']})['project']
        self.pid=self.project['id']
        self.assertEqual((self.project['service'],self.project['port']),('store',18081))
        self.assertEqual(self.project['validation']['status'],'incomplete')
        self.transport=ProtocolDouble();self.engine.transport=self.transport
        self.complete_protocol_double_chain()
        updated=self.state()['projects'][self.pid]
        self.assertEqual(updated['help_level'],0);self.assertFalse(updated['answer_viewed'])
        self.assertNotEqual(updated['attempt_note']['NoteId'],main['attempt_note']['NoteId'])
        self.assertEqual(self.state()['projects'][main_id],main)

    def test_restoring_known_path_rejects_changed_manifest_identity(self):
        path=Path(self.project['path'])/'lab-manifest.json'
        manifest=json.loads(path.read_text());manifest['project_name']='foreign-project'
        path.write_text(json.dumps(manifest))
        with self.assertRaises(AppError):
            self.engine.prepare({'expected_revision':self.state()['revision'],'path':self.project['path']})
        self.assertEqual(json.loads(path.read_text())['project_name'],'foreign-project')

    def test_running_job_blocks_concurrent_save_and_second_action(self):
        entered=threading.Event();release=threading.Event();original=self.transport.environment
        def blocked():
            entered.set();release.wait(2);return original()
        self.transport.environment=blocked
        job=self.engine.action({'expected_revision':self.state()['revision'],'project_id':self.pid,'action':'start'})['job']
        self.assertTrue(entered.wait(1))
        try:
            with self.assertRaises(AppError):self.save(prediction='must not overwrite')
            with self.assertRaises(AppError):
                self.engine.action({'expected_revision':self.state()['revision'],'project_id':self.pid,'action':'start'})
            self.engine.help({'project_id':self.pid,'level':3})
        finally:release.set()
        deadline=time.monotonic()+2
        while self.engine.get_job(job['id'])['job']['status'] not in ('completed','failed') and time.monotonic()<deadline:
            time.sleep(.005)
        result=self.engine.get_job(job['id'])
        self.assertEqual(result['job']['status'],'completed')
        self.assertEqual(self.state()['projects'][self.pid]['prediction'],'')
        self.assertEqual(result['attempt']['help_level'],3)
        self.assertTrue(result['attempt']['answer_viewed'])


if __name__ == '__main__':
    unittest.main()
