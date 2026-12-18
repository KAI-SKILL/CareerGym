"""B4 snapshot/race regressions; Python/SQLite execute for real.

Docker cases are explicitly controller tests with no daemon or container result.
They cannot constitute Docker practical acceptance evidence.
"""
import copy
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import lesson
import sql_lesson
from engine import AppError, LearningEngine
from sql_engine import SqlEngine
from docker_engine import DockerEngine, LabStop
from sql_executor import execute_query
from engine import atomic_write


class ControllerOnlyTransport:
    real_docker = False
    def close(self):
        pass


class EngineStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engines = []

    def tearDown(self):
        for engine in self.engines:
            engine.close()
        self.temp.cleanup()

    def python(self):
        engine = LearningEngine(self.temp.name)
        self.engines.append(engine)
        engine.save({'expected_revision':engine.get_state()['revision'],
                     'task':{'id':'practice','code':lesson.ANSWERS['practice']}})
        return engine

    def sql(self):
        engine = SqlEngine(self.temp.name)
        self.engines.append(engine)
        engine.save({'expected_revision':engine.get_state()['revision'],
                     'task':{'id':'report','sql':sql_lesson.REFERENCES['report']}})
        return engine

    def pause_execution(self, engine, method, run, during):
        entered, resume = threading.Event(), threading.Event()
        result = {}
        original = getattr(engine, method)
        def blocked(*args, **kwargs):
            entered.set()
            if not resume.wait(5):
                raise RuntimeError('test synchronization timed out')
            return original(*args, **kwargs)
        def worker():
            try:
                result['response'] = run()
            except BaseException as exc:
                result['error'] = exc
        with patch.object(engine, method, side_effect=blocked):
            thread = threading.Thread(target=worker)
            thread.start()
            try:
                self.assertTrue(entered.wait(5))
                during()
            finally:
                resume.set()
                thread.join(10)
        self.assertFalse(thread.is_alive())
        if 'error' in result:
            raise result['error']
        return result['response']

    def test_python_external_edit_during_run_is_draft_before_result_commit(self):
        engine = self.python()
        path = Path(engine.get_state()['tasks']['practice']['code_path'])
        changed = '# newer external draft\n' + lesson.PRACTICE_CODE
        result = self.pause_execution(engine, '_execute', lambda:engine.run('practice','submit'),
                                      lambda:path.write_text(changed, encoding='utf-8'))
        self.assertEqual(result['attempt']['status'], 'passed')  # old immutable code ran for real
        self.assertTrue(result['attempt']['stale'])
        current = result['state']['tasks']['practice']
        self.assertEqual(current['code'], changed)
        self.assertEqual(current['status'], 'needs_recheck')
        self.assertIsNone(current['last_result'])
        self.assertEqual(result['attempt']['snapshot']['code'], lesson.ANSWERS['practice'])

    def test_python_invalid_external_file_during_run_cannot_mark_current_passed(self):
        engine = self.python()
        path = Path(engine.get_state()['tasks']['practice']['code_path'])
        result = self.pause_execution(engine, '_execute', lambda:engine.run('practice','submit'),
                                      lambda:path.write_bytes(b'\xff\xfe'))
        self.assertTrue(result['attempt']['stale'])
        self.assertEqual(result['state']['tasks']['practice']['status'], 'needs_recheck')
        self.assertEqual(path.read_bytes(), b'\xff\xfe')

    def test_python_saved_edit_marks_display_copy_stale_without_rewriting_history(self):
        engine = self.python()
        attempt = engine.run('practice','submit')['attempt']
        result = engine.save({'expected_revision':engine.get_state()['revision'],
                              'task':{'id':'practice','code':lesson.PRACTICE_CODE}})
        self.assertTrue(result['state']['tasks']['practice']['last_result']['stale'])
        self.assertFalse(engine.get_attempt(attempt['id'])['attempt']['stale'])

    def test_python_reopen_marks_missing_source_without_overwriting_history(self):
        engine = self.python()
        attempt = engine.run('practice','submit')['attempt']
        Path(engine.get_state()['tasks']['practice']['code_path']).unlink()
        reopened = LearningEngine(self.temp.name)
        self.engines.append(reopened)
        current = reopened.get_state()['tasks']['practice']
        self.assertEqual(current['status'], 'needs_recheck')
        self.assertEqual(current['file_error']['type'], 'FileNotFoundError')
        self.assertTrue(current['last_result']['stale'])
        self.assertFalse(reopened.get_attempt(attempt['id'])['attempt']['stale'])

    def test_sql_late_result_does_not_replace_display_result_of_newer_draft(self):
        engine = self.sql()
        previous = engine.run('report','submit')['attempt']
        changed = 'SELECT 99 AS newer_draft ORDER BY newer_draft;'
        def edit():
            engine.save({'expected_revision':engine.get_state()['revision'],
                         'task':{'id':'report','sql':changed}})
        result = self.pause_execution(engine, '_check', lambda:engine.run('report','run'), edit)
        self.assertTrue(result['attempt']['stale'])
        current = result['state']['tasks']['report']
        self.assertEqual(current['sql'], changed)
        self.assertEqual(current['last_result']['id'], previous['id'])
        self.assertTrue(current['last_result']['stale'])
        self.assertEqual(engine.get_attempt(result['attempt']['id'])['attempt']['snapshot']['sql'], sql_lesson.REFERENCES['report'])

    def test_python_and_sql_help_during_execution_is_local_and_immutable(self):
        for course in ('python', 'sql'):
            with self.subTest(course=course):
                engine = self.python() if course=='python' else self.sql()
                task_id = 'practice' if course=='python' else 'report'
                def help_now():
                    engine.help(task_id, 'answer' if course=='python' else 3)
                result = self.pause_execution(engine, '_execute' if course=='python' else '_check',
                                              lambda:engine.run(task_id,'submit'), help_now)
                attempt = result['attempt']
                helped = attempt['help']['answer'] if course=='python' else attempt['snapshot']['answer_viewed']
                self.assertTrue(helped)
                fresh = engine.new_task()['state']
                self.assertFalse(fresh['tasks'][fresh['active_task']]['answer_viewed'])
                self.assertEqual(engine.get_attempt(attempt['id'])['attempt'], attempt)

    def test_sql_database_changed_during_query_is_not_old_snapshot_evidence(self):
        engine = self.sql()
        def altered_during_query(*args, **kwargs):
            result = execute_query(*args, **kwargs)  # actual original SQLite result
            with sqlite3.connect(engine.snapshots['base']['path']) as connection:
                connection.execute("UPDATE customers SET name='external change' WHERE customer_id=1")
            return result
        with patch('sql_engine.execute_query', side_effect=altered_during_query):
            attempt = engine.run('report')['attempt']
        self.assertEqual(attempt['status'], 'incomplete')
        self.assertEqual(attempt['error']['type'], 'SnapshotChanged')
        self.assertIsNotNone(attempt['actual'])

    def test_docker_external_edit_during_job_cannot_merge_old_proof(self):
        engine = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        self.engines.append(engine)
        project = engine.prepare({'expected_revision':0})['project']
        old_hash = project['config_hash']
        path = Path(project['path'])/'compose.yaml'
        entered, resume = threading.Event(), threading.Event()
        def controller_only(action, frozen, attempt):
            frozen['_proof'] = {'ready':{'config_hash':old_hash}}
            entered.set()
            if not resume.wait(5):
                raise RuntimeError('test synchronization timed out')
            attempt.update(status='observed', summary='TEST ONLY: no Docker command executed')
        with patch.object(engine, '_run_action', side_effect=controller_only):
            job = engine.action({'expected_revision':engine.get_state()['revision'],
                                 'project_id':project['id'],'action':'verify'})['job']
            try:
                self.assertTrue(entered.wait(5))
                changed = project['compose'].replace('DB_HOST: localhost','DB_HOST: db')
                path.write_text(changed, encoding='utf-8')
                engine.help({'project_id':project['id'],'level':3})
            finally:
                resume.set()
                engine.thread.join(5)
        result = engine.get_job(job['id'])
        self.assertTrue(result['attempt']['stale'])
        self.assertFalse(result['attempt']['real_execution'])
        self.assertTrue(result['attempt']['answer_viewed'])
        current = result['state']['projects'][project['id']]
        self.assertEqual(current['compose'], changed)
        self.assertEqual(current['validation']['status'], 'stale')
        self.assertNotIn('ready', engine.state['projects'][project['id']]['_proof'])
        self.assertIn('DB_HOST: localhost', result['attempt']['snapshot']['compose'])
        self.assertEqual(result['attempt']['snapshot']['config_hash'], old_hash)
        self.assertTrue(result['attempt']['snapshot']['redacted'])

    def test_docker_copied_root_cannot_read_or_write_original_project(self):
        original_root = Path(self.temp.name)/'original'
        copied_root = Path(self.temp.name)/'copied'
        original = DockerEngine(original_root, transport=ControllerOnlyTransport())
        self.engines.append(original)
        project = original.prepare({'expected_revision':0})['project']
        shutil.copytree(original_root, copied_root)
        real_read = Path.read_text
        forbidden = Path(project['path'])
        def guarded_read(path, *args, **kwargs):
            self.assertFalse(path.is_relative_to(forbidden), 'copied root accessed original experiment')
            return real_read(path, *args, **kwargs)
        with patch.object(Path, 'read_text', guarded_read):
            copied = DockerEngine(copied_root, transport=ControllerOnlyTransport())
            self.engines.append(copied)
            state = copied.get_state()
            self.assertEqual(state['projects'][project['id']]['ownership']['status'], 'unavailable')
            self.assertEqual(state['projects'][project['id']]['environment']['status'], 'blocked')
            for method, payload in ((copied.save, {'project':{'id':project['id'],'compose':'overwrite'}}),
                                    (copied.action, {'project_id':project['id'],'action':'start'})):
                with self.assertRaises(AppError) as caught:
                    method({'expected_revision':copied.get_state()['revision'], **payload})
                self.assertEqual(caught.exception.code, 'project_ownership')
            fresh = copied.new_task({'expected_revision':copied.get_state()['revision']})['project']
            self.assertEqual(fresh['ownership']['status'], 'owned')
            self.assertTrue(Path(fresh['path']).is_relative_to(copied_root))
        self.assertEqual((forbidden/'compose.yaml').read_text(), project['compose'])

    def test_docker_legacy_unbound_project_is_not_automatically_claimed(self):
        engine = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        project = engine.prepare({'expected_revision':0})['project']
        del engine.state['projects'][project['id']]['_owner_data_root']
        engine._persist()
        engine.close()
        reopened = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        self.engines.append(reopened)
        self.assertEqual(reopened.get_state()['projects'][project['id']]['ownership']['status'], 'unavailable')
        with self.assertRaises(AppError):
            reopened.prepare({'expected_revision':reopened.get_state()['revision'],'path':project['path']})

    def test_docker_second_compose_command_checks_files_again(self):
        transport = ControllerOnlyTransport()
        engine = DockerEngine(self.temp.name, transport=transport)
        self.engines.append(engine)
        project = engine.prepare({'expected_revision':0})['project']
        frozen = copy.deepcopy(engine.state['projects'][project['id']])
        (Path(project['path'])/'compose.yaml').write_text('services: {unknown: {image: anything}}')
        # No command method exists on this transport: reaching it would itself
        # be a test failure. The engine must stop at the source snapshot check.
        with self.assertRaises(LabStop):
            engine._compose(frozen, {'records':[]}, ['up','-d'])

    def test_docker_portable_copy_failure_does_not_lose_root_evidence(self):
        engine = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        self.engines.append(engine)
        project = engine.prepare({'expected_revision':0})['project']
        def only_root(path, text):
            if path.parent.name=='evidence':raise PermissionError('test: unwritable portable directory')
            return atomic_write(path, text)
        def controller_only(action, frozen, attempt):
            attempt.update(status='observed', summary='TEST ONLY: no Docker command executed')
        with patch('docker_engine.atomic_write', side_effect=only_root), patch.object(engine, '_run_action', side_effect=controller_only):
            job = engine.action({'expected_revision':engine.get_state()['revision'],
                                 'project_id':project['id'],'action':'refresh'})['job']
            engine.thread.join(5)
        result = engine.get_job(job['id'])
        self.assertEqual(result['job']['status'], 'completed')
        self.assertEqual(result['attempt']['portable_copy']['status'], 'failed')
        self.assertEqual(result['state']['history'][-1]['id'], result['attempt']['id'])
        self.assertEqual(engine.get_attempt(result['attempt']['id'])['attempt'], result['attempt'])

    def test_docker_symlinked_portable_directory_is_not_written(self):
        engine = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        self.engines.append(engine)
        project = engine.prepare({'expected_revision':0})['project']
        outside = Path(self.temp.name)/'outside'
        outside.mkdir()
        evidence = Path(project['path'])/'evidence'
        evidence.rmdir()
        evidence.symlink_to(outside, target_is_directory=True)
        with patch.object(engine, '_run_action', side_effect=lambda action, frozen, a:a.update(status='observed',summary='TEST ONLY')):
            job = engine.action({'expected_revision':engine.get_state()['revision'],
                                 'project_id':project['id'],'action':'refresh'})['job']
            engine.thread.join(5)
        result = engine.get_job(job['id'])
        self.assertEqual(result['job']['status'], 'completed')
        self.assertEqual(result['attempt']['portable_copy']['status'], 'failed')
        self.assertEqual(list(outside.iterdir()), [])

    def test_docker_history_save_failure_does_not_publish_new_validation(self):
        engine = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        self.engines.append(engine)
        project = engine.prepare({'expected_revision':0})['project']
        with (patch.object(engine, '_persist', side_effect=OSError('test: full disk')),
              patch.object(engine, '_run_action', side_effect=lambda action, frozen, a:a.update(status='observed',summary='TEST ONLY'))):
            job = engine.action({'expected_revision':engine.get_state()['revision'],
                                 'project_id':project['id'],'action':'verify'})['job']
            engine.thread.join(5)
        result = engine.get_job(job['id'])
        self.assertEqual(result['job']['status'], 'failed')
        self.assertEqual(result['state']['history'], [])
        self.assertEqual(result['state']['projects'][project['id']]['validation'], project['validation'])
        self.assertIn('attempt', result)  # completed root attempt remains inspectable

    def test_docker_process_interruption_restores_unknown_job_without_replay(self):
        engine = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        project = engine.prepare({'expected_revision':0})['project']
        engine.close()
        script = '''import os, sys
from docker_engine import DockerEngine
class ControllerOnly:
    real_docker=False
    def close(self): pass
engine=DockerEngine(sys.argv[1],transport=ControllerOnly())
engine._run_action=lambda *args:os._exit(23)
engine.action({'expected_revision':engine.get_state()['revision'],'project_id':sys.argv[2],'action':'start'})
engine.thread.join(5)
raise SystemExit(99)
'''
        run = subprocess.run([sys.executable, '-c', script, self.temp.name, project['id']],
                             cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=8)
        self.assertEqual(run.returncode, 23, run.stderr)
        reopened = DockerEngine(self.temp.name, transport=ControllerOnlyTransport())
        self.engines.append(reopened)
        interrupted = reopened.get_state()['interrupted_jobs']
        self.assertEqual(len(interrupted), 1)
        self.assertTrue(interrupted[0]['outcome_unknown'])
        self.assertEqual(interrupted[0]['status'], 'failed')
        result = reopened.get_job(interrupted[0]['id'])
        self.assertNotIn('attempt', result)
        self.assertIsNone(result['state']['running_job'])
        self.assertEqual(result['state']['history'], [])


if __name__ == '__main__':
    unittest.main()
