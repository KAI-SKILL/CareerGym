"""State/evidence and teaching-integration regressions using real SQLite."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sql_engine import SqlEngine
from sql_executor import execute_query
import sql_lesson


class SqlEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.engine=SqlEngine(self.root)

    def tearDown(self):
        self.engine.close();self.temp.cleanup()

    def save(self,tid,**kwargs):
        return self.engine.save({'expected_revision':self.engine.get_state()['revision'],
                                 'task':{'id':tid,**kwargs}})['state']

    def test_all_fourteen_teaching_references_pass_actual_multiinput_execution(self):
        self.assertEqual(len(sql_lesson.STEPS),14)
        for step in sql_lesson.STEPS:
            with self.subTest(step=step['id']):
                tid=step['id'];self.save(tid,sql=sql_lesson.REFERENCES[tid])
                if step['kind']=='construction':
                    self.save(tid,prediction='先按客户累计，再筛选。',prediction_submitted=True,
                              explanation='应比较客户累计额，不能先删除金额较小的明细。')
                result=self.engine.run(tid,'submit')['attempt']
                self.assertEqual(result['status'],'passed',result)
                self.assertTrue(all(c['status']=='passed' for c in result['checks']))
                self.assertGreater(len(result['checks']),1)

    def test_real_query_execution_with_overlapping_save_keeps_new_draft_and_old_evidence(self):
        old_sql='WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<20000) SELECT sum(x) AS total FROM n ORDER BY total;'
        new_sql=sql_lesson.REFERENCES['report']
        self.save('report',sql=old_sql)
        entered=threading.Event();resume=threading.Event();result={}
        # Synchronize at the execution boundary, then run the unmodified real
        # SQLite query. No returned database result is mocked.
        def synchronized(*args,**kwargs):
            entered.set();self.assertTrue(resume.wait(5));return execute_query(*args,**kwargs)
        def running():
            try:result['value']=self.engine.run('report','run')
            except BaseException as exc:result['error']=exc
        with patch('sql_engine.execute_query',side_effect=synchronized):
            thread=threading.Thread(target=running);thread.start()
            self.assertTrue(entered.wait(5))
            self.save('report',sql=new_sql)
            resume.set();thread.join(5)
        self.assertFalse(thread.is_alive());self.assertNotIn('error',result)
        attempt=result['value']['attempt']
        self.assertEqual(attempt['snapshot']['sql'],old_sql)
        self.assertEqual(attempt['actual']['rows'],[[200010000]])
        self.assertTrue(attempt['stale'])
        reopened=SqlEngine(self.root)
        self.assertEqual(reopened.get_state()['tasks']['report']['sql'],new_sql)
        self.assertEqual(reopened.get_state()['tasks']['report']['status'],'needs_recheck')
        self.assertEqual(reopened.get_attempt(attempt['id'])['attempt']['snapshot']['sql'],old_sql)
        reopened.close()

    def test_missing_database_and_modified_database_are_incomplete_not_cached_success(self):
        self.save('report',sql=sql_lesson.REFERENCES['report'])
        path=Path(self.engine.bootstrap()['snapshots']['base']['path'])
        original=path.read_bytes();path.unlink()
        a=self.engine.run('report')['attempt']
        self.assertEqual(a['status'],'incomplete');self.assertIsNone(a['actual'])
        path.write_bytes(original)
        with sqlite3.connect(path) as conn:
            conn.execute("UPDATE customers SET name='changed' WHERE customer_id=1")
        a=self.engine.run('report')['attempt']
        self.assertEqual(a['status'],'incomplete');self.assertEqual(a['error']['type'],'SnapshotUnavailable')
        with self.assertRaises(RuntimeError):SqlEngine(self.root)

    def test_prediction_history_is_per_snapshot_and_does_not_claim_all_variants(self):
        self.save('robustness',sql=sql_lesson.REFERENCES['robustness'],prediction='原始四位客户',prediction_submitted=True)
        self.save('robustness',snapshot_id='paid105')
        task=self.engine.get_state()['tasks']['robustness']
        self.assertFalse(task['prediction_submitted'])
        self.save('robustness',prediction='陈记会多一单',prediction_submitted=True,explanation='SQL口径不变，只需重新执行。')
        a=self.engine.run('robustness','submit')['attempt']
        self.assertEqual(a['status'],'passed')
        self.assertEqual(a['prediction_activity']['submitted_snapshot_ids'],['base','paid105'])
        self.assertFalse(a['prediction_activity']['all_variants_submitted'])
        self.assertEqual(len(a['prediction_activity']['history']),2)
        self.assertFalse(a['explanation_verified'])

    def test_new_instances_keep_empty_drafts_and_bounded_new_amounts(self):
        self.save('build-B',sql='SELECT 1;',prediction='保留这一条预测',prediction_submitted=True)
        self.engine.help('build-B',3)
        ids=[]
        for _ in range(4):
            response=self.engine.new_task();tid=response['task_id'];ids.append(tid)
            task=response['state']['tasks'][tid]
            self.assertEqual(task['sql'],'');self.assertEqual(task['help_level'],0)
            self.assertFalse(task['answer_viewed']);self.assertFalse(task['prediction_submitted'])
            self.assertLessEqual(task['threshold'],100000)
        self.assertEqual(ids[0],'build-C');self.assertEqual(len(set(ids)),4)
        b=self.engine.get_state()['tasks']['build-B']
        self.assertEqual(b['sql'],'SELECT 1;');self.assertTrue(b['answer_viewed'])
        self.assertEqual(len(b['prediction_history']),1)

    def test_shutdown_cancels_a_real_pending_query_and_saves_incomplete_evidence(self):
        self.save('report',sql='WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT sum(x) FROM n ORDER BY 1;')
        entered=threading.Event();resume=threading.Event();holder={}
        def synchronized(*args,**kwargs):
            entered.set();resume.wait(5);return execute_query(*args,**kwargs)
        with patch('sql_engine.execute_query',side_effect=synchronized):
            thread=threading.Thread(target=lambda:holder.update(self.engine.run('report')))
            thread.start();self.assertTrue(entered.wait(5));self.engine.close();resume.set();thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(holder['attempt']['status'],'incomplete')
        self.assertEqual(holder['attempt']['error']['type'],'Cancelled')
        reopened=SqlEngine(self.root)
        self.assertEqual(reopened.get_attempt(holder['attempt']['id'])['attempt']['status'],'incomplete')
        reopened.close()

    def test_export_contains_immutable_history_not_later_draft(self):
        old=sql_lesson.REFERENCES['report'];self.save('report',sql=old)
        a=self.engine.run('report','submit')['attempt']
        self.save('report',sql=old+'\n-- Later edit')
        exported=self.engine.export()
        self.assertEqual(exported['attempts'][0]['id'],a['id'])
        self.assertEqual(exported['attempts'][0]['snapshot']['sql'],old)
        self.assertTrue(exported['state']['tasks']['report']['sql'].endswith('-- Later edit'))
        json.dumps(exported,ensure_ascii=False)


if __name__=='__main__':unittest.main()
