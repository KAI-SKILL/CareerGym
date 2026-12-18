"""Independent portfolio acceptance, through real CLI / HTTP / saved artifacts.

These are synthetic developer checks on the executing OS, never learner activity
or evidence that Windows, a remote GitHub repository, or hosted CI was exercised.
"""
from __future__ import annotations
import csv
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ('ops-data-pipeline', 'support-ticket-api', 'delivery-risk-ml')
CATALOG_PROJECTS = PROJECTS + ('shift-quality-lab', 'shift-allocation-pg', 'roster-optimizer')
FROZEN = {
    'capability_domains_detail.md': '4148251f04e6153277ec2bbe956e0aca008866bbe4b78a250cfc7ec327b54723',
    'capability_map.json': '9fdbaceb0eb379b3257b066b9376bcb1fffbbf7f6fe9dcf2929fcf2f4c991bd1',
    'coverage_120_detail.md': '700d0b604325684c11cce864552ff158381bf182fd4527b6dc285ae1a0de17db',
    'creation_execution_plan.md': 'c4f88555b1aeba59b5e7eb55ca02582dcb04ac26f666852da8d4deb7b697a28f',
    'docker_pilot.md': '1cf572be1e8aed90ca5a768fe8af4b1eb2e0ade8862cd7c897263052392a4f45',
    'planning_validation.json': 'aa83f436f04c615cff197cc46c92dc2c755d271333b696daa8afe511e0f85c1a',
    'sql_pilot.md': 'd3582a44122ca6d9b374265eaffa294e878f0af9939281da1e39d46d673407bf',
}


