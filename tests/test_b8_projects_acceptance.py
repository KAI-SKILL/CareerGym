"""Independent B8 acceptance. Real subprocesses, PostgreSQL and CP-SAT are required.

These synthetic developer observations never establish learner mastery, Windows,
remote publication, hosted CI, or completion of the frozen 120-requirement plan.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ('shift-quality-lab', 'shift-allocation-pg', 'roster-optimizer')
FALSE_CLAIMS = ('learner_mastery', 'independent_change_verified', 'github_uploaded', 'github_ci_verified')


class B8ProjectAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='B8 独立审计 ')
        cls.work = Path(cls.temp.name)
        cls.projects = {}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_python(self, project, *args, expected=0, timeout=240, env=None):
        result = subprocess.run([sys.executable, *map(str, args)], cwd=project,
            text=True, encoding='utf-8', capture_output=True, timeout=timeout,
            env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8', **(env or {})})
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def cli(self, *args, expected=0):
        result = self.run_python(ROOT, ROOT / 'tools/portfolio.py', *args, expected=expected)
        value = json.loads(result.stdout)
        self.assertEqual(value['ok'], expected == 0, value)
        return value

    def guide(self, slug):
        return json.loads((ROOT / 'portfolio/templates' / slug / 'handbook.json').read_text(encoding='utf-8'))

    def build(self, slug):
        if slug in self.projects:
            return self.projects[slug]
        project = self.work / '从 starter 构建' / slug
        created = self.cli('create', slug, '--dest', project)
        self.assertTrue(created['provided'])
        self.assertFalse(created['learner_mastery'])
        self.cli('verify', '--project', project, expected=1)
        guide = self.guide(slug)
        for phase in guide['phases']:
            result = self.cli('apply', '--project', project, '--phase', phase['id'], '--replace-with-backup')
            self.assertFalse(result['phase_completed'])
            self.assertFalse(result['learner_mastery'])
        result = self.cli('verify', '--project', project)
        report = result['report']
        self.assertEqual(report['status'], 'passed')
        self.assertEqual([c['argv'] for c in report['commands']], guide['verification']['commands'])
        self.assertTrue(report['commands'])
        self.assertTrue(all(c['returncode'] == 0 and not c['timed_out'] for c in report['commands']))
        for flag in FALSE_CLAIMS:
            self.assertIs(report[flag], False)
        self.assertEqual(json.loads(Path(result['report_path']).read_text(encoding='utf-8')), report)
        self.cli('publish-check', '--project', project)
        export = self.work / '可交付导出' / slug
        exported = self.cli('export', '--project', project, '--dest', export)
        self.assertFalse(exported['github_uploaded'])
        self.assertFalse(exported['learner_mastery'])
        public = json.loads((export / 'docs/LOCAL_VERIFICATION.json').read_text(encoding='utf-8'))
        for flag in FALSE_CLAIMS:
            self.assertIs(public[flag], False)
        self.assertTrue(all('stdout' not in c and 'stderr' not in c for c in public['commands']))
        for excluded in ('.careergym', '.git', '.venv', 'runtime', 'artifacts', 'evidence'):
            self.assertFalse((export / excluded).exists())
        self.projects[slug] = project
        return project

    def probe(self, slug, code):
        return self.run_python(self.build(slug), '-c', textwrap.dedent(code))

    def test_01_frozen_source_and_honest_new_unit_mapping(self):
        import catalog
        from test_portfolio_acceptance import FROZEN
        for filename, expected in FROZEN.items():
            self.assertEqual(hashlib.sha256((ROOT / 'docs/full_plan' / filename).read_bytes()).hexdigest(), expected)
        data = catalog.build_catalog()
        self.assertEqual(data['counts'], {'domains': 24, 'stages': 47, 'requirements': 120, 'routes': 5, 'units': 13})
        units = {u['project_key']: u for u in data['units'] if u['course'] == 'projects'}
        mappings = {
            'shift-quality-lab': {'Q009','Q010','Q011','Q033','Q034','Q037'},
            'shift-allocation-pg': {'Q035','Q042','Q043','Q044','Q046'},
            'roster-optimizer': {'Q101','Q102','Q103'},
        }
        for slug in PROJECTS:
            self.assertIn(slug, units)
            self.assertEqual(set(units[slug]['source_requirement_ids']), mappings[slug])
            self.assertEqual(units[slug]['source_scope'], 'partial')
            self.assertFalse(units[slug]['full_scope_completed'])
            self.assertTrue(units[slug]['boundary'])
        for kind in ('domains', 'stages', 'requirements'):
            self.assertTrue(all(x['implementation']['full_scope_completed'] is False for x in data[kind]))

    def test_02_handbooks_map_every_file_and_preserve_independent_work(self):
        import portfolio_core
        for slug in PROJECTS:
            with self.subTest(project=slug):
                guide = self.guide(slug)
                self.assertGreaterEqual(len(guide['phases']), 12)
                for platform in ('posix', 'powershell'):
                    first = '\n'.join(guide['phases'][0]['commands'][platform]).replace('\\', '/')
                    self.assertIn('tools/portfolio.py create ' + slug, first)
                    self.assertTrue('cd ' in first or 'Set-Location ' in first)
                supplied = set()
                ids = set()
                for phase in guide['phases']:
                    self.assertNotIn(phase['id'], ids)
                    ids.add(phase['id'])
                    for key in ('title', 'why', 'working_directory', 'expected', 'troubleshooting', 'evidence', 'learn'):
                        self.assertTrue(phase[key], (slug, phase['id'], key))
                    for platform in ('posix', 'powershell'):
                        self.assertTrue(phase['commands'][platform])
                    supplied.update(phase['copy_files'])
                base = ROOT / 'portfolio/templates' / slug
                for rel in portfolio_core.reference_files(slug):
                    if rel not in supplied:
                        self.assertEqual((base / 'reference' / rel).read_bytes(), (base / 'starter' / rel).read_bytes())
                self.assertIs(guide['independent_change']['answer_provided'], False)
                self.assertTrue(guide['independent_change']['acceptance'])
                self.assertTrue(guide['cv']['must_not_claim'])

    def test_03_every_starter_all_phases_real_verify_publish_check_export(self):
        for slug in PROJECTS:
            with self.subTest(project=slug):
                self.build(slug)

    def test_04_quality_counterexamples_and_real_cli_atomic_publication(self):
        self.probe('shift-quality-lab', '''
            from copy import deepcopy
            from pathlib import Path
            import json, subprocess, sys, tempfile
            from shift_quality.domain import clean_records
            from shift_quality.report import build_report
            from shift_quality.planning import summarize_plan, change_status
            row = dict(shift_id='same', employee_id='e', site_id='s', minutes=17, status='completed')
            rows = [dict(row, status=''), row, dict(row, minutes=81), dict(row, shift_id='other', status='cancelled'), dict(row, shift_id='bad', status='unknown')]
            original = deepcopy(rows)
            report = build_report(rows)
            assert [r['shift_id'] for r in report['accepted']] == ['same', 'other']
            assert report['summary'] == dict(accepted_count=2,rejected_count=3,completed_count=1,cancelled_count=1,worked_minutes=17)
            assert rows == original and build_report(rows) == report
            assert clean_records([row])['accepted'] == [row]
            nested = {'shift_id':'x', 'notes': {'children': ['original']}}
            rejected = clean_records([nested])
            rejected['rejected'][0]['row']['notes']['children'].append('changed')
            assert nested['notes']['children'] == ['original']
            assert clean_records([nested])['rejected'][0]['row']['notes']['children'] == ['original']
            requirements = {'s': {'required_headcount':0,'capacity':1}}
            cancelled = [dict(assignment_id='a', shift_id='s',employee_id='e',status='cancelled')]
            restored = change_status(requirements,cancelled,'a','active')
            assert restored[0]['assignment_id']=='a' and cancelled[0]['status']=='cancelled'
            summary = summarize_plan(requirements,restored)
            assert summary['shifts']['s']['over_demand']==1 and summary['shifts']['s']['over_capacity']==0
            assert 'worked_minutes' not in summary
            with tempfile.TemporaryDirectory() as folder:
                source, output = Path(folder)/'outside.csv', Path(folder)/'result.json'
                source.write_text('shift_id,employee_id,site_id,minutes,status,notes\\nA,E,S,5,completed,"comma, with\\nnewline"\\nB,E,S,20,cancelled,ok\\n', encoding='utf-8-sig')
                original = source.read_bytes()
                command = [sys.executable,'-m','shift_quality','--input',str(source),'--output',str(output)]
                first = subprocess.run(command,capture_output=True,text=True)
                assert first.returncode==0,first.stderr
                assert json.loads(first.stdout)['summary']['worked_minutes']==5
                assert 'accepted=' in first.stderr
                saved = output.read_bytes()
                second = subprocess.run(command,capture_output=True,text=True)
                assert second.returncode!=0 and not second.stdout and second.stderr
                assert output.read_bytes()==saved and source.read_bytes()==original
                assert not list(Path(folder).glob('.report-*.tmp'))
                conflict = subprocess.run([sys.executable,'-m','shift_quality','--input',str(source),'--output',str(source),'--overwrite'],capture_output=True,text=True)
                assert conflict.returncode!=0 and source.read_bytes()==original
        ''')

    def test_05_independent_pytest_really_fails_for_bad_dedup_and_recovers(self):
        source = self.build('shift-quality-lab')
        project = self.work / 'external mutation pytest'
        shutil.copytree(source, project, ignore=shutil.ignore_patterns('.careergym', 'artifacts', 'runtime', 'evidence', '__pycache__'))
        test = project / 'tests/test_external_audit.py'
        test_path = test.relative_to(project).as_posix()
        test.write_text(textwrap.dedent('''
            from shift_quality.domain import clean_records
            def record(status='completed'):
                return dict(shift_id='same',employee_id='e',site_id='s',minutes=9,status=status)
            def test_invalid_then_valid():
                result=clean_records([record(''),record()])
                assert result['accepted']==[record()]
                assert len(result['rejected'])==1
            def test_fresh_call():
                assert clean_records([record()])==clean_records([record()])
                assert len(clean_records([record()])['accepted'])==1
            def test_real_fixture_nested_isolation(bundle_factory, tmp_path_factory):
                left,right=bundle_factory(),bundle_factory()
                left['review']['rejected'].append({'nested':['changed']})
                left['sites'][0]['rows'][0]['status']='changed'
                assert right['review']['rejected']==[]
                assert right['sites'][0]['rows'][0]['status']=='completed'
                first,second=tmp_path_factory.mktemp('audit'),tmp_path_factory.mktemp('audit')
                (first/'result.json').write_text('unfinished')
                assert first!=second and not (second/'result.json').exists()
        '''), encoding='utf-8')
        self.run_python(project, '-m', 'pytest', '-q', test_path)
        self.run_python(project, '-m', 'pytest', '-q', test_path, '--reverse-order')
        self.run_python(project, '-m', 'pytest', '-q', test_path+'::test_invalid_then_valid')
        domain = project / 'shift_quality/domain.py'
        good = domain.read_text(encoding='utf-8')
        needle = 'code = validation_code(row)'
        self.assertEqual(good.count(needle), 1)
        # Deliberate implementation defect: invalid records reserve their ID.
        domain.write_text(good.replace(needle, needle + '\n        if code is not None and isinstance(row, dict):\n            seen.add(row.get("shift_id"))'), encoding='utf-8')
        failed = self.run_python(project, '-m', 'pytest', '-q', test_path+'::test_invalid_then_valid', expected=1)
        self.assertIn('FAILED', failed.stdout)
        domain.write_text(good, encoding='utf-8')
        self.run_python(project, '-m', 'pytest', '-q', test_path)

    def test_06_optimizer_external_exhaustive_cost_and_checker_counterexamples(self):
        self.probe('roster-optimizer', '''
            from copy import deepcopy
            from itertools import product
            import json, os, subprocess, sys, tempfile, shutil, ortools
            from pathlib import Path
            from roster_optimizer.contract import ContractError, validate_problem
            from roster_optimizer.checker import verify
            from roster_optimizer.solvers import greedy, enumerate_micro, solve_cp_sat
            problem = {'schema_version':'roster-v1','enabled_rules':['qualification','availability','coverage','no_overlap','max_assignments'],
                'cost_unit':'synthetic_point','shift_types':['day'],'metadata':{'synthetic':True,'description':'independent audit'},
                'slots':[{'id':sid,'type':'day','start':f'2026-11-{day:02d}T09:00:00+00:00','end':f'2026-11-{day:02d}T10:00:00+00:00','coverage':1} for sid,day in [('flex',1),('only',2),('last',3)]],
                'employees':[{'id':'A','qualifications':['day'],'available_slots':['flex','only','last'],'max_assignments':1,'costs':{'flex':1,'only':4,'last':2}},
                             {'id':'B','qualifications':['day'],'available_slots':['flex','last'],'max_assignments':2,'costs':{'flex':3,'only':0,'last':5}}]}
            # Independent oracle: enumerates identifiers and arithmetic directly,
            # without importing solver candidate/eligibility/checker helpers.
            legal_costs=[]
            for sequence in product(('A','B'),repeat=3):
                if sequence[1]!='A' or sequence.count('A')>1 or sequence.count('B')>2: continue
                cost=sum(problem['employees'][0 if eid=='A' else 1]['costs'][slot['id']] for eid,slot in zip(sequence,problem['slots']))
                legal_costs.append(cost)
            assert min(legal_costs)==12
            solved=solve_cp_sat(problem)
            assert solved['status']=='optimal' and solved['cost']==12
            assert solved['execution']=='ortools.CpSolver.solve' and solved['solver_version']==ortools.__version__
            assert solved['raw_status']=='OPTIMAL' and solved['verification']['valid']
            assert enumerate_micro(problem)['cost']==min(legal_costs)
            assert greedy(problem)['status']=='partial'
            candidate={'assignments':[{'slot_id':'flex','employee_id':'B'},{'slot_id':'only','employee_id':'A'},{'slot_id':'last','employee_id':'B'}],'cost':12,'status':'nonsense'}
            assert verify(problem,candidate)['valid']
            variants=[]
            for row in ({'slot_id':'unknown','employee_id':'B'},{'slot_id':'flex','employee_id':'missing'}):
                bad=deepcopy(candidate);bad['assignments'][0]=row;variants.append(bad)
            bad=deepcopy(candidate);bad['assignments'].append(bad['assignments'][0]);variants.append(bad)
            bad=deepcopy(candidate);bad['cost']=0;variants.append(bad)
            bad=deepcopy(candidate);bad['assignments'][0]['employee_id']='A';bad['cost']=10;variants.append(bad)
            for bad in variants:
                bad['status']='optimal';assert not verify(problem,bad)['valid']
            for rule in ('qualification','availability','no_overlap','max_assignments'):
                constrained=deepcopy(problem)
                if rule=='qualification':constrained['employees'][1]['qualifications']=[]
                elif rule=='availability':constrained['employees'][1]['available_slots']=['last']
                elif rule=='max_assignments':constrained['employees'][1]['max_assignments']=1
                else:
                    constrained['slots'][2]['start']=constrained['slots'][0]['start']
                    constrained['slots'][2]['end']=constrained['slots'][0]['end']
                checked=verify(constrained,candidate)
                assert not checked['valid'] and rule in {x['rule'] for x in checked['violations']}
            for change in ('unknown_version','unknown_rule','duplicate_slot'):
                bad=deepcopy(problem)
                if change=='unknown_version':bad['schema_version']='roster-v999'
                elif change=='unknown_rule':bad['enabled_rules'].append('fairness')
                else:bad['slots'].append(deepcopy(bad['slots'][0]))
                try:validate_problem(bad)
                except ContractError:pass
                else:raise AssertionError(change+' silently accepted')
            empty=deepcopy(problem);empty['slots']=[];empty['employees']=[]
            for method in (enumerate_micro,solve_cp_sat):
                result=method(empty);assert result['status']=='optimal' and result['cost']==0 and result['assignments']==[]
            budget=solve_cp_sat(problem,time_limit=0)
            assert budget['status']=='unknown' and not budget['candidate_available']
            large=deepcopy(problem)
            large['slots']=[dict(problem['slots'][0],id='s'+str(i),start=f'2026-11-{i+1:02d}T09:00:00+00:00',end=f'2026-11-{i+1:02d}T10:00:00+00:00') for i in range(17)]
            for e in large['employees']:
                e['available_slots']=[s['id'] for s in large['slots']];e['max_assignments']=17;e['costs']={s['id']:1 for s in large['slots']}
            assert enumerate_micro(large)['status']=='not_solved'
            impossible=deepcopy(problem)
            for e in impossible['employees']:e['available_slots']=[]
            assert enumerate_micro(impossible)['status']=='infeasible'
            # Two distinct equal-cost complete assignments must both be accepted.
            equal=deepcopy(problem);equal['slots']=equal['slots'][:1]
            for e in equal['employees']:e['available_slots']=['flex'];e['costs']={'flex':7}
            for eid in ('A','B'):
                assert verify(equal,{'assignments':[{'slot_id':'flex','employee_id':eid}],'cost':7})['valid']
            # Outputs may live in artifacts, but an input can live there too.
            # Every CLI must preserve its input bytes, including hard-link aliases.
            Path('artifacts').mkdir(exist_ok=True)
            folder=Path(tempfile.mkdtemp(prefix='audit-input-',dir='artifacts'))
            input_path=folder/'problem.json';input_path.write_text(json.dumps(problem),encoding='utf-8')
            solution=folder/'solution.json';solution.write_text(json.dumps(candidate),encoding='utf-8')
            original=input_path.read_bytes();saved_solution=solution.read_bytes()
            commands=[['solve','--input',str(input_path),'--method','enumerate','--output',str(input_path)],
                ['verify','--input',str(input_path),'--solution',str(solution),'--output',str(input_path)],
                ['verify','--input',str(input_path),'--solution',str(solution),'--output',str(solution)]]
            alias=folder/'input-alias.json';os.link(input_path,alias)
            commands.append(['solve','--input',str(input_path),'--method','enumerate','--output',str(alias)])
            for command in commands:
                result=subprocess.run([sys.executable,'-m','roster_optimizer',*command],capture_output=True,text=True)
                assert result.returncode==2 and result.stderr and 'Traceback' not in result.stderr,(command,result.returncode,result.stderr)
                assert input_path.read_bytes()==original and solution.read_bytes()==saved_solution
            shutil.rmtree(folder)
        ''')

    def test_07_real_postgres_tcp_concurrency_authorization_and_transaction_rollback(self):
        self.probe('shift-allocation-pg', '''
            import concurrent.futures, json, os, socket, subprocess, sys, tempfile, time, uuid
            from http.client import HTTPConnection, HTTPException
            from pathlib import Path
            import psycopg
            from psycopg import sql
            from psycopg.conninfo import make_conninfo
            from shift_api.seed import initialize
            from shift_api.db import connect, drop_owned_schema
            assert os.environ.get('B8_PG_DSN'), 'Real PostgreSQL is required, not a skipped integration test'
            schema='careergym_shift_test_audit_'+uuid.uuid4().hex[:16]
            os.environ['B8_PG_SCHEMA']=schema
            tokens=initialize()
            process=None
            appname='audit_'+uuid.uuid4().hex[:16]
            folder=tempfile.TemporaryDirectory()
            log=open(Path(folder.name)/'server.log','w+',encoding='utf-8')
            server_env={**os.environ,'B8_PG_DSN':make_conninfo(os.environ['B8_PG_DSN'],application_name=appname)}
            # The audit does not activate the provider's gate or fault hooks.
            server_env.pop('B8_TEST_GATE_DIR',None);server_env.pop('B8_TEST_GATE_EVENTS',None);server_env.pop('B8_TEST_FAULT_EVENT',None)
            with socket.socket() as bound:
                bound.bind(('127.0.0.1',0));port=bound.getsockname()[1]
            def http(method,path,actor='manager_a',body=None):
                connection=HTTPConnection('127.0.0.1',port,timeout=12)
                try:
                    connection.request(method,path,json.dumps(body) if body is not None else None,
                        {'Content-Type':'application/json','Authorization':'Bearer '+tokens[actor]})
                    response=connection.getresponse()
                    return response.status,json.loads(response.read())
                finally:connection.close()
            def start():
                process=subprocess.Popen([sys.executable,'-m','uvicorn','shift_api.app:app','--host','127.0.0.1','--port',str(port),'--log-level','error'],env=server_env,stdout=log,stderr=log)
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    if process.poll() is not None:raise AssertionError('real TCP server failed startup')
                    try:
                        if http('GET','/health')[0]==200:return process
                    except (OSError,HTTPException):pass
                    time.sleep(.03)
                process.terminate();process.wait(timeout=5)
                raise AssertionError('TCP health timeout')
            def create(shift,employee,event,actor='manager_a',**extra):
                return http('POST','/assignments',actor,dict(shift_id=shift,employee_id=employee,event_id=event,**extra))
            def state(aid,operation,event,version,actor='manager_a'):
                return http('POST','/assignments/'+aid+'/'+operation,actor,dict(event_id=event,expected_version=version))
            def scalar(query,params=()):
                with connect() as connection:return next(iter(connection.execute(query,params).fetchone().values()))
            def simultaneous(shift,requests):
                # External third connection holds the real row lock. Both TCP
                # requests must reach separate PG backends waiting on that lock.
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    with connect() as held:
                        held.execute('SELECT 1 FROM shifts WHERE shift_id=%s FOR UPDATE',(shift,))
                        futures=[pool.submit(fn) for fn in requests]
                        deadline=time.monotonic()+2.2
                        observed=False
                        while time.monotonic()<deadline:
                            with connect() as observer:
                                count=observer.execute("SELECT count(DISTINCT a.pid) AS n FROM pg_stat_activity a WHERE a.state='active' AND a.wait_event_type='Lock' AND EXISTS (SELECT 1 FROM pg_locks l WHERE l.pid=a.pid AND l.relation=%s::regclass)",(schema+'.shifts',)).fetchone()['n']
                            if count==2:observed=True;break
                            time.sleep(.02)
                        assert observed, ('Two independent PG backend lock waiters were not observed', [f.result() if f.done() else 'pending' for f in futures], count)
                    return [f.result(timeout=12) for f in futures]
            try:
                assert 170000<=int(scalar('SHOW server_version_num'))<180000
                process=start()
                assert create('shift-a1','employee-a1','mismatch',site_id='site-a2')[0]==409
                assert create('shift-a1','employee-a1','spoof',owner_id='manager_a')[0]==422
                results=simultaneous('shift-a1',[
                    lambda:create('shift-a1','employee-a1','race-one'),
                    lambda:create('shift-a1','employee-a2','race-two','manager_a2')])
                assert sorted(status for status,_ in results)==[201,409],results
                winner=next(body for status,body in results if status==201)
                assert scalar("SELECT count(*) FROM assignments WHERE shift_id='shift-a1' AND state='active'")==1
                # Demand one / capacity two: two valid active assignments are allowed.
                results=simultaneous('shift-a2',[
                    lambda:create('shift-a2','employee-a1','same-key'),
                    lambda:create('shift-a2','employee-a1','same-key')])
                assert [s for s,_ in results]==[201,201] and results[0][1]==results[1][1]
                saved=results[0][1];aid=saved['assignment_id']
                assert create('shift-a2','employee-a2','same-key')[0]==409
                assert create('shift-a2','employee-a2','second-seat')[0]==201
                assert create('shift-a2','employee-a3','third-seat')[0]==409
                assert scalar("SELECT count(*) FROM assignments WHERE shift_id='shift-a2' AND state='active'")==2
                assert scalar("SELECT count(*) FROM event_receipts WHERE source_system='a-console' AND event_id='same-key'")==1
                assert http('GET','/assignments/'+aid,'employee_a')[0]==200
                for actor in ('employee_a2','manager_other_site','manager_b'):
                    assert http('GET','/assignments/'+aid,actor)[0]==404
                    assert create('shift-a2','employee-a1','same-key',actor)[0] in (403,404)
                assert create('shift-a2','employee-a1','same-key','manager_a2')[0]==409
                # Current grants must be rechecked even when the old receipt exists.
                with connect() as connection:
                    connection.execute("DELETE FROM principal_sites WHERE principal_id='manager_a' AND site_id='site-a1'")
                assert create('shift-a2','employee-a1','same-key')[0]==404
                with connect() as connection:
                    connection.execute("INSERT INTO principal_sites VALUES ('manager_a','site-a1')")
                assert create('shift-a2','employee-a1','same-key')==(201,saved)
                # Same event ID with a different trusted source remains a separate event.
                cancel=state(aid,'cancel','same-key',1,'importer_a')
                assert cancel[0]==200 and cancel[1]['assignment_id']==aid and cancel[1]['version']==2
                assert state(aid,'cancel','same-key',1,'importer_a')==cancel
                assert create('shift-a2','employee-a3','fill-cancelled-seat')[0]==201
                assert state(aid,'restore','restore-full',2)[0]==409
                assert scalar('SELECT state FROM assignments WHERE assignment_id=%s',(aid,))=='cancelled'
                # Restore writers compete under the same protection as creates.
                with connect() as connection:
                    active=connection.execute("SELECT assignment_id,version FROM assignments WHERE shift_id='shift-a2' AND state='active'").fetchall()
                for item in active:
                    assert state(item['assignment_id'],'cancel','clear-'+item['assignment_id'],item['version'])[0]==200
                with connect() as connection:
                    connection.execute("UPDATE shifts SET capacity=1 WHERE shift_id='shift-a2'")
                restored=simultaneous('shift-a2',[
                    lambda:state(aid,'restore','restore-race-one',2),
                    lambda:state(active[0]['assignment_id'],'restore','restore-race-two',2)])
                assert sorted(s for s,_ in restored)==[200,409],restored
                assert scalar("SELECT count(*) FROM assignments WHERE shift_id='shift-a2' AND state='active'")==1
                # Independently injected DB constraint failure on the SECOND write.
                # A real trigger rejects receipt insert, after UPDATE already ran.
                with connect() as connection:
                    connection.execute("CREATE FUNCTION audit_receipt_failure() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.event_id='audit-fault' THEN RAISE EXCEPTION 'synthetic receipt failure'; END IF; RETURN NEW; END $$")
                    connection.execute('CREATE TRIGGER audit_fail BEFORE INSERT ON event_receipts FOR EACH ROW EXECUTE FUNCTION audit_receipt_failure()')
                before=scalar('SELECT count(*) FROM event_receipts')
                failed=state(winner['assignment_id'],'cancel','audit-fault',1)
                assert failed[0]==503,failed
                assert scalar('SELECT state FROM assignments WHERE assignment_id=%s',(winner['assignment_id'],))=='active'
                assert scalar('SELECT version FROM assignments WHERE assignment_id=%s',(winner['assignment_id'],))==1
                assert scalar('SELECT count(*) FROM event_receipts')==before
                failed_create=create('shift-other-site','employee-a4','audit-fault','manager_other_site')
                assert failed_create[0]==503
                assert scalar("SELECT count(*) FROM assignments WHERE shift_id='shift-other-site'")==0
                assert scalar('SELECT count(*) FROM event_receipts')==before
                with connect() as connection:
                    connection.execute('DROP TRIGGER audit_fail ON event_receipts')
                    connection.execute('DROP FUNCTION audit_receipt_failure()')
                # Demand zero is not capacity zero.
                zero=create('shift-other-site','employee-a4','zero-demand','manager_other_site')
                assert zero[0]==201,zero
                # Separate server process restarted against the same PG state.
                process.terminate();process.wait(timeout=8);process=start()
                assert http('GET','/assignments/'+aid)[1]['assignment_id']==aid
                assert create('shift-a2','employee-a1','same-key')==(201,saved)
                assert 'token' not in json.dumps(saved).lower() and 'hash' not in json.dumps(saved).lower()
            finally:
                if process is not None and process.poll() is None:
                    process.terminate();process.wait(timeout=8)
                log.close();folder.cleanup()
                assert os.environ['B8_PG_SCHEMA']==schema and schema.startswith('careergym_shift_test_audit_')
                drop_owned_schema()
        ''')
