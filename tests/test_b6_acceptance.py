"""Independent B6 acceptance using loopback HTTP and actual local Git.

Synthetic developer fixtures are not learner activity or Windows validation.
No remote service, existing personal repository, or global Git setting is used.
"""
from __future__ import annotations

import copy
import csv
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import create_server


class B6HttpAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='CareerGym B6 independent ')
        self.root = Path(self.temp.name) / 'learner-data'
        self.server = create_server(self.root, port=0)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever,
            kwargs={'poll_interval': .01}, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        self.temp.cleanup()

    def request(self, path, payload=None, boot=None):
        headers = {'Origin': f'http://127.0.0.1:{self.port}'}
        if boot:
            headers.update({'X-CareerGym-Token': boot['token'],
                'X-CareerGym-Workspace': boot['workspace']['id']})
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers['Content-Type'] = 'application/json'
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=40)
        try:
            conn.request('GET' if payload is None else 'POST', path, body, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read().decode('utf-8'))
        finally:
            conn.close()

    def boot(self, course='git'):
        path = '/api/bootstrap' if course == 'python' else f'/api/{course}/bootstrap'
        status, data = self.request(path)
        self.assertEqual(status, 200, data)
        return data

    def post(self, endpoint, payload=None, expected=200, boot=None):
        boot = boot or self.boot()
        sent = {'expected_revision': boot['state']['revision'], **(payload or {})}
        status, data = self.request('/api/git/' + endpoint, sent, boot)
        self.assertEqual(status, expected, data)
        return data

    def action(self, pid, action, **kwargs):
        return self.post('action', {'project_id': pid, 'action': action, **kwargs})

    def save_files(self, pid, files):
        return self.post('save', {'project': {'id': pid, 'files': files}})

    def external_git(self, project, *args, expected=0):
        """A separate terminal process; never uses engine's command adapter."""
        git = shutil.which('git')
        if not git:
            self.skipTest('Git unavailable; real Git acceptance not executed')
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('GIT_')}
        env.update({'GIT_CONFIG_NOSYSTEM': '1',
                    'GIT_CONFIG_GLOBAL': str(Path(self.temp.name) / 'empty-global-config'),
                    'GIT_TERMINAL_PROMPT': '0'})
        command = [git, '-C', project['path'],
                   '-c', 'user.name=CareerGym independent developer fixture',
                   '-c', 'user.email=fixture@example.invalid', *args]
        result = subprocess.run(command, text=True, capture_output=True,
            encoding='utf-8', timeout=20, env=env)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stdout

    def original_commit(self, project=None, split=False):
        project = project or self.post('prepare')['project']
        pid = project['id']
        self.action(pid, 'init')
        self.save_files(pid, {'.gitignore': '.env\noutput/\n'})
        required = [name for name in project['files']
                    if name != '.env' and not name.startswith('output/')]
        if split:
            self.action(pid, 'stage', paths=['README.md'])
            self.action(pid, 'commit', message='Introduce the report handoff instructions')
            required.remove('README.md')
        self.action(pid, 'stage', paths=required)
        result = self.action(pid, 'commit', message='Keep the runnable original dataset and handoff')
        return result['project']

    def requested_change(self, project):
        pid = project['id']
        data_name = next(name for name in project['files'] if name.endswith('.csv'))
        reader = csv.DictReader(io.StringIO(project['files'][data_name]))
        columns, rows = reader.fieldnames, list(reader)
        changed = 0
        for row in rows:
            if row.get('order_id') == 'A05':
                row['quantity'] = '7'
                changed += 1
            elif row.get('sku') == 'SKU-B':
                row['on_hand'] = '9'
                changed += 1
        self.assertEqual(changed, 1, 'The independent fixture must change the specified order')
        buf = io.StringIO(newline='')
        writer = csv.DictWriter(buf, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        note = ('SKU-B on_hand changes from 4 to 9' if project['variant'] == 'inventory'
                else 'A05 quantity changes from 5 to 7')
        readme = project['files']['README.md'] + f'\nHandoff: {note}; rerun the provided report.\n'
        return {data_name: buf.getvalue(), 'README.md': readme}

    def changed_commit(self, project=None):
        project = project or self.original_commit()
        pid = project['id']
        changes = self.requested_change(project)
        self.save_files(pid, changes)
        self.action(pid, 'stage', paths=list(changes))
        result = self.action(pid, 'commit', message='Record the dataset correction and explain the handoff')
        return result['project']

    def verify(self, project):
        return self.action(project['id'], 'verify')['attempt']

    def checks(self, attempt):
        return {check['name']: check['passed'] for check in attempt['checks']}

    def complete_project(self):
        project = self.changed_commit()
        self.action(project['id'], 'ignore_demo')
        return project


class B6GitHttpAcceptance(B6HttpAcceptance):
    def test_actual_commit_checkout_runs_correct_result_and_preserves_other_courses(self):
        before = {course: self.boot(course)['state'] for course in ('python', 'sql', 'docker')}
        project = self.complete_project()
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'passed', attempt)
        self.assertEqual(attempt['actual'], {'order_count': 3, 'unit_count': 12})
        self.assertEqual(attempt['checkout_commit'], attempt['commit'])
        self.assertNotEqual(attempt['baseline_commit'], attempt['commit'])
        checkout = Path(attempt['checkout_path'])
        self.assertNotEqual(checkout, Path(project['path']))
        self.assertTrue((checkout / '.git').is_dir())
        self.assertFalse((checkout / '.env').exists())
        self.assertFalse((checkout / '.careergym-id').exists())
        sha = self.external_git({'path': str(checkout)}, 'rev-parse', 'HEAD').strip()
        self.assertEqual(sha, attempt['commit'])
        independent_run = subprocess.run([sys.executable, 'run_report.py', 'data/orders.csv'],
            cwd=checkout, text=True, capture_output=True, timeout=10)
        self.assertEqual(independent_run.returncode, 0, independent_run.stderr)
        self.assertEqual(json.loads(independent_run.stdout), {'order_count': 3, 'unit_count': 12})
        original_csv = self.external_git(project, 'show', attempt['baseline_commit'] + ':data/orders.csv')
        self.assertIn('A05,便签,5,confirmed', original_csv)
        self.assertTrue(any('clone' in command['argv'] for command in attempt['commands']))
        self.assertTrue(any('checkout' in command['argv'] and attempt['commit'] in command['argv']
                            for command in attempt['commands']))
        self.assertTrue(any(command['cwd'] == str(checkout) and 'run_report.py' in command['argv']
                            and command['returncode'] == 0 for command in attempt['commands']))
        for course, state in before.items():
            self.assertEqual(self.boot(course)['state'], state)
        status, exported = self.request('/api/git/export')
        self.assertEqual(status, 200)
        self.assertIn(attempt, exported['state']['history'])

    def test_terminal_edit_invalidates_current_green_state_but_keeps_historical_evidence(self):
        project = self.complete_project()
        verified = self.verify(project)
        self.assertEqual(verified['status'], 'passed')
        readme = Path(project['path']) / 'README.md'
        external_text = readme.read_text(encoding='utf-8') + '\nExternal terminal edit after delivery.\n'
        readme.write_text(external_text, encoding='utf-8')
        current = self.boot()['state']['projects'][project['id']]
        self.assertEqual(current['status'], 'needs_recheck')
        self.assertTrue(current['validation']['stale'])
        self.assertEqual(current['files']['README.md'], external_text)
        rejected = self.verify(project)
        self.assertEqual(rejected['status'], 'failed')
        self.assertFalse(self.checks(rejected)['clean_worktree'])
        status, historical = self.request('/api/git/attempt?id=' + verified['id'])
        self.assertEqual(status, 200)
        self.assertEqual(historical['attempt'], verified)
        self.assertEqual(readme.read_text(encoding='utf-8'), external_text)

    def test_two_commits_without_required_change_do_not_count_as_delivery(self):
        project = self.original_commit()
        self.external_git(project, 'commit', '--allow-empty', '-m', 'A second label without changing a tree')
        self.action(project['id'], 'ignore_demo')
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'failed')
        checks = self.checks(attempt)
        self.assertTrue(checks['commits'])
        self.assertTrue(checks['baseline_commit'])
        self.assertFalse(checks['final_tree'])
        self.assertFalse(checks['handoff_change'])
        self.assertNotIn('checkout_path', attempt)

    def test_current_worktree_success_does_not_substitute_for_committed_version(self):
        project = self.original_commit()
        self.external_git(project, 'commit', '--allow-empty', '-m', 'Still the old dataset')
        self.save_files(project['id'], self.requested_change(project))
        run = self.action(project['id'], 'run')['attempt']
        self.assertEqual(run['actual'], {'order_count': 3, 'unit_count': 12})
        self.action(project['id'], 'ignore_demo')
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'failed')
        self.assertFalse(self.checks(attempt)['clean_worktree'])
        self.assertFalse(self.checks(attempt)['final_tree'])
        self.assertNotIn('checkout_path', attempt)

    def test_untracked_fake_secret_and_force_tracked_run_output_are_rejected(self):
        project = self.complete_project()
        path = Path(project['path'])
        run = self.action(project['id'], 'run')['attempt']
        self.assertEqual(run['status'], 'completed')
        # Normal generated output is retained locally, ignored, and can coexist
        # with a valid reproducible delivery.
        self.assertTrue((path / 'output/report.json').is_file())
        self.assertEqual(self.verify(project)['status'], 'passed')
        fake = path / 'untracked-training-notes.txt'
        fake.write_text('TRAINING_ONLY_TOKEN=NOT_A_REAL_SECRET\n', encoding='utf-8')
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'failed')
        self.assertFalse(self.checks(attempt)['clean_worktree'])
        self.assertTrue(fake.exists())
        fake.unlink()
        self.external_git(project, 'add', '-f', '--', 'output/report.json')
        self.external_git(project, 'commit', '-m', 'Incorrectly include generated output')
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'failed')
        self.assertFalse(self.checks(attempt)['no_local_artifacts'])
        self.assertTrue((path / 'output/report.json').is_file())

    def test_fake_secret_in_index_and_head_is_rejected_even_in_allowed_readme(self):
        project = self.complete_project()
        readme = Path(project['path']) / 'README.md'
        readme.write_text(readme.read_text(encoding='utf-8') +
                          '\nTRAINING_ONLY_TOKEN=NOT_A_REAL_SECRET\n', encoding='utf-8')
        self.external_git(project, 'add', '--', 'README.md')
        staged = self.verify(project)
        self.assertEqual(staged['status'], 'failed')
        self.assertFalse(self.checks(staged)['no_training_marker_in_index'])
        self.external_git(project, 'commit', '-m', 'Incorrectly include a synthetic training token')
        committed = self.verify(project)
        self.assertEqual(committed['status'], 'failed')
        self.assertTrue(self.checks(committed)['clean_worktree'])
        self.assertFalse(self.checks(committed)['no_training_marker_in_index'])

    def test_deleting_previously_committed_fake_secret_does_not_erase_history(self):
        project = self.complete_project()
        self.external_git(project, 'add', '-f', '--', '.env')
        self.external_git(project, 'commit', '-m', 'Incorrectly include the local fake token')
        self.external_git(project, 'rm', '--cached', '--', '.env')
        self.external_git(project, 'commit', '-m', 'Remove fake token from the current tree only')
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'failed')
        checks = self.checks(attempt)
        self.assertTrue(checks['clean_worktree'])
        self.assertTrue(checks['required_files'])
        self.assertTrue(checks['no_local_artifacts'])
        self.assertTrue(checks['final_tree'])
        self.assertFalse(checks['history_boundary'])
        self.assertTrue((Path(project['path']) / '.env').is_file())

    def test_missing_required_file_cannot_pass_based_on_previously_good_results(self):
        project = self.complete_project()
        self.assertEqual(self.verify(project)['status'], 'passed')
        self.external_git(project, 'rm', '--', 'run_report.py')
        self.external_git(project, 'commit', '-m', 'Incorrectly remove the program entry point')
        current = self.boot()['state']['projects'][project['id']]
        self.assertTrue(current['validation']['stale'])
        attempt = self.verify(project)
        self.assertEqual(attempt['status'], 'failed')
        self.assertFalse(self.checks(attempt)['required_files'])
        self.assertFalse(self.checks(attempt)['final_tree'])

    def test_small_initial_commits_and_independent_inventory_task_are_supported(self):
        original = self.changed_commit(self.original_commit(split=True))
        self.action(original['id'], 'ignore_demo')
        self.assertEqual(self.verify(original)['status'], 'passed')
        old_history = copy.deepcopy(self.boot()['state']['history'])
        other = self.post('new-task')['project']
        self.assertEqual(other['variant'], 'inventory')
        self.assertNotEqual(other['id'], original['id'])
        self.assertNotEqual(other['path'], original['path'])
        self.assertIsNone(other['validation'])
        self.assertEqual(other['help_level'], 0)
        self.assertFalse(other['answer_viewed'])
        self.assertFalse(other['inspection']['initialized'])
        self.assertEqual(self.boot()['state']['history'], old_history)
        changed = self.changed_commit(self.original_commit(other))
        self.action(changed['id'], 'ignore_demo')
        verified = self.verify(changed)
        self.assertEqual(verified['status'], 'passed', verified)
        self.assertEqual(verified['actual'], {'active_items': 2, 'total_units': 11})
        self.assertEqual(self.boot()['state']['projects'][original['id']]['validation']['status'], 'passed')

    def test_stale_browser_revision_and_external_change_never_overwrite_work(self):
        project = self.original_commit()
        stale = self.boot()
        expected = project['files']['README.md'] + '\nCurrent browser note.\n'
        self.save_files(project['id'], {'README.md': expected})
        rejected = self.post('save', {'project': {'id': project['id'],
            'files': {'README.md': 'obsolete page'}}}, expected=409, boot=stale)
        self.assertEqual(rejected['error']['code'], 'version_conflict')
        readme = Path(project['path']) / 'README.md'
        self.assertEqual(readme.read_text(encoding='utf-8'), expected)
        fresh = self.boot()
        external = expected + '\nWritten by a separate terminal.\n'
        readme.write_text(external, encoding='utf-8')
        rejected = self.post('save', {'project': {'id': project['id'],
            'files': {'README.md': 'would overwrite terminal work'}}}, expected=409, boot=fresh)
        self.assertEqual(rejected['error']['code'], 'external_change')
        self.assertEqual(readme.read_text(encoding='utf-8'), external)

    def test_worktree_index_and_head_are_three_distinct_real_snapshots(self):
        project = self.original_commit()
        name = project['data_file']
        baseline = project['files'][name]
        staged = self.requested_change(project)[name]
        self.save_files(project['id'], {name: staged})
        self.action(project['id'], 'stage', paths=[name])
        worktree = staged.replace('A05,便签,7,confirmed', 'A05,便签,9,confirmed')
        self.assertNotEqual(worktree, staged)
        self.save_files(project['id'], {name: worktree})
        inspected = self.action(project['id'], 'inspect')['project']
        row = next(item for item in inspected['inspection']['file_states'] if item['path'] == name)
        self.assertEqual((row['head'], row['index'], row['worktree']), (baseline, staged, worktree))
        self.assertEqual(self.external_git(project, 'show', ':' + name), staged)
        self.assertEqual(self.external_git(project, 'show', 'HEAD:' + name), baseline)
        unstaged = self.action(project['id'], 'unstage', paths=[name])['project']
        row = next(item for item in unstaged['inspection']['file_states'] if item['path'] == name)
        self.assertEqual((row['head'], row['index'], row['worktree']), (baseline, baseline, worktree))


