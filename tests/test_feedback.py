"""Feedback storage contracts; these tests do not supply human calibration data."""
import concurrent.futures
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

from engine import AppError
from feedback import FeedbackStore, MAX_TEXT


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = FeedbackStore(self.root)
        self.payload = {'course':'python','context':{'stage':'practice','task_id':'practice','revision':2,'draft_version':1},
                        'category':'instruction','expected_action':'我想知道下一步该运行还是提交。',
                        'observed':'页面有两个按钮。','question':'先选哪一个？','reported_by':'learner',
                        'app_version':'3.4.0-b5'}

    def tearDown(self):
        self.temp.cleanup()

    def test_append_reopen_filter_and_export_do_not_change_courses(self):
        sentinels = {}
        for relative in ('state.json','sql/state.json','docker/state.json'):
            path = self.root/relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('course state remains byte-identical', encoding='utf-8')
            sentinels[path] = path.read_bytes()
        first = self.store.record(self.payload)
        second_payload = copy.deepcopy(self.payload)
        second_payload.update(course='sql', reported_by='developer', category='operation')
        second = self.store.record(second_payload)
        self.assertFalse(first['duplicate'])
        self.assertNotEqual(first['entry']['id'], second['entry']['id'])
        self.assertEqual(str(uuid.UUID(first['entry']['id'])), first['entry']['id'])
        reopened = FeedbackStore(self.root)
        self.assertEqual(reopened.list_entries('sql')['entries'], [second['entry']])
        exported = reopened.export()
        self.assertEqual(exported['schema_version'], 1)
        self.assertEqual(len(exported['entries']), 2)
        self.assertEqual(exported['unreadable_count'], 0)
        for entry in exported['entries']:
            self.assertEqual(entry['source'], 'self_report')
            self.assertNotIn('passed', entry)
            self.assertNotIn('human_calibration_completed', entry)
        self.assertIn('未经核验', exported['notice'])
        self.assertEqual(second['entry']['reported_by'], 'developer')
        for path, original in sentinels.items():
            self.assertEqual(path.read_bytes(), original)

    def test_same_client_event_is_idempotent_and_different_payload_conflicts(self):
        payload = {**self.payload, 'client_event_id':str(uuid.uuid4())}
        first = self.store.record(payload)
        again = FeedbackStore(self.root).record(payload)
        self.assertEqual(again['entry'], first['entry'])
        self.assertTrue(again['duplicate'])
        with self.assertRaises(AppError) as caught:
            self.store.record({**payload, 'observed':'这次文字不同。'})
        self.assertEqual((caught.exception.code, caught.exception.status), ('feedback_conflict',409))
        self.assertEqual(self.store.list_entries()['entries'], [first['entry']])

    def test_redacted_payloads_still_have_distinct_idempotency_fingerprints(self):
        payload = {**self.payload, 'client_event_id':str(uuid.uuid4()), 'observed':'password=first-secret'}
        self.store.record(payload)
        with self.assertRaises(AppError) as caught:
            self.store.record({**payload, 'observed':'password=second-secret'})
        self.assertEqual(caught.exception.code, 'feedback_conflict')

    def test_credential_syntax_is_removed_before_disk_and_export(self):
        secrets = ['password-value-123','api-key-value-456','token-value-789','bearer-value-987','uri-pass-654',
                   'sk-abcdefghijklmnopqrstuvwxy','env-secret-741','json-secret-852']
        observed = ('password="password-value-123" api_key=api-key-value-456 token:token-value-789 '
                    'Authorization: Bearer bearer-value-987 postgres://learner:uri-pass-654@db/lab '
                    'sk-abcdefghijklmnopqrstuvwxy LAB_DB_PASSWORD=env-secret-741 '
                    '{"api_key": "json-secret-852"}')
        result = self.store.record({**self.payload,'observed':observed})
        self.assertTrue(result['entry']['redactions_applied'])
        stored = '\n'.join(path.read_text() for path in self.store.entries_path.glob('*.json'))
        exported = json.dumps(self.store.export(), ensure_ascii=False)
        for secret in secrets:
            self.assertNotIn(secret, stored)
            self.assertNotIn(secret, exported)
        self.assertNotIn('payload_digest', exported)
        self.assertNotIn(str(self.root), exported)

    def test_expanding_redaction_does_not_make_maximum_input_unreadable(self):
        observed = ('pwd=x ' * 700)[:MAX_TEXT]
        created = self.store.record({**self.payload, 'observed':observed})['entry']
        listed = self.store.list_entries()
        self.assertEqual(listed['unreadable_count'], 0)
        self.assertEqual(listed['entries'], [created])

    def test_validation_rejects_nested_unknown_paths_secrets_and_bad_types(self):
        cases = [
            {'secret':'must-not-store'}, {'token':'must-not-store'}, {'path':'/tmp/private'},
            {'source':'verified_human'}, {'course':'unknown'}, {'reported_by':'verified_learner'},
            {'category':'mastery'}, {'client_event_id':'../not-a-uuid'},
            {'expected_action':[]}, {'observed':'x'*(MAX_TEXT+1)}, {'question':'\x00'},
            {'context':{'stage':'practice','path':'/tmp/private'}},
            {'context':{'stage':'practice','secret':'must-not-store'}},
            {'context':{'stage':'practice','token':'must-not-store'}},
            {'context':{'stage':'practice','task_id':{'nested':'data'}}},
            {'context':{'stage':'/tmp/private'}},
            {'context':{'stage':'practice','task_id':'C:\\private\\file'}},
            {'context':{'stage':'practice','revision':True}},
            {'context':{'stage':'practice','draft_version':-1}},
            {'context':{'stage':'practice','revision':2**53}},
            {'expected_action':' ','observed':'\n','question':'\t'},
        ]
        for patch_payload in cases:
            with self.subTest(payload=patch_payload):
                with self.assertRaises(AppError) as caught:
                    self.store.record({**self.payload, **patch_payload})
                self.assertEqual(caught.exception.code, 'feedback_invalid')
        self.assertEqual(self.store.list_entries()['entries'], [])
        self.assertFalse(self.store.entries_path.exists())

    def test_bad_record_is_isolated_and_never_overwritten_on_retry(self):
        event = str(uuid.uuid4())
        self.store.record({**self.payload, 'client_event_id':event})
        bad = self.store.entries_path/('event-'+event+'.json')
        raw = b'{incomplete original record'
        bad.write_bytes(raw)
        good = self.store.record(self.payload)['entry']
        listed = self.store.list_entries()
        self.assertEqual(listed['entries'], [good])
        self.assertEqual(listed['unreadable_count'], 1)
        with self.assertRaises(AppError) as caught:
            self.store.record({**self.payload, 'client_event_id':event})
        self.assertEqual(caught.exception.code, 'feedback_record_unavailable')
        self.assertEqual(bad.read_bytes(), raw)
        self.assertEqual(self.store.export()['unreadable_count'], 1)

    def test_unknown_fields_in_stored_record_do_not_escape_to_export(self):
        self.store.record(self.payload)
        path = next(self.store.entries_path.glob('*.json'))
        stored = json.loads(path.read_text())
        stored['entry']['secret'] = 'external-secret'
        path.write_text(json.dumps(stored))
        exported = self.store.export()
        self.assertEqual(exported['unreadable_count'], 1)
        self.assertEqual(exported['entries'], [])
        self.assertNotIn('external-secret', json.dumps(exported))

    def test_deeply_nested_corrupt_json_is_isolated_from_valid_records(self):
        created = self.store.record(self.payload)['entry']
        bad = self.store.entries_path/'bad.json'
        raw = '['*2000 + '0' + ']'*2000
        bad.write_text(raw)
        exported = self.store.export()
        self.assertEqual(exported['entries'], [created])
        self.assertEqual(exported['unreadable_count'], 1)
        self.assertEqual(bad.read_text(), raw)

    def test_threads_and_multiple_store_instances_keep_every_unique_record(self):
        def record(index):
            return FeedbackStore(self.root).record({**self.payload,'observed':f'第{index}次观察'})['entry']
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            entries = list(pool.map(record, range(32)))
        self.assertEqual(len({entry['id'] for entry in entries}), 32)
        self.assertEqual(len(self.store.list_entries()['entries']), 32)
        self.assertEqual(self.store.list_entries()['unreadable_count'], 0)

    def test_concurrent_processes_publish_one_complete_idempotent_record(self):
        event = str(uuid.uuid4())
        payload = json.dumps({**self.payload, 'client_event_id':event}, ensure_ascii=False)
        script = ('import json,sys\nfrom feedback import FeedbackStore\n'
                  'print(json.dumps(FeedbackStore(sys.argv[1]).record(json.loads(sys.argv[2]))))\n')
        processes = [subprocess.Popen([sys.executable,'-c',script,str(self.root),payload],
                                      cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) for _ in range(5)]
        results = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            results.append(json.loads(stdout))
        self.assertEqual(sum(not result['duplicate'] for result in results), 1)
        self.assertEqual(len({result['entry']['id'] for result in results}), 1)
        self.assertEqual(len(self.store.list_entries()['entries']), 1)

    def test_write_failure_is_reported_without_publishing_partial_record(self):
        with patch('feedback.os.link', side_effect=PermissionError('test-only denied destination')):
            with self.assertRaises(AppError) as caught:
                self.store.record(self.payload)
        self.assertEqual((caught.exception.code, caught.exception.status), ('feedback_write_failed',503))
        self.assertEqual(self.store.list_entries()['entries'], [])
        self.assertEqual(list(self.store.entries_path.iterdir()), [])

    def test_read_failure_is_local_to_feedback_and_does_not_overwrite(self):
        created = self.store.record(self.payload)['entry']
        with patch.object(Path, 'iterdir', side_effect=PermissionError('test-only denied directory')):
            with self.assertRaises(AppError) as caught:
                self.store.list_entries()
        self.assertEqual((caught.exception.code, caught.exception.status), ('feedback_read_failed',503))
        self.assertEqual(self.store.list_entries()['entries'], [created])

    def test_store_and_record_symlinks_are_not_followed(self):
        outside = self.root/'outside'
        outside.mkdir()
        self.store.root.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(AppError):
            self.store.record(self.payload)
        self.assertEqual(list(outside.iterdir()), [])
        self.store.root.unlink()
        self.store.record(self.payload)
        target = outside/'private.json'
        target.write_text('secret original bytes')
        link = self.store.entries_path/('entry-'+str(uuid.uuid4())+'.json')
        link.symlink_to(target)
        self.assertEqual(self.store.export()['unreadable_count'], 1)
        self.assertEqual(target.read_text(), 'secret original bytes')


if __name__ == '__main__':
    unittest.main()