def exchange(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    headers = {'Content-Type': 'application/json', **(headers or {})}
    try:
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        return response.status, json.loads(response.read()), dict(response.getheaders())
    finally:
        conn.close()


class PortfolioAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='CareerGym 中文 解压 ')
        cls.work = Path(cls.temp.name)
        cls.projects = {}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def cli(self, *args, expected=0):
        run = subprocess.run([sys.executable, str(ROOT / 'tools/portfolio.py'), *map(str, args)],
            cwd=ROOT, text=True, encoding='utf-8', capture_output=True, timeout=240)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        try:
            result = json.loads(run.stdout)
        except ValueError:
            self.fail('Portfolio CLI stdout must be one JSON value: ' + run.stdout + run.stderr)
        self.assertEqual(result['ok'], expected == 0, result)
        if expected:
            self.assertTrue(result['error']['message'])
        return result

    def command(self, project, args, expected=0):
        run = subprocess.run([sys.executable, *map(str, args)], cwd=project,
            text=True, encoding='utf-8', capture_output=True, timeout=120,
            env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'})
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return run

    def guide(self, project_id):
        return json.loads((ROOT / 'portfolio/templates' / project_id / 'handbook.json').read_text(encoding='utf-8'))

    def build(self, project_id):
        if project_id in self.projects:
            return self.projects[project_id]
        project = self.work / '项目 文件夹' / project_id
        created = self.cli('create', project_id, '--dest', project)
        self.assertTrue(created['provided'])
        self.assertFalse(created['learner_mastery'])
        # An untouched starter is incomplete, not a passed provider or learner project.
        self.cli('verify', '--project', project, expected=1)
        guide = self.guide(project_id)
        for phase in guide['phases']:
            applied = self.cli('apply', '--project', project, '--phase', phase['id'], '--replace-with-backup')
            self.assertFalse(applied['learner_mastery'])
            self.assertFalse(applied['phase_completed'])
        verified = self.cli('verify', '--project', project)
        report = verified['report']
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(len(report['commands']), len(guide['verification']['commands']))
        self.assertTrue(all(c['returncode'] == 0 and not c['timed_out'] for c in report['commands']))
        self.assertEqual([c['argv'] for c in report['commands']], guide['verification']['commands'])
        for field in ('learner_mastery', 'independent_change_verified', 'github_uploaded', 'github_ci_verified'):
            self.assertIs(report[field], False)
        saved = json.loads(Path(verified['report_path']).read_text(encoding='utf-8'))
        self.assertEqual(saved, report)
        self.projects[project_id] = project
        return project

    def test_01_frozen_scope_and_only_partial_mappings(self):
        import catalog
        for name, expected in FROZEN.items():
            actual = hashlib.sha256((ROOT / 'docs/full_plan' / name).read_bytes()).hexdigest()
            self.assertEqual(actual, expected, name)
        data = catalog.build_catalog()
        self.assertEqual(data['counts'], {'domains': 24, 'stages': 47, 'requirements': 120, 'routes': 5, 'units': 13})
        units = {u['project_key']: u for u in data['units'] if u['course'] == 'projects'}
        self.assertEqual(set(units), set(CATALOG_PROJECTS))
        expected = {
            'ops-data-pipeline': {'Q030', 'Q063', 'Q065', 'Q066', 'Q067'},
            'support-ticket-api': {'Q041', 'Q043', 'Q094'},
            'delivery-risk-ml': {'Q071', 'Q073', 'Q074', 'Q075', 'Q076'},
        }
        for project in PROJECTS:
            unit = units[project]
            self.assertEqual(set(unit['source_requirement_ids']), expected[project])
            self.assertEqual(unit['source_scope'], 'partial')
            self.assertIs(unit['full_scope_completed'], False)
        for category in ('domains', 'stages', 'requirements'):
            self.assertTrue(all(item['implementation']['full_scope_completed'] is False for item in data[category]))

    def test_02_handbooks_have_safe_complete_file_coverage_and_concrete_steps(self):
        import portfolio_core
        for project_id in PROJECTS:
            with self.subTest(project=project_id):
                guide = self.guide(project_id)
                self.assertEqual(guide['schema_version'], 1)
                self.assertEqual(guide['id'], project_id)
                self.assertGreaterEqual(len(guide['phases']), 5)
                covered = set()
                seen = set()
                for phase in guide['phases']:
                    self.assertNotIn(phase['id'], seen)
                    seen.add(phase['id'])
                    for field in ('title', 'why', 'working_directory', 'expected', 'troubleshooting', 'evidence', 'learn'):
                        self.assertTrue(phase[field], (project_id, phase['id'], field))
                    for platform in ('powershell', 'posix'):
                        self.assertTrue(phase['commands'][platform])
                        self.assertTrue(all(isinstance(c, str) and c.strip() for c in phase['commands'][platform]))
                    for rel in phase['copy_files']:
                        path = PurePosixPath(rel)
                        self.assertFalse(path.is_absolute())
                        self.assertNotIn('..', path.parts)
                        self.assertNotIn('\\', rel)
                        self.assertNotIn(':', rel)
                        self.assertTrue((ROOT / 'portfolio/templates' / project_id / 'reference' / rel).is_file(), rel)
                        covered.add(rel)
                starter = ROOT / 'portfolio/templates' / project_id / 'starter'
                same_starter = {rel for rel in portfolio_core.reference_files(project_id)
                    if (starter / rel).is_file() and (starter / rel).read_bytes() ==
                    (ROOT / 'portfolio/templates' / project_id / 'reference' / rel).read_bytes()}
                self.assertEqual(set(portfolio_core.reference_files(project_id)) - covered - same_starter, set())
                self.assertIs(guide['independent_change']['answer_provided'], False)
                self.assertTrue(guide['independent_change']['acceptance'])
                self.assertTrue(guide['cv']['must_not_claim'])
                self.assertTrue(guide['verification']['commands'])

    def test_03_all_starters_build_verify_and_export_with_honest_evidence(self):
        for project_id in PROJECTS:
            with self.subTest(project=project_id):
                project = self.build(project_id)
                dest = self.work / '交付 文件夹' / project_id
                exported = self.cli('export', '--project', project, '--dest', dest)
                self.assertFalse(exported['github_uploaded'])
                self.assertFalse(exported['learner_mastery'])
                self.assertTrue((dest / 'README.md').is_file())
                self.assertFalse((dest / '.careergym').exists())
                self.assertFalse((dest / '.git').exists())
                for omitted in ('.venv', 'runtime', 'artifacts', 'evidence', '__pycache__'):
                    self.assertFalse((dest / omitted).exists())
                public = json.loads((dest / 'docs/LOCAL_VERIFICATION.json').read_text(encoding='utf-8'))
                self.assertEqual(public['status'], 'passed')
                for field in ('learner_mastery', 'independent_change_verified', 'github_uploaded', 'github_ci_verified'):
                    self.assertIs(public[field], False)
                self.assertTrue(all('stdout' not in c and 'stderr' not in c for c in public['commands']))

    def test_04_cli_errors_no_overwrite_and_backup_restore_user_file(self):
        self.cli('not-a-command', expected=1)
        self.cli('create', 'ops-data-pipeline', expected=1)
        self.assertEqual(self.cli('guide', 'ops-data-pipeline')['guide'], self.guide('ops-data-pipeline'))
        encoded_dest = self.work / '中文重定向 编码测试'
        encoded = subprocess.run([sys.executable, str(ROOT / 'tools/portfolio.py'), 'create',
            'ops-data-pipeline', '--dest', str(encoded_dest)], cwd=ROOT, capture_output=True,
            text=True, encoding='ascii', timeout=30, env={**os.environ, 'PYTHONIOENCODING': 'ascii'})
        self.assertEqual(encoded.returncode, 0, encoded.stdout + encoded.stderr)
        self.assertEqual(json.loads(encoded.stdout)['project_dir'], str(encoded_dest))
        destination = self.work / 'overwrite protection'
        destination.mkdir()
        sentinel = destination / 'user.txt'
        sentinel.write_text('keep this existing project', encoding='utf-8')
        self.cli('create', 'ops-data-pipeline', '--dest', destination, expected=1)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'keep this existing project')
        destination = self.work / 'backup protection'
        self.cli('create', 'ops-data-pipeline', '--dest', destination)
        phase = next(p for p in self.guide('ops-data-pipeline')['phases'] if len(p['copy_files']) >= 2)
        target = destination / phase['copy_files'][-1]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('independent learner draft\n', encoding='utf-8')
        before = {p.relative_to(destination).as_posix(): p.read_bytes() for p in destination.rglob('*') if p.is_file()}
        self.cli('apply', '--project', destination, '--phase', phase['id'], expected=1)
        after = {p.relative_to(destination).as_posix(): p.read_bytes() for p in destination.rglob('*') if p.is_file()}
        self.assertEqual(before, after, 'Preflight failure must not copy earlier files or change metadata')
        applied = self.cli('apply', '--project', destination, '--phase', phase['id'], '--replace-with-backup')
        backup = Path(applied['backup_directory']) / phase['copy_files'][-1]
        self.assertEqual(backup.read_text(encoding='utf-8'), 'independent learner draft\n')
        self.assertNotEqual(target.read_text(encoding='utf-8'), backup.read_text(encoding='utf-8'))
        meta = destination / '.careergym/project.json'
        valid_meta = json.loads(meta.read_text(encoding='utf-8'))
        malformed = [[], {k: v for k, v in valid_meta.items() if k != 'supplied_hashes'},
                     {**valid_meta, 'materials_applied': 'not a list'},
                     {**valid_meta, 'history': {}}, {**valid_meta, 'schema_version': True}]
        for broken in malformed:
            meta.write_text(json.dumps(broken), encoding='utf-8')
            before = {p.relative_to(destination).as_posix(): p.read_bytes() for p in destination.rglob('*') if p.is_file()}
            self.cli('apply', '--project', destination, '--phase', phase['id'], expected=1)
            self.assertEqual(before, {p.relative_to(destination).as_posix(): p.read_bytes() for p in destination.rglob('*') if p.is_file()})
        meta.write_text(json.dumps(valid_meta), encoding='utf-8')

    def test_05_stale_sources_secret_location_and_failed_commands_cannot_export(self):
        project = self.build('ops-data-pipeline')
        original = (project / 'README.md').read_bytes()
        try:
            (project / 'README.md').write_bytes(original + b'\nIndependent source edit\n')
            failed = self.cli('export', '--project', project, '--dest', self.work / 'must not export', expected=1)
            self.assertFalse(failed['check']['verification_current'])
            self.assertFalse((self.work / 'must not export').exists())
        finally:
            (project / 'README.md').write_bytes(original)
        secret = 'ghp_' + 'A' * 36  # Synthetic detector fixture, never an actual credential.
        private = project / 'accidental.txt'
        try:
            private.write_text(secret, encoding='utf-8')
            blocked = self.cli('publish-check', '--project', project, expected=1)
            self.assertNotIn(secret, json.dumps(blocked))
            self.assertTrue(any(f['path'] == 'accidental.txt' and f['line'] == 1 for f in blocked['findings']))
        finally:
            private.unlink()
        copied = self.work / 'failed verification'
        shutil.copytree(project, copied, ignore=shutil.ignore_patterns('.careergym', '__pycache__', 'runtime', 'artifacts', 'evidence'))
        shutil.copytree(project / '.careergym', copied / '.careergym')
        (copied / 'tests/test_independent_failure.py').write_text(
            'import unittest\nclass DeliberateFailure(unittest.TestCase):\n def test_expected_failure(self): self.fail("synthetic regression")\n', encoding='utf-8')
        result = self.cli('verify', '--project', copied, expected=1)
        self.assertEqual(result['report']['status'], 'failed')
        self.assertNotEqual(result['report']['commands'][0]['returncode'], 0)
        self.assertFalse(result['report']['learner_mastery'])
        self.cli('export', '--project', copied, '--dest', self.work / 'failed must not export', expected=1)

    def test_06_data_duplicate_conflict_late_revision_and_reject_are_real_transactions(self):
        project = self.build('ops-data-pipeline')
        area = self.work / 'data independent cases'
        area.mkdir()
        db = area / 'orders.sqlite3'
        customers = area / 'customers.csv'
        customers.write_text('customer_id,name,region\nC1,One,North\nC2,Two,South\n', encoding='utf-8')
        self.command(project, ['-m', 'ops_pipeline', 'init', '--db', db, '--customers', customers])
        header = 'order_id,revision,customer_id,order_date,status,amount_cents\n'
        def ingest(name, rows, expected=0):
            source = area / name
            source.write_text(header + rows, encoding='utf-8')
            return self.command(project, ['-m', 'ops_pipeline', 'ingest', '--db', db, '--input', source], expected)
        rows = 'A,1,C1,2026-01-01,paid,100\nB,1,C1,2026-01-01,paid,200\nR,1,MISSING,2026-01-01,paid,900\n'
        ingest('initial.csv', rows)
        ingest('renamed identical.csv', rows)
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM ingestion_runs').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM quarantine').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT SUM(amount_cents) FROM orders').fetchone()[0], 300)
        failed = ingest('conflict.csv', 'NEW,1,C2,2026-01-02,paid,500\nA,1,C1,2026-01-01,paid,999\n', 2)
        self.assertIn('VersionConflict', failed.stderr)
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM ingestion_runs').fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM order_versions WHERE order_id='NEW'").fetchone()[0], 0)
        ingest('new version.csv', 'A,3,C1,2026-01-01,paid,150\n')
        ingest('late old version.csv', 'A,2,C1,2026-01-01,paid,130\n')
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT revision,amount_cents FROM orders WHERE order_id='A'").fetchone(), (3, 150))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM order_versions WHERE order_id='A'").fetchone()[0], 3)
            self.assertEqual(conn.execute('SELECT SUM(amount_cents) FROM orders').fetchone()[0], 350)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.command(project, ['-m', 'ops_pipeline', 'verify', '--db', db])

    def test_07_api_actual_http_priority_conflict_concurrency_restart(self):
        project = self.build('support-ticket-api')
        db = self.work / 'independent ticket.sqlite3'
        def start():
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            proc = subprocess.Popen([sys.executable, '-m', 'ticket_api', '--db', str(db), '--port', str(port)],
                cwd=project, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(stop, proc)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    self.fail('Actual API process exited before readiness')
                try:
                    if exchange(port, 'GET', '/health')[0] == 200:
                        return proc, port
                except OSError:
                    pass
                time.sleep(.03)
            self.fail('Actual API process did not become ready')
        def stop(proc):
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait(timeout=5)
        proc, port = start()
        body = {'title': 'Independent incident', 'affected': 18, 'downtime': True,
                'critical_service': True, 'service_state': 'maintenance', 'maintenance_approved': True}
        headers = {'Idempotency-Key': 'independent-create-01'}
        for value in (True, 1.0, '18', None):
            self.assertEqual(exchange(port, 'POST', '/tickets', {**body, 'affected': value}, headers)[0], 422)
        status, first, _ = exchange(port, 'POST', '/tickets', body, headers)
        self.assertEqual(status, 201)
        self.assertEqual(first['priority'], 'urgent')
        self.assertEqual(exchange(port, 'POST', '/tickets', body, headers)[:2], (200, first))
        self.assertEqual(exchange(port, 'POST', '/tickets', {**body, 'title': 'Different'}, headers)[0], 409)
        path = '/tickets/' + first['id']
        barrier, results = threading.Barrier(3), []
        def update(title):
            barrier.wait()
            results.append(exchange(port, 'PATCH', path, {'expected_version': 1, 'changes': {'title': title}}))
        workers = [threading.Thread(target=update, args=(title,)) for title in ('Concurrent A', 'Concurrent B')]
        for worker in workers: worker.start()
        barrier.wait()
        for worker in workers: worker.join(15)
        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertEqual(sorted(r[0] for r in results), [200, 409])
        updated = next(r[1] for r in results if r[0] == 200)
        self.assertEqual(updated['version'], 2)
        self.assertEqual(exchange(port, 'GET', path + '/audit')[1]['items'][-1]['after'], updated)
        self.assertEqual(len(exchange(port, 'GET', path + '/audit')[1]['items']), 2)
        stop(proc)
        proc, port = start()
        self.assertEqual(exchange(port, 'GET', path)[:2], (200, updated))
        self.assertEqual(exchange(port, 'POST', '/tickets', body, headers)[:2], (200, first))
        stop(proc)

    def test_08_ml_time_maturity_train_only_fit_frozen_holdout_and_saved_reload(self):
        project = self.build('delivery-risk-ml')
        output = self.work / 'independent model artifacts'
        self.command(project, ['-m', 'delivery_risk', 'train', '--data', 'data/deliveries.csv', '--out', output])
        code = r'''
import json, sys
from pathlib import Path
import joblib, numpy as np, pandas as pd
from delivery_risk.data import FEATURES, OUTCOME, load_data, split_chronologically, split_windows
from delivery_risk.model import evaluate, fit_and_evaluate
root=Path(sys.argv[1]); frame=load_data('data/deliveries.csv'); parts=split_chronologically(frame); windows=split_windows(frame)
assert set(FEATURES).isdisjoint(OUTCOME)
assert parts['train'].order_date.max() < parts['validation'].order_date.min()
assert parts['validation'].order_date.max() < parts['holdout'].order_date.min()
for name in ('train','validation'):
 assert all(parts[name].label_available_at <= windows[name].order_date.max())
future=frame.copy(); identifier=future.iloc[0].order_id; future.loc[future.index[0], 'label_available_at']='2099-01-01'
assert identifier not in set(split_chronologically(future)['train'].order_id)
manifest=json.loads((root/'manifest.json').read_text()); metrics=json.loads((root/'metrics.json').read_text())
bundle=joblib.load(root/'model.joblib'); model=bundle['model']
assert manifest['features']==FEATURES and manifest['reload_predictions_identical'] is True
numeric=model.named_steps['preprocess'].named_transformers_['numeric'].named_steps['imputer']
assert np.allclose(numeric.statistics_, np.nanmedian(parts['train'][FEATURES[:5]],axis=0))
assert metrics['threshold_selection']['dataset']=='validation' and metrics['holdout_tuned'] is False
assert metrics['holdout_dummy_prior']['rows']==len(parts['holdout'])
probs=model.predict_proba(parts['validation'][FEATURES])[:,1]; labels=parts['validation'].delayed.to_numpy()
scores=[]
for step in range(1,20):
 t=step/20; pred=probs>=t; tp=int(sum(pred & (labels==1))); fp=int(sum(pred & (labels==0))); fn=int(sum(~pred & (labels==1)))
 scores.append((2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,-abs(t-.5),t))
assert max(scores)[2]==bundle['threshold']
changed={name:part.copy() for name,part in parts.items()}; changed['holdout']['delayed']=1-changed['holdout'].delayed
other,other_threshold,_,_=fit_and_evaluate(changed)
assert other_threshold==bundle['threshold']
assert np.array_equal(other.named_steps['classifier'].coef_,model.named_steps['classifier'].coef_)
saved=pd.read_csv(root/'holdout_predictions.csv')
assert saved.order_id.tolist()==parts['holdout'].order_id.tolist()
assert np.allclose(saved.risk_probability,model.predict_proba(parts['holdout'][FEATURES])[:,1],atol=1e-14,rtol=0)
zero=evaluate([0,0],[.1,.2],.5)
assert zero['precision'] is None and zero['metric_defined']['precision'] is False
assert zero['recall'] is None and zero['metric_defined']['recall'] is False
print(json.dumps({'independent_checks':'passed','holdout_tuned':False,'learner_mastery':False}))
'''
        result = self.command(project, ['-c', code, output])
        self.assertEqual(json.loads(result.stdout)['independent_checks'], 'passed')
        self.command(project, ['-m', 'delivery_risk', 'verify', '--artifacts', output])
        metrics = output / 'metrics.json'
        original = metrics.read_bytes()
        metrics.write_bytes(original + b'\n')
        self.command(project, ['-m', 'delivery_risk', 'verify', '--artifacts', output], expected=2)

    def test_09_project_http_catalog_and_file_preview_are_read_only(self):
        from server import create_server
        state = self.work / 'read only learner state'
        server = create_server(state, port=0)
        worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        worker.start()
        try:
            port = server.server_port
            before = {p.relative_to(state).as_posix(): p.read_bytes() for p in state.rglob('*') if p.is_file()}
            status, catalog, _ = exchange(port, 'GET', '/api/projects')
            self.assertEqual(status, 200)
            self.assertFalse(catalog['automatic_mastery'])
            self.assertEqual({p['id'] for p in catalog['projects']}, set(CATALOG_PROJECTS))
            for project_id in PROJECTS:
                status, guide, _ = exchange(port, 'GET', '/api/projects/guide?' + urlencode({'id': project_id}))
                self.assertEqual(status, 200)
                path = next(rel for phase in guide['phases'] for rel in phase['copy_files'] if rel.endswith('.py'))
                status, preview, _ = exchange(port, 'GET', '/api/projects/file?' + urlencode({'id': project_id, 'path': path}))
                self.assertEqual(status, 200)
                self.assertTrue(preview['provided'])
                self.assertEqual(preview['content'], (ROOT / 'portfolio/templates' / project_id / 'reference' / path).read_text(encoding='utf-8'))
            for path in ('../../server.py', '/etc/passwd', '..\\server.py', '.careergym/project.json'):
                self.assertEqual(exchange(port, 'GET', '/api/projects/file?' + urlencode({'id': PROJECTS[0], 'path': path}))[0], 400)
            if os.name != 'nt':
                malicious = self.work / 'symlink template fixture'
                reference = malicious / PROJECTS[0] / 'reference'
                reference.mkdir(parents=True)
                (reference / 'outside.py').symlink_to(ROOT / 'server.py')
                with patch('portfolio_core.TEMPLATES', malicious):
                    status, denied, _ = exchange(port, 'GET', '/api/projects/file?' +
                        urlencode({'id': PROJECTS[0], 'path': 'outside.py'}))
                self.assertEqual(status, 400)
                self.assertNotIn('content', denied)
            after = {p.relative_to(state).as_posix(): p.read_bytes() for p in state.rglob('*') if p.is_file()}
            self.assertEqual(before, after)
        finally:
            server.shutdown(); server.server_close(); worker.join(3)

    @unittest.skipIf(os.name == 'nt', 'Symlink creation privileges differ; this probe exercises POSIX symlink handling')
    def test_10_metadata_subdirectory_links_cannot_write_outside_project(self):
        destination = self.work / 'symlink backup protection'
        self.cli('create', 'ops-data-pipeline', '--dest', destination)
        phase = next(p for p in self.guide('ops-data-pipeline')['phases'] if p['copy_files'])
        target = destination / phase['copy_files'][0]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('independent user draft', encoding='utf-8')
        outside = self.work / 'outside must remain empty'
        outside.mkdir()
        (destination / '.careergym/backups').symlink_to(outside, target_is_directory=True)
        self.cli('apply', '--project', destination, '--phase', phase['id'], '--replace-with-backup', expected=1)
        self.assertEqual(target.read_text(encoding='utf-8'), 'independent user draft')
        self.assertEqual(list(outside.iterdir()), [])
        source = self.build('ops-data-pipeline')
        copied = self.work / 'symlink verification protection'
        shutil.copytree(source, copied)
        shutil.rmtree(copied / '.careergym/verification')
        (copied / '.careergym/verification').symlink_to(outside, target_is_directory=True)
        self.cli('verify', '--project', copied, expected=1)
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