class B6ScopeHttpAcceptance(B6HttpAcceptance):
    def test_catalog_preserves_full_requirements_without_claiming_mastery(self):
        before = {course: self.boot(course)['state']
                  for course in ('python', 'sql', 'docker', 'git')}
        status, catalog = self.request('/api/catalog')
        self.assertEqual(status, 200, catalog)
        self.assertEqual(catalog['counts'],
            {'domains': 24, 'stages': 47, 'requirements': 120, 'routes': 5, 'units': 13})
        source = json.loads((ROOT / 'docs/full_plan/capability_map.json').read_text(encoding='utf-8'))
        original = {item['old_id']: item for item in source['coverage_rows']}
        current = {item['old_id']: item for item in catalog['requirements']}
        self.assertEqual(set(current), {f'Q{i:03d}' for i in range(1, 121)})
        for qid, item in current.items():
            # The overlay may add implementation evidence but may not compress,
            # alter or discard the frozen source contract and its variants.
            for key, expected in original[qid].items():
                self.assertEqual(item[key], expected, (qid, key))
            self.assertFalse(item['implementation']['full_scope_completed'])
        for item in catalog['domains'] + catalog['stages']:
            self.assertFalse(item['implementation']['full_scope_completed'])
        for course, old in before.items():
            self.assertEqual(self.boot(course)['state'], old)

    def test_selected_route_and_explicit_conditions_do_not_require_all_branches(self):
        from catalog import dependency_closure
        status, catalog = self.request('/api/catalog')
        self.assertEqual(status, 200)
        stages = catalog['stages']
        self.assertEqual(dependency_closure(stages, 'S08')['stage_ids'], ['S01', 'S08'])
        self.assertEqual(dependency_closure(stages, 'S21')['stage_ids'], ['S01', 'S21'])
        software = dependency_closure(stages, 'S47', route='software')['stage_ids']
        for needed in ('S19', 'S20', 'S24', 'S43', 'S47'):
            self.assertIn(needed, software)
        for unrelated in ('S28', 'S31', 'S36', 'S38'):
            self.assertNotIn(unrelated, software)
        optimisation = dependency_closure(stages, 'S47', route='optimisation')['stage_ids']
        self.assertIn('S38', optimisation)
        self.assertNotIn('S36', optimisation)
        self.assertNotIn('S19', optimisation)
        offline = dependency_closure(stages, 'S40')['stage_ids']
        real = dependency_closure(stages, 'S40', conditions={'S40': ['real_model']})['stage_ids']
        self.assertNotIn('S35', offline)
        self.assertIn('S35', real)
        with self.assertRaises(ValueError):
            dependency_closure(stages, 'S47', conditions={'S43': ['data', 'software']})

