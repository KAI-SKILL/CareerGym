"""Real TCP + independent SQL evidence, owned child process/schema only. Finite waits."""
import _bootstrap
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid
import httpx
from shift_api.db import connect, drop_owned_schema, EnvironmentBlocked
from shift_api.seed import initialize

class Smoke:
    def __init__(self, output):
        self.output = Path(output)
        root = Path.cwd().resolve()
        if not any(root / folder == self.output.resolve() or root / folder in self.output.resolve().parents
                   for folder in ('evidence','artifacts','runtime')):
            raise ValueError('report must be under evidence/, artifacts/ or runtime/')
        self.schema = 'careergym_shift_test_' + uuid.uuid4().hex
        self.run_dir = Path('runtime') / self.schema
        self.run_dir.mkdir(parents=True)
        self.report = {'status':'running','transport':'real TCP/HTTP','database':'PostgreSQL17',
                       'checks':[], 'snapshots':{}, 'overlap':[], 'schema_cleanup':'not_started'}
        self.process = None
        self.log = None
        self.original_schema = os.environ.get('B8_PG_SCHEMA')
        self.old_test_values = {key:os.environ.get(key) for key in
                               ('B8_TEST_GATE_DIR','B8_TEST_GATE_EVENTS','B8_TEST_FAULT_EVENT')}
        os.environ['B8_PG_SCHEMA'] = self.schema
        for key in self.old_test_values:os.environ.pop(key,None)
        self.save()
    def save(self):
        self.output.parent.mkdir(parents=True,exist_ok=True)
        self.output.write_text(json.dumps(self.report,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    def check(self, name, condition):
        if not condition:raise AssertionError(name)
        self.report['checks'].append({'name':name,'passed':True})
    def start(self, fault='', gate_events=None):
        self.stop()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        self.base = 'http://127.0.0.1:' + str(port)
        self.gate = self.run_dir / ('gate_' + uuid.uuid4().hex)
        self.gate.mkdir()
        env = dict(os.environ,B8_TEST_FAULT_EVENT=fault,B8_TEST_GATE_DIR=str(self.gate.resolve()),
                   B8_TEST_GATE_EVENTS=json.dumps(gate_events or []))
        self.log = (self.run_dir / ('server_' + uuid.uuid4().hex + '.log')).open('w',encoding='utf-8')
        self.process = subprocess.Popen([sys.executable,'tools/serve.py','--port',str(port)],
                                        env=env,stdout=self.log,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            if self.process.poll() is not None:raise RuntimeError('owned HTTP server failed to start')
            try:
                response=httpx.get(self.base+'/health',timeout=.5,trust_env=False)
                if response.status_code==200:return
            except httpx.HTTPError:pass
            time.sleep(.05)
        raise RuntimeError('owned HTTP server startup timed out')
    def stop(self):
        if self.process:
            if self.process.poll() is None:
                self.process.terminate()
                try:self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)
            self.process=None
        if self.log:self.log.close();self.log=None
    def request(self, method, path, actor='manager_a', body=None, extra=None):
        headers={'Authorization':'Bearer '+self.tokens[actor]} if actor else {}
        headers.update(extra or {})
        with httpx.Client(timeout=12,trust_env=False) as client:
            response=client.request(method,self.base+path,headers=headers,json=body)
        return response.status_code,response.json()
    def create(self,event,employee='employee-a1',shift='shift-a1',actor='manager_a',extra=None,**fields):
        return self.request('POST','/assignments',actor,
            dict(event_id=event,employee_id=employee,shift_id=shift,**fields),extra)
    def snapshot(self,name):
        with connect() as c:
            rows=c.execute('SELECT assignment_id,shift_id,employee_id,state,version FROM assignments ORDER BY assignment_id').fetchall()
            events=c.execute('SELECT source_system,event_id,principal_id,operation,assignment_id FROM event_receipts ORDER BY source_system,event_id').fetchall()
        self.report['snapshots'][name]={'assignments':rows,'event_receipts':events}
        return rows,events
    def persistence(self):
        code,row=self.create('persistence')
        self.check('HTTP creates one assignment',code==201 and row['state']=='active')
        self.main=row
        rows,events=self.snapshot('after_commit')
        self.check('independent SQL sees allocation and event',len(rows)==1 and len(events)==1 and rows[0]['assignment_id']==row['assignment_id']==events[0]['assignment_id'])
        # Simulate lost application acknowledgement by discarding a real 201 response.
        self.request('POST','/assignments',body={'shift_id':'shift-a2','employee_id':'employee-a2','event_id':'lost-ack'})
        code,recovered=self.create('lost-ack','employee-a2','shift-a2',extra={'X-Request-ID':'new-attempt'})
        code2,replay=self.create('lost-ack','employee-a2','shift-a2',extra={'X-Request-ID':'another-attempt'})
        self.check('discarded acknowledgement recovers identical business result',code==code2==201 and recovered==replay)
        self.start()
        status,read=self.request('GET','/assignments/'+row['assignment_id'])
        self.check('server restart retains exact assignment identity',status==200 and read==row)
        with connect() as c:
            n=c.execute("SELECT count(*) AS n FROM pg_stat_activity WHERE application_name='careergym_shift_api' AND pid<>pg_backend_pid()").fetchone()['n']
        self.check('request DB connections are closed',n==0)
    def rollback(self):
        before=self.snapshot('before_failed_create')
        self.start(fault='fault-create')
        code,_=self.create('fault-create','employee-a3','shift-a2')
        after=self.snapshot('after_failed_create')
        self.check('second-write SQL failure returns 503 and rolls back insert',code==503 and before==after)
        self.start(fault='fault-cancel')
        before=self.snapshot('before_failed_cancel')
        code,_=self.request('POST','/assignments/'+self.main['assignment_id']+'/cancel',body={'event_id':'fault-cancel','expected_version':1})
        after=self.snapshot('after_failed_cancel')
        self.check('second-write SQL failure also rolls back update',code==503 and before==after)
        self.start()
    def authorization(self):
        path='/assignments/'+self.main['assignment_id']
        for actor in ('manager_b','manager_other_site','employee_a2'):
            code,body=self.request('GET',path,actor)
            self.check('unauthorized read hidden for '+actor,code==404 and body=={'detail':'resource not found'})
        code,_=self.request('GET',path,'employee_a')
        self.check('employee reads own assignment',code==200)
        code,_=self.request('GET',path,None,extra={'X-Owner-ID':'manager_a'})
        self.check('owner header is not authentication',code==401)
        for actor in ('manager_b','manager_other_site'):
            code,_=self.create('persistence',actor=actor)
            self.check('foreign object replay blocked before receipt for '+actor,code==404)
        code,_=self.create('persistence',actor='manager_a2')
        self.check('same-source other principal cannot read event result',code==409)
        code,_=self.create('persistence',employee='employee-a2')
        self.check('same principal key different payload conflicts',code==409)
        code,_=self.create('site-mismatch','employee-a3','shift-a2',site_id='site-a2')
        self.check('existing but mismatched site is rejected',code==409)
        code,other=self.create('persistence','employee-a3','shift-a2','importer_a')
        self.check('different server-bound source can use same event number',code==201 and other['assignment_id']!=self.main['assignment_id'])
        with connect() as c:c.execute("DELETE FROM principal_sites WHERE principal_id='manager_a' AND site_id='site-a1'")
        code,_=self.create('persistence')
        self.check('current revoked grant blocks old receipt replay',code==404)
        with connect() as c:
            c.execute("INSERT INTO principal_sites VALUES ('manager_a','site-a1')")
            c.execute("UPDATE principals SET expires_at=now()-interval '1 second' WHERE principal_id='employee_a'")
        code,_=self.request('GET',path,'employee_a')
        self.check('expired token is rejected',code==401)
        code,_=self.request('POST',path+'/cancel','employee_a2',{'event_id':'forbidden','expected_version':1})
        self.check('employee cannot mutate allocations',code==403)
    def state_lifecycle(self):
        path='/assignments/'+self.main['assignment_id']
        body={'event_id':'cancel-main','expected_version':1}
        code,cancelled=self.request('POST',path+'/cancel',body=body)
        _,replay=self.request('POST',path+'/cancel',body=body)
        self.check('cancel and retry have stable ID/version',code==200 and cancelled==replay and cancelled['assignment_id']==self.main['assignment_id'] and cancelled['version']==2)
        code,restored=self.request('POST',path+'/restore',body={'event_id':'restore-main','expected_version':2})
        self.check('restore retains assignment identity',code==200 and restored['assignment_id']==self.main['assignment_id'] and restored['version']==3)
        code,_=self.request('POST',path+'/cancel',body={'event_id':'stale-main','expected_version':1})
        self.check('stale version does not modify state',code==409)
        for value in (True,1.0,'3'):
            code,_=self.request('POST',path+'/cancel',body={'event_id':'invalid-version','expected_version':value})
            self.check('strict version rejects '+type(value).__name__,code==422)
    def concurrent(self, label, events, requests, expected_codes):
        self.start(gate_events=events)
        timing=[]
        def call(index):
            began=time.monotonic()
            result=requests[index]()
            timing.append({'index':index,'started':began,'finished':time.monotonic(),'status':result[0]})
            return result
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(call,i) for i in range(2)]
            deadline=time.monotonic()+4
            while len(list(self.gate.glob('*.entered')))<2 and time.monotonic()<deadline:
                time.sleep(.01)
            entered=[float(p.read_text()) for p in self.gate.glob('*.entered')]
            (self.gate/'release').write_text('release',encoding='utf-8')
            results=[future.result(timeout=14) for future in futures]
        overlap=len(entered)==2 and max(t['started'] for t in timing)<min(t['finished'] for t in timing)
        self.check(label+' enters two live server requests before release',overlap)
        if expected_codes is not None:
            self.check(label+' returns expected status multiset',sorted(r[0] for r in results)==sorted(expected_codes))
        self.report['overlap'].append({'scenario':label,'server_entered':entered,'requests':timing,'released_after_both_entered':len(entered)==2})
        return results
    def concurrency(self):
        with connect() as c:
            with c.cursor() as cursor:
                cursor.executemany('INSERT INTO shifts VALUES (%s,%s,%s,%s)',[
                    ('race-different','site-a1',1,1),('race-same','site-a1',1,1),('race-restore','site-a1',1,1)])
        results=self.concurrent('different-events',['race-one','race-two'],[
            lambda:self.create('race-one','employee-a1','race-different'),
            lambda:self.create('race-two','employee-a2','race-different','manager_a2')],[201,409])
        results=self.concurrent('same-event',['race-same-event'],[
            lambda:self.create('race-same-event','employee-a1','race-same'),
            lambda:self.create('race-same-event','employee-a1','race-same')],[201,201])
        self.check('same-event concurrency replays identical result',results[0][1]==results[1][1])
        self.start()
        _,original=self.create('restore-setup','employee-a1','race-restore')
        _,cancelled=self.request('POST','/assignments/'+original['assignment_id']+'/cancel',body={'event_id':'restore-setup-cancel','expected_version':1})
        results=self.concurrent('restore-competes-with-create',['race-restore-event','race-new-event'],[
            lambda:self.request('POST','/assignments/'+original['assignment_id']+'/restore',body={'event_id':'race-restore-event','expected_version':2}),
            lambda:self.create('race-new-event','employee-a2','race-restore','manager_a2')],None)
        # Either operation may win: restore is 200, create is 201; the loser must be 409.
        self.check('restore/create exactly one succeeds',sorted([r[0]//100 for r in results])==[2,4] and any(r[0]==409 for r in results))
        if results[0][0]==200:self.check('winning restore keeps original ID',results[0][1]['assignment_id']==original['assignment_id'])
        with connect() as c:
            counts=c.execute('''SELECT s.shift_id,s.capacity,count(a.assignment_id) FILTER(WHERE a.state='active') AS active
                FROM shifts s LEFT JOIN assignments a USING(shift_id) WHERE s.shift_id LIKE 'race-%'
                GROUP BY s.shift_id,s.capacity ORDER BY s.shift_id''').fetchall()
            receipts=c.execute("SELECT count(*) AS n FROM event_receipts WHERE event_id='race-same-event'").fetchone()['n']
        self.check('all race shifts have exactly one active within capacity',len(counts)==3 and all(r['active']==1<=r['capacity'] for r in counts))
        self.check('concurrent same-event creates one receipt',receipts==1)
        self.report['capacity_counts']=counts
    def run(self, scenario):
        created=False
        try:
            self.tokens=initialize();created=True
            with connect() as c:self.report['postgres_version_num']=c.info.server_version
            self.start()
            self.persistence()
            if scenario in ('rollback','all'):self.rollback()
            if scenario in ('authorization','all'):self.authorization()
            if scenario in ('lifecycle','all'):self.state_lifecycle()
            if scenario in ('concurrency','all'):self.concurrency()
            self.snapshot('final')
            self.report['status']='passed'
        except Exception as error:
            self.report['status']='environment_blocked' if isinstance(error,EnvironmentBlocked) else 'failed'
            self.report['error_type']=type(error).__name__
            # Assertions are test labels; never serialize exception/connection credential payloads.
            if isinstance(error,AssertionError):self.report['failed_check']=str(error)
        finally:
            self.stop()
            try:
                if created:drop_owned_schema()
                self.report['schema_cleanup']='dropped_owned_schema' if created else 'not_created'
            except Exception:
                self.report['status']='failed';self.report['schema_cleanup']='failed_manual_inspection_required'
            if self.original_schema is None:os.environ.pop('B8_PG_SCHEMA',None)
            else:os.environ['B8_PG_SCHEMA']=self.original_schema
            for key,value in self.old_test_values.items():
                if value is None:os.environ.pop(key,None)
                else:os.environ[key]=value
            self.report['check_count']=len(self.report['checks']);self.save()
        print(json.dumps({'status':self.report['status'],'checks':self.report['check_count'],'report':str(self.output)}))
        return 0 if self.report['status']=='passed' else 2

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default='evidence/http-smoke.json')
    parser.add_argument('--scenario',choices=['persistence','rollback','authorization','lifecycle','concurrency','all'],default='all')
    args=parser.parse_args()
    raise SystemExit(Smoke(args.output).run(args.scenario))
