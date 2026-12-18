"""Independent acceptance checks of the Python pilot's actual behavior."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import AppError, LearningEngine, validate_csv
from runner import run_code


# Deliberately different from the displayed teaching answer: csv.reader and
# selected records rather than DictReader and incremental counters.
ALTERNATE_PRACTICE = '''import csv
def summarize_orders(csv_path):
    with open(csv_path, encoding="utf-8", newline="") as source:
        rows = csv.reader(source)
        keys = next(rows)
        records = [dict(zip(keys, row)) for row in rows]
    quantities = [int(row["quantity"]) for row in records if row["status"] == "confirmed"]
    return {"order_count": len(quantities), "unit_count": sum(quantities)}
'''
ALTERNATE_CHALLENGE = '''import csv
def summarize_large_orders(csv_path, minimum_qty):
    with open(csv_path, encoding="utf-8", newline="") as source:
        records = list(csv.DictReader(source))
    eligible = [int(row["quantity"]) for row in records
                if row["status"] == "confirmed" and int(row["quantity"]) >= minimum_qty]
    return {"order_count": len(eligible), "unit_count": sum(eligible)}
'''


class PilotAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.engine = LearningEngine(self.directory.name, timeout=0.8)

    def save_task(self, task_id='practice', **patch):
        state = self.engine.get_state()
        return self.engine.save({'expected_revision':state['revision'],
                                 'task':dict(id=task_id, **patch)})['state']

    def test_real_file_change_submit_then_reopen_preserves_stale_evidence(self):
        state = self.save_task(code=ALTERNATE_PRACTICE)
        practice = state['tasks']['practice']
        source = practice['files']['orders_demo.csv']
        changed = source.replace('A05,便签,5,confirmed', 'A05,便签,7,confirmed')
        self.assertNotEqual(source, changed)
        state = self.save_task(files={'orders_demo.csv':changed}, prediction={'order_count':'3','unit_count':'12'})
        path = Path(state['tasks']['practice']['paths']['orders_demo.csv'])
        self.assertEqual(path.read_text(), changed)
        run = self.engine.run('practice', 'run')['attempt']
        self.assertEqual(run['actual'], {'order_count':3,'unit_count':12})
        self.assertEqual(run['status'], 'passed')
        self.assertNotEqual(self.engine.get_state()['tasks']['practice']['status'], 'passed')
        submission = self.engine.run('practice', 'submit')['attempt']
        self.assertEqual(submission['status'], 'passed')
        self.assertGreater(len(submission['checks']), 4)
        saved_attempt = copy.deepcopy(self.engine.get_attempt(submission['id'])['attempt'])
        self.save_task(files={'orders_demo.csv':source})
        self.assertEqual(self.engine.get_state()['tasks']['practice']['status'], 'needs_recheck')
        reopened = LearningEngine(self.directory.name)
        self.assertEqual(reopened.get_state()['tasks']['practice']['files']['orders_demo.csv'], source)
        self.assertEqual(reopened.get_attempt(submission['id'])['attempt'], saved_attempt)
        self.assertEqual(saved_attempt['snapshot']['csv'], changed)

    def test_help_cannot_be_cleared_and_fresh_instance_keeps_old_history(self):
        old = self.engine.get_state()['tasks']['challenge-1']['code']
        self.engine.help('challenge-1', 'answer')
        self.assertEqual(self.engine.get_state()['tasks']['challenge-1']['code'], old)
        self.save_task('challenge-1', code=ALTERNATE_CHALLENGE,
                       answer_viewed=False, help_level=0, feedback_help=False)
        attempt = self.engine.run('challenge-1', 'submit')['attempt']
        self.assertEqual(attempt['status'], 'passed')
        self.assertTrue(attempt['help']['answer'])
        response = self.engine.new_task()
        new_id = response['task_id']
        self.assertNotEqual(new_id, 'challenge-1')
        self.assertTrue(response['state']['tasks']['challenge-1']['answer_viewed'])
        self.assertFalse(response['state']['tasks'][new_id]['answer_viewed'])
        self.assertNotEqual(response['state']['tasks'][new_id]['code'], ALTERNATE_CHALLENGE)
        self.assertNotEqual(response['state']['tasks'][new_id]['files']['orders_independent.csv'],
                            response['state']['tasks']['challenge-1']['files']['orders_independent.csv'])
        self.assertEqual(self.engine.get_attempt(attempt['id'])['attempt']['help'], attempt['help'])

    def test_hidden_cases_reject_fixed_values_even_from_empty_public_file(self):
        self.save_task(code='def summarize_orders(csv_path):\n    return {"order_count":0,"unit_count":0}\n',
                       selected_file='header_only.csv')
        self.assertEqual(self.engine.run('practice', 'run')['attempt']['status'], 'passed')
        submission = self.engine.run('practice', 'submit')['attempt']
        self.assertEqual(submission['status'], 'failed')
        for check in submission['checks']:
            self.assertNotIn('csv', check)
            self.assertNotIn('expected', check)
            self.assertNotIn('actual', check)

    def test_boundary_and_status_are_both_required_in_challenge(self):
        mutants = [
            ALTERNATE_CHALLENGE.replace('>= minimum_qty', '> minimum_qty'),
            ALTERNATE_CHALLENGE.replace('row["status"] == "confirmed" and ', ''),
        ]
        for code in mutants:
            with self.subTest(code=code):
                self.save_task('challenge-1', code=code)
                result = self.engine.run('challenge-1','submit')['attempt']
                self.assertEqual(result['status'],'failed')
                self.assertTrue(result['help']['feedback'])

    def test_invalid_csv_is_not_silently_zero_or_execution_success(self):
        invalid_files = [
            '',
            'order_id,item,quantity,status\nA,thing,two,confirmed\n',
            'order_id,item,quantity,status\nA,thing,1,confirmed\nA,thing,2,confirmed\n',
            'order_id,item,quantity,quantity\nA,thing,1,confirmed\n',
            '\ufefforder_id,item,quantity,status\n',
            'order_id,item,quantity,status\nA,"unfinished,1,confirmed\n',
        ]
        self.save_task(code=ALTERNATE_PRACTICE)
        for text in invalid_files:
            with self.subTest(text=text):
                self.save_task(files={'orders_demo.csv':text})
                result = self.engine.run('practice','submit')['attempt']
                self.assertEqual(result['status'],'input_invalid')
                self.assertIsNone(result['actual'])
        # Valid quoted comma and changed column order remain actual valid CSV.
        valid = 'status,quantity,item,order_id\nconfirmed,4,"刀,叉套装",Q1\n'
        self.save_task(files={'orders_demo.csv':valid})
        result = self.engine.run('practice','run')['attempt']
        self.assertEqual(result['actual'],{'order_count':1,'unit_count':4})
        self.assertEqual(result['status'],'passed')

    def test_learner_cannot_modify_input_and_still_pass(self):
        code = ALTERNATE_PRACTICE.replace('    return {',
            '    with open(csv_path,"a",encoding="utf-8") as changed:\n        changed.write("\\n")\n    return {')
        state = self.save_task(code=code)
        original = state['tasks']['practice']['files']['orders_demo.csv']
        attempt = self.engine.run('practice','run')['attempt']
        self.assertEqual(attempt['actual'], {'order_count':3,'unit_count':10})
        self.assertEqual(attempt['status'],'failed')
        self.assertFalse(attempt['input_unchanged'])
        # Execution uses a real immutable-attempt copy, so learner drafts survive.
        self.assertEqual(Path(state['tasks']['practice']['paths']['orders_demo.csv']).read_text(),original)

    def test_timeout_keeps_partial_output_and_does_not_count_as_wrong_answer(self):
        self.save_task(code='def summarize_orders(csv_path):\n    print("checkpoint-before-loop")\n    while True:\n        pass\n')
        attempt = self.engine.run('practice','submit')['attempt']
        self.assertEqual(attempt['status'],'incomplete')
        self.assertIn('checkpoint-before-loop',attempt['stdout'])
        self.assertNotEqual(self.engine.get_state()['tasks']['practice']['status'],'passed')

    def test_stale_save_is_rejected_without_losing_newer_draft(self):
        stale = self.engine.get_state()['revision']
        newer = ALTERNATE_PRACTICE+'\n# Saved newer version\n'
        self.save_task(code=newer)
        with self.assertRaises(AppError) as caught:
            self.engine.save({'expected_revision':stale,'task':{'id':'practice','code':'old'}})
        self.assertEqual(caught.exception.status,409)
        self.assertEqual(self.engine.get_state()['tasks']['practice']['code'],newer)

    def test_external_file_edit_is_observed_without_overwriting_it(self):
        state = self.save_task(code=ALTERNATE_PRACTICE)
        task = state['tasks']['practice']
        path = Path(task['paths']['orders_demo.csv'])
        replacement = 'order_id,item,quantity,status\nX01,new,12,confirmed\n'
        path.write_text(replacement,encoding='utf-8')
        attempt = self.engine.run('practice','run')['attempt']
        self.assertEqual(attempt['actual'],{'order_count':1,'unit_count':12})
        self.assertEqual(attempt['snapshot']['csv'],replacement)
        self.assertEqual(path.read_text(),replacement)

    def test_edit_during_real_execution_keeps_new_draft_and_marks_old_result_stale(self):
        marker = Path(self.directory.name) / 'execution_started.txt'
        slow_code = ALTERNATE_PRACTICE.replace(
            'def summarize_orders(csv_path):\n',
            'def summarize_orders(csv_path):\n'
            '    import time\n'
            '    from pathlib import Path\n'
            '    Path(' + repr(str(marker)) + ').write_text("started")\n'
            '    time.sleep(0.3)\n')
        initial = self.save_task(code=slow_code)
        initial_csv = initial['tasks']['practice']['files']['orders_demo.csv']
        results, errors = [], []
        def execute():
            try:
                results.append(self.engine.run('practice','run'))
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=execute)
        thread.start()
        deadline = time.monotonic()+2
        while not marker.exists() and time.monotonic()<deadline:
            time.sleep(0.005)
        self.assertTrue(marker.exists(), 'Actual learner subprocess did not start')
        changed_csv = initial_csv.replace('A05,便签,5,confirmed','A05,便签,7,confirmed')
        self.save_task(code=ALTERNATE_PRACTICE, files={'orders_demo.csv':changed_csv})
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors, errors)
        self.assertEqual(len(results),1)
        attempt = results[0]['attempt']
        self.assertTrue(attempt['stale'])
        self.assertEqual(attempt['actual'],{'order_count':3,'unit_count':10})
        self.assertEqual(attempt['snapshot']['code'],slow_code)
        current = self.engine.get_state()['tasks']['practice']
        self.assertEqual(current['code'],ALTERNATE_PRACTICE)
        self.assertEqual(current['files']['orders_demo.csv'],changed_csv)
        self.assertEqual(current['status'],'needs_recheck')


if __name__ == '__main__':
    unittest.main()
