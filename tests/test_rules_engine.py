"""Durability, concurrency and evidence tests using the real rules worker."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import AppError
from rules_engine import RulesEngine
import rules_tasks
import rules_worker


class RulesEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.e = RulesEngine(self.root)

    def tearDown(self):
        self.e.close()
        self.temp.cleanup()

    def save(self, tid, **fields):
        state = self.e.get_state()
        return self.e.save({'expected_revision': state['revision'],
                            'task': {'id': tid, 'expected_revision': state['tasks'][tid]['revision'], **fields}})

    def run_task(self, tid, mode='check'):
        state = self.e.get_state()
        return self.e.run({'task_id': tid, 'expected_revision': state['tasks'][tid]['revision'], 'mode': mode})

    def reference(self, tid):
        return rules_tasks.get_task(tid, include_reference=True)['reference_code']

    def test_nine_independent_references_execute_real_cases(self):
        state = self.e.get_state()
        self.assertEqual(len(state['tasks']), 9)
        for tid in list(state['tasks']):
            with self.subTest(tid=tid):
                self.save(tid, code=self.reference(tid))
                attempt = self.run_task(tid)['attempt']
                self.assertEqual(attempt['status'], 'passed', attempt)
                self.assertGreater(len(attempt['case_results']), 1)
                self.assertFalse(attempt['stale'])
                self.assertFalse(attempt['understanding_verified'])
                self.assertFalse(attempt['explanation_verified'])
                self.assertEqual(attempt['provided_code'], tid == 'minutes-main')
                self.assertEqual(Path(attempt['source_path']).read_text(), self.reference(tid))
                self.assertEqual(self.e.get_attempt(attempt['id'])['attempt'], attempt)
        self.assertEqual(len(self.e.export()['attempts']), 9)

    def test_partial_save_preserves_original_code_and_separate_artifacts(self):
        code = 'def summarize(values):\r\n    return {"total_minutes": 0, "invalid_count": 0}\r\n'
        self.save('minutes-main', code=code, contract='{"unit":"minutes"}',
                  predictions=[{'case_id': 'unknown', 'prediction': {'total_minutes': 4}}],
                  trace=[{'index': 0, 'total_minutes': 7}], notes='变量解释')
        self.save('minutes-main', notes='新的解释')
        task = self.e.get_state()['tasks']['minutes-main']
        self.assertEqual(task['code'], code)
        self.assertEqual(Path(task['code_path']).read_bytes(), code.encode())
        self.assertEqual(task['contract'], '{"unit":"minutes"}')
        self.assertEqual(task['predictions'][0]['prediction']['total_minutes'], 4)
        self.assertEqual(task['notes'], '新的解释')
        self.assertEqual(self.e.get_state()['tasks']['tickets-main']['notes'], '')

    def test_run_is_not_check_and_empty_forms_do_not_claim_understanding(self):
        self.save('tickets-main', code=self.reference('tickets-main'), notes='I understand everything')
        result = self.run_task('tickets-main', 'run')
        self.assertEqual(result['attempt']['status'], 'passed')
        self.assertEqual(result['task']['status'], 'ran')
        self.assertIsNone(result['task']['validation'])
        self.assertFalse(result['attempt']['understanding_verified'])
        self.assertTrue(result['attempt']['comparison_available'])
        checked = self.run_task('tickets-main')['attempt']
        self.assertIn('form_checks', checked)
        self.assertEqual(checked['artifacts_recorded']['prediction_rows'], 0)
        self.assertFalse(checked['explanation_verified'])

    def test_wrong_structure_syntax_exception_and_timeout_are_preserved(self):
        for code in ('def summarize(values):\n    return "120"\n',
                     'def summarize(:\n', 'def summarize(values):\n    raise RuntimeError("learner fault")\n'):
            self.save('minutes-main', code=code)
            attempt = self.run_task('minutes-main')['attempt']
            self.assertIn(attempt['status'], ('failed', 'incomplete'))
            self.assertEqual(attempt['snapshot']['code'], code)
        self.e.timeout = 0.3
        self.save('minutes-main', code='def summarize(values):\n    while True:\n        pass\n')
        attempt = self.run_task('minutes-main')['attempt']
        self.assertEqual(attempt['status'], 'incomplete', attempt)
        self.assertTrue(attempt.get('timed_out'))
        self.assertNotEqual(self.e.get_state()['tasks']['minutes-main']['status'], 'passed')

    def test_external_edit_refreshes_and_stales_current_but_preserves_historical_attempt(self):
        self.save('tickets-main', code=self.reference('tickets-main'))
        attempt = self.run_task('tickets-main')['attempt']
        task = self.e.get_state()['tasks']['tickets-main']
        changed = task['code'] + '\n# external terminal edit\n'
        Path(task['code_path']).write_text(changed)
        state = self.e.bootstrap()['state']
        current = state['tasks']['tickets-main']
        self.assertEqual(current['code'], changed)
        self.assertEqual(current['status'], 'needs_recheck')
        self.assertTrue(current['validation']['stale'])
        self.assertFalse(self.e.get_attempt(attempt['id'])['attempt']['stale'])
        self.assertEqual(self.e.get_attempt(attempt['id'])['attempt']['snapshot']['code'], task['code'])

    def test_external_edit_between_read_and_save_conflicts_without_overwrite(self):
        state = self.e.get_state()
        path = Path(state['tasks']['minutes-main']['code_path'])
        path.write_text('# independent external original\n')
        with self.assertRaises(AppError) as caught:
            self.e.save({'expected_revision': state['revision'], 'task': {'id': 'minutes-main', 'code': '# stale web copy'}})
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(path.read_text(), '# independent external original\n')

    def test_revision_conflict_and_unrelated_task_save_during_run_contract(self):
        state = self.e.get_state()
        revision = state['tasks']['minutes-main']['revision']
        self.save('tickets-main', notes='other task changes')
        attempt = self.e.run({'task_id': 'minutes-main', 'expected_revision': revision, 'mode': 'run'})['attempt']
        self.assertEqual(attempt['status'], 'passed')
        self.save('minutes-main', notes='changes this evidence')
        with self.assertRaises(AppError) as caught:
            self.e.run({'task_id': 'minutes-main', 'expected_revision': revision, 'mode': 'check'})
        self.assertEqual(caught.exception.code, 'version_conflict')

    def test_late_real_execution_keeps_new_draft_and_old_snapshot(self):
        tid = 'tickets-main'
        old = self.reference(tid)
        self.save(tid, code=old)
        entered, resume = threading.Event(), threading.Event()
        output = {}
        real_evaluate = rules_worker.evaluate
        def synchronized(*args, **kwargs):
            entered.set()
            if not resume.wait(5):
                raise RuntimeError('test synchronization timeout')
            return real_evaluate(*args, **kwargs)
        def running():
            try:
                output['result'] = self.run_task(tid)
            except BaseException as exc:
                output['error'] = exc
        with patch('rules_engine.rules_worker.evaluate', side_effect=synchronized):
            thread = threading.Thread(target=running)
            thread.start()
            self.assertTrue(entered.wait(5))
            pending = copy.deepcopy(self.e.state['tasks'][tid]['inflight'])
            self.assertEqual(Path(pending['source_path']).read_text(), old)
            self.save(tid, code=old + '\n# newer draft\n', notes='newer explanation')
            with self.assertRaises(AppError) as caught:
                self.run_task(tid)
            self.assertEqual(caught.exception.code, 'already_running')
            resume.set()
            thread.join(7)
        self.assertFalse(thread.is_alive())
        self.assertNotIn('error', output)
        attempt = output['result']['attempt']
        self.assertEqual(attempt['status'], 'passed')
        self.assertTrue(attempt['stale'])
        self.assertEqual(attempt['snapshot']['code'], old)
        self.assertEqual(output['result']['task']['notes'], 'newer explanation')
        self.assertEqual(output['result']['task']['status'], 'needs_recheck')

    def test_help_three_keeps_draft_and_records_answer_view(self):
        self.save('batch-transfer', code='# learner original\n')
        before = self.e.get_state()['tasks']['batch-transfer']
        response = self.e.help({'task_id': 'batch-transfer', 'expected_revision': before['revision'], 'level': 3})
        self.assertEqual(response['task']['code'], '# learner original\n')
        self.assertEqual(Path(response['task']['code_path']).read_text(), '# learner original\n')
        self.assertTrue(response['task']['answer_viewed'])
        self.assertEqual(response['content']['code'], self.reference('batch-transfer'))
        self.assertEqual(response['task']['revision'], before['revision'])

    def test_new_task_starts_from_starter_without_erasing_old_work_or_help(self):
        tid = 'tickets-transfer'
        self.save(tid, code=self.reference(tid), contract='my original')
        previous = self.e.get_state()['tasks'][tid]
        self.e.help({'task_id': tid, 'expected_revision': previous['revision'], 'level': 3})
        state = self.e.get_state()
        result = self.e.new_task({'expected_revision': state['revision'], 'source_task_id': tid})
        fresh = result['task']
        self.assertEqual(fresh['code'], rules_tasks.get_task(tid)['starter_code'])
        self.assertEqual(fresh['contract'], '')
        self.assertFalse(fresh['answer_viewed'])
        self.assertEqual(result['state']['tasks'][tid]['code'], previous['code'])
        self.assertTrue(result['state']['tasks'][tid]['answer_viewed'])
        self.assertNotEqual(fresh['code_path'], previous['code_path'])

    def test_interrupted_request_reopens_incomplete_without_automatic_replay(self):
        task = self.e.get_state()['tasks']['minutes-main']
        request = self.e._attempt_base(task, 'check')
        request['source_path'] = str(self.e._write_immutable('requests', request['id'], task['code'], '.py'))
        self.e._write_immutable('requests', request['id'], request)
        state = self.e.get_state()
        state['tasks'][task['id']]['inflight'] = request
        self.e._persist(state)
        self.e.close()
        with patch('rules_engine.rules_worker.evaluate', side_effect=AssertionError('must not replay')):
            self.e = RulesEngine(self.root)
        task = self.e.get_state()['tasks']['minutes-main']
        self.assertNotIn('inflight', task)
        self.assertEqual(task['last_result']['status'], 'incomplete')
        self.assertTrue(task['last_result']['stale'])
        self.assertEqual(self.e.get_attempt(request['id'])['attempt']['snapshot']['code'], request['snapshot']['code'])

    def test_missing_draft_and_symlink_do_not_execute_or_overwrite(self):
        state = self.e.get_state()
        task = state['tasks']['tickets-main']
        path = Path(task['code_path'])
        original = path.read_text()
        path.unlink()
        refreshed = self.e.get_state()['tasks'][task['id']]
        self.assertIn('read_error', refreshed)
        with self.assertRaises(AppError) as caught:
            self.e.run({'task_id': task['id'], 'expected_revision': refreshed['revision'], 'mode': 'check'})
        self.assertEqual(caught.exception.code, 'draft_unreadable')
        outside = self.root / 'outside.py'
        outside.write_text('outside original')
        path.symlink_to(outside)
        state = self.e.get_state()
        with self.assertRaises(AppError):
            self.e.save({'expected_revision': state['revision'], 'task': {'id': task['id'], 'code': original}})
        self.assertEqual(outside.read_text(), 'outside original')

    def test_corrupt_state_is_not_reset_and_other_courses_untouched(self):
        sentinel = self.root / 'sql' / 'state.json'
        sentinel.parent.mkdir()
        sentinel.write_text('{"untouched":"SQL original"}')
        self.save('minutes-main', notes='rules only')
        self.assertEqual(sentinel.read_text(), '{"untouched":"SQL original"}')
        self.e.close()
        self.e.state_path.write_text('{broken rules state')
        with self.assertRaises(RuntimeError):
            RulesEngine(self.root)
        self.assertEqual(self.e.state_path.read_text(), '{broken rules state')
        self.assertEqual(sentinel.read_text(), '{"untouched":"SQL original"}')

    def test_attempt_corruption_is_detected_not_replaced_with_current_result(self):
        attempt = self.run_task('minutes-main')['attempt']
        path = self.e.root / 'attempts' / (attempt['id'] + '.json')
        altered = copy.deepcopy(attempt)
        altered['snapshot']['code'] = 'forged snapshot'
        path.write_text(json.dumps(altered))
        with self.assertRaises(AppError) as caught:
            self.e.get_attempt(attempt['id'])
        self.assertEqual(caught.exception.code, 'attempt_unavailable')
        self.assertEqual(json.loads(path.read_text())['snapshot']['code'], 'forged snapshot')

    def test_code_check_survives_readonly_refresh_but_manual_artifact_change_stales(self):
        self.save('batch-main', code=self.reference('batch-main'))
        attempt = self.run_task('batch-main')['attempt']
        for _ in range(2):
            self.assertEqual(self.e.bootstrap()['state']['tasks']['batch-main']['status'], 'passed')
        self.save('batch-main', notes='new stopping-condition explanation')
        task = self.e.get_state()['tasks']['batch-main']
        self.assertEqual(task['status'], 'needs_recheck')
        self.assertTrue(task['validation']['stale'])
        self.assertEqual(self.e.get_attempt(attempt['id'])['attempt'], attempt)

    def test_shutdown_cancels_real_infinite_run(self):
        self.e.timeout = 8
        self.save('minutes-main', code='def summarize(values):\n    while True:\n        pass\n')
        entered = threading.Event()
        real_evaluate = rules_worker.evaluate
        result = {}
        def marked(*args, **kwargs):
            entered.set()
            return real_evaluate(*args, **kwargs)
        def running():
            result['value'] = self.run_task('minutes-main')
        with patch('rules_engine.rules_worker.evaluate', side_effect=marked):
            thread = threading.Thread(target=running)
            thread.start()
            self.assertTrue(entered.wait(5))
            self.e.close()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result['value']['attempt']['status'], 'incomplete')
        with self.assertRaises(AppError):
            self.save('minutes-main', notes='cannot write after close')

    def test_custom_inputs_run_real_code_and_forms_are_separate(self):
        predictions = [
            {'case_id': 'custom-a', 'input_text': '[11, -2, 0]', 'prediction': {'total_minutes': 11, 'invalid_count': 1}},
            {'case_id': 'custom-b', 'input_text': '[]', 'prediction': {'total_minutes': 0, 'invalid_count': 0}},
            {'case_id': 'custom-c', 'input_text': '[true, 1.0, null]', 'prediction': {'total_minutes': 0, 'invalid_count': 3}},
            {'case_id': 'custom-d', 'input_text': '[-9, -4]', 'prediction': {'total_minutes': 0, 'invalid_count': 2}},
        ]
        self.save('minutes-main', predictions=predictions, contract='contract reasoning')
        first = self.run_task('minutes-main')['attempt']
        self.assertEqual(first['status'], 'passed')
        self.assertEqual(first['form_checks']['predictions']['status'], 'passed')
        actual = next(row for row in first['case_results'] if row['id'] == 'custom-c')
        self.assertEqual(actual['actual'], {'total_minutes': 0, 'invalid_count': 3})
        self.assertTrue(actual['repeat_consistent'])
        self.assertEqual(first['snapshot']['predictions'][2]['input_text'], '[true, 1.0, null]')
        predictions[0]['prediction']['total_minutes'] = 999
        self.save('minutes-main', predictions=predictions)
        second = self.run_task('minutes-main')['attempt']
        self.assertEqual(second['status'], 'passed')
        self.assertEqual(second['form_checks']['predictions']['status'], 'failed')
        self.assertEqual(second['form_checks']['contract']['status'], 'manual_review_required')
        self.assertFalse(second['understanding_verified'])
        self.assertEqual(self.e.get_attempt(first['id'])['attempt'], first)

    def test_invalid_custom_input_is_preserved_and_does_not_silently_pass(self):
        predictions = [{'case_id': 'custom-a', 'input_text': '[broken', 'prediction': {'total_minutes': 0}}]
        self.save('minutes-main', predictions=predictions)
        attempt = self.run_task('minutes-main')['attempt']
        self.assertNotEqual(attempt['status'], 'passed')
        self.assertTrue(attempt['custom_input_errors'])
        self.assertEqual(attempt['snapshot']['predictions'], predictions)
        self.assertEqual(attempt['form_checks']['predictions']['status'], 'incomplete')

    def test_reopening_task_preserves_definition_reference_exposure(self):
        tid = 'tickets-transfer'
        task = self.e.get_state()['tasks'][tid]
        self.e.help({'task_id': tid, 'expected_revision': task['revision'], 'level': 3})
        fresh = self.e.new_task({'expected_revision': self.e.get_state()['revision'], 'source_task_id': tid})['task']
        self.save(fresh['id'], code=self.reference(tid))
        attempt = self.run_task(fresh['id'])['attempt']
        self.assertFalse(attempt['snapshot']['answer_viewed'])
        self.assertTrue(attempt['snapshot']['reference_seen_for_definition'])
        self.assertTrue(attempt['assistance_at_finish']['reference_seen_for_definition'])

    def test_bootstrap_does_not_leak_reference_or_fill_artifacts(self):
        bootstrap = self.e.bootstrap()
        for definition in bootstrap['tasks']:
            self.assertNotIn('reference_code', definition)
            self.assertNotIn('hints', definition)
            for case in definition.get('public_cases', []):
                self.assertNotIn('expected', case)
        for task in bootstrap['state']['tasks'].values():
            self.assertEqual(task['contract'], '')
            self.assertEqual(task['predictions'], [])
            self.assertEqual(task['trace'], [])
            self.assertEqual(task['notes'], '')


if __name__ == '__main__':
    unittest.main()
