"""Independent SQL acceptance: actual database execution, independent hand totals.

No production reference query or expected-result generator is imported here.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import AppError
from sql_engine import SqlEngine


COLUMNS = ['customer_id', 'name', 'paid_orders', 'revenue_cents']
BASE_ROWS = [[1, '阿林店', 2, 4700], [2, '阿莫店', 1, 3500],
             [3, '陈记', 0, 0], [4, '吴记', 0, 0]]
B_ROWS = [[1, '阿林店', 2, 4000], [2, '阿莫店', 1, 3000],
          [3, '陈记', 1, 1600], [4, '吴记', 0, 0]]
C_ROWS = [[11, '松柏店', 2, 4500], [12, '海湾店', 2, 8500],
          [13, '星辰店', 1, 1600], [14, '新桥店', 0, 0]]

REPORT = """SELECT c.customer_id, c.name,
       COUNT(DISTINCT o.order_id) AS paid_orders,
       COALESCE(SUM(i.qty * i.unit_price_cents), 0) AS revenue_cents
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status = 'paid'
LEFT JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY c.customer_id, c.name
ORDER BY c.customer_id;"""

PREAGGREGATED = """WITH per_order AS (
 SELECT o.customer_id, o.order_id, SUM(i.qty*i.unit_price_cents) AS total
 FROM orders o JOIN order_items i ON i.order_id=o.order_id
 WHERE o.status='paid' GROUP BY o.customer_id,o.order_id
)
SELECT c.customer_id,c.name,COUNT(p.order_id) AS paid_orders,
       COALESCE(SUM(p.total),0) AS revenue_cents
FROM customers c LEFT JOIN per_order p ON p.customer_id=c.customer_id
GROUP BY c.customer_id,c.name ORDER BY c.customer_id;"""

CORRELATED = """SELECT c.customer_id,c.name,
 (SELECT COUNT(*) FROM orders o
  WHERE o.customer_id=c.customer_id AND o.status='paid') AS paid_orders,
 COALESCE((SELECT SUM(i.qty*i.unit_price_cents)
   FROM orders o JOIN order_items i ON o.order_id=i.order_id
   WHERE o.customer_id=c.customer_id AND o.status='paid'),0) AS revenue_cents
FROM customers c ORDER BY c.customer_id;"""

BUILD = REPORT.replace('ORDER BY c.customer_id;',
    'HAVING COALESCE(SUM(i.qty * i.unit_price_cents), 0) >= :threshold\nORDER BY c.customer_id;')
BUILD_OUTER = 'WITH summary AS (' + PREAGGREGATED.rstrip(';') + ")\nSELECT customer_id,name,paid_orders,revenue_cents FROM summary WHERE revenue_cents>=:threshold ORDER BY customer_id;"


class SqlAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='sql-acceptance-')
        self.root = Path(self.temp.name)
        self.engine = SqlEngine(self.root)

    def tearDown(self):
        self.engine.close()
        self.temp.cleanup()

    def state(self):
        return self.engine.bootstrap()['state']

    def save(self, task_id, **changes):
        return self.engine.save({'expected_revision': self.state()['revision'],
            'task': {'id': task_id, **changes}})['state']

    def prepare(self, task_id, sql, threshold=None, **changes):
        if threshold is not None:
            changes['threshold'] = threshold
        self.save(task_id, sql=sql, **changes)
        if self.state()['tasks'][task_id]['kind'] == 'construction':
            self.save(task_id, prediction='这是测试者的手算预测，允许与实际结果不同。',
                prediction_submitted=True,
                explanation='阈值针对客户总额；先筛明细会丢掉由多笔小金额累计的客户。')

    def run_query(self, task_id, sql, mode='run', **changes):
        self.prepare(task_id, sql, **changes)
        return self.engine.run(task_id, mode)['attempt']

    def assert_table(self, actual, rows, columns=COLUMNS):
        self.assertEqual(actual['columns'], columns)
        self.assertEqual(actual['rows'], rows)
        for row in actual['rows']:
            for i, field in enumerate(columns):
                if field in {'customer_id', 'paid_orders', 'revenue_cents'}:
                    self.assertIs(type(row[i]), int)

    def test_baseline_real_tables_and_independent_hand_total(self):
        boot = self.engine.bootstrap()
        tables = boot['snapshots']['base']['tables']
        self.assertEqual({k:len(v['rows']) for k,v in tables.items()},
            {'customers':4, 'orders':5, 'order_items':8})
        self.assertIsNone(tables['customers']['rows'][2][2])
        self.assertTrue(boot['environment'])
        a = self.run_query('report', REPORT)
        self.assert_table(a['actual'], BASE_ROWS)
        self.assertNotEqual(self.state()['tasks']['report']['status'], 'passed')
        self.assertEqual(sum(r[3] for r in a['actual']['rows']),8200)

    def test_bootstrap_does_not_prefill_construction_or_disclose_final_query(self):
        boot = self.engine.bootstrap()
        task = boot['state']['tasks']['build-B']
        self.assertEqual(task['sql'], '')
        self.assertFalse(task['prediction_submitted'])
        public = json.dumps(boot['lesson'],ensure_ascii=False)
        self.assertNotIn(REPORT,public)
        self.assertNotIn('REFERENCES',boot['lesson'])
        for snap in boot['snapshots'].values():
            self.assertNotIn('expected',snap)

    def test_three_equivalent_report_structures_pass_real_multisnapshot_checks(self):
        for label, sql in [('direct',REPORT),('preaggregate',PREAGGREGATED),('correlated',CORRELATED)]:
            with self.subTest(label=label):
                a = self.run_query('robustness',sql,'submit')
                self.assertEqual(a['status'],'passed',a)
                self.assertEqual(a['evidence_kind'],'existing_query_robustness')
                self.assertGreaterEqual(len(a['checks']),7)
                self.assertNotIn('C',[c.get('snapshot_id') for c in a['checks']],
                    'The future blank C instance must not be exposed by report checks.')
                visible=self.engine.bootstrap()['snapshots']
                self.assertNotIn('C',visible)
                self.assertFalse(any(sid.startswith('H-') for sid in visible))

    def test_all_six_data_changes_have_exact_independent_expected_results(self):
        expected = {}
        expected['paid105'] = copy.deepcopy(BASE_ROWS); expected['paid105'][2][2:] = [1,1600]
        expected['cancel101'] = copy.deepcopy(BASE_ROWS); expected['cancel101'][0][2:] = [1,1200]
        expected['split_item'] = copy.deepcopy(BASE_ROWS)
        expected['same_name'] = copy.deepcopy(BASE_ROWS); expected['same_name'][1][1] = '阿林店'
        expected['all_pending'] = [[r[0],r[1],0,0] for r in BASE_ROWS]
        expected['new_customer'] = copy.deepcopy(BASE_ROWS)+[[5,'新店',0,0]]
        for snapshot_id, rows in expected.items():
            with self.subTest(snapshot=snapshot_id):
                a = self.run_query('robustness',REPORT,snapshot_id=snapshot_id)
                self.assert_table(a['actual'],rows)
                self.assertEqual(a['snapshot']['snapshot_id'],snapshot_id)

    def test_eight_distinct_wrong_report_queries_are_rejected_by_actual_data(self):
        fixed = """SELECT 1 AS customer_id,'阿林店' AS name,2 AS paid_orders,4700 AS revenue_cents
UNION ALL SELECT 2,'阿莫店',1,3500 UNION ALL SELECT 3,'陈记',0,0
UNION ALL SELECT 4,'吴记',0,0 ORDER BY customer_id;"""
        bad = {
          'fixed_four_rows':fixed,
          'inner_join_drops_zero':REPORT.replace('LEFT JOIN','JOIN'),
          'count_star':REPORT.replace('COUNT(DISTINCT o.order_id)','COUNT(*)'),
          'duplicate_orders':REPORT.replace('COUNT(DISTINCT o.order_id)','COUNT(o.order_id)'),
          'deduplicate_equal_amounts':REPORT.replace('SUM(i.qty * i.unit_price_cents)','SUM(DISTINCT i.qty * i.unit_price_cents)'),
          'group_only_by_name':REPORT.replace('GROUP BY c.customer_id, c.name','GROUP BY c.name'),
          'wrong_join_key':REPORT.replace('i.order_id = o.order_id','i.order_id = o.customer_id'),
          'include_unpaid':REPORT.replace(" AND o.status = 'paid'",''),
        }
        for label, sql in bad.items():
            with self.subTest(label=label):
                a=self.run_query('robustness',sql,'submit')
                self.assertEqual(a['status'],'failed',a)
                self.assertTrue(any(c['status']=='failed' for c in a['checks']),a)

    def test_B_and_C_thresholds_match_hand_tables_including_empty_column_names(self):
        for threshold in [0,1600,3000,4000,4001]:
            a=self.run_query('build-B',BUILD,threshold=threshold)
            self.assert_table(a['actual'],[r for r in B_ROWS if r[3]>=threshold])
        created=self.engine.new_task(); cid=created['task_id']
        self.assertEqual(created['state']['tasks'][cid]['snapshot_id'],'C')
        self.assertEqual(created['state']['tasks'][cid]['sql'],'')
        for threshold in [0,1600,4500,8500,8501]:
            a=self.run_query(cid,BUILD_OUTER,threshold=threshold)
            self.assert_table(a['actual'],[r for r in C_ROWS if r[3]>=threshold])
        a=self.engine.run(cid,'submit')['attempt']
        self.assertEqual(a['status'],'passed',a)
        self.assertEqual(a['evidence_kind'],'new_query_construction')
        self.assertGreaterEqual(len(a['checks']),5)

    def test_new_requirement_counterexamples_fail(self):
        line_filter=REPORT.replace('GROUP BY c.customer_id, c.name',
            'WHERE i.qty * i.unit_price_cents >= :threshold\nGROUP BY c.customer_id, c.name')
        hardcoded_ids=BUILD.replace('GROUP BY c.customer_id, c.name',
            'WHERE c.customer_id IN (1,2)\nGROUP BY c.customer_id, c.name')
        bad={'strict_greater':BUILD.replace('>= :threshold','> :threshold'),
             'per_line_threshold':line_filter,
             'hardcoded_3000':BUILD.replace(':threshold','3000'),
             'hardcoded_customer_ids':hardcoded_ids,
             'zero_threshold_drops_clients':BUILD.replace('LEFT JOIN','JOIN')}
        for label,sql in bad.items():
            with self.subTest(label=label):
                a=self.run_query('build-B',sql,'submit',threshold=3000)
                self.assertEqual(a['status'],'failed',a)

    def test_construction_requires_submitted_prediction_and_new_parameter_reprediction(self):
        self.save('build-B',sql=BUILD)
        with self.assertRaises(AppError): self.engine.run('build-B','run')
        self.save('build-B',prediction='错误预测：没有客户达到阈值',prediction_submitted=True)
        a=self.engine.run('build-B','run')['attempt']
        self.assertEqual(a['status'],'passed',a)
        self.assertEqual(a['snapshot']['prediction'],'错误预测：没有客户达到阈值')
        with self.assertRaises(AppError): self.engine.run('build-B','submit')
        self.save('build-B',threshold=0)
        with self.assertRaises(AppError): self.engine.run('build-B','run')
        self.save('build-B',prediction='新预测：所有客户',prediction_submitted=True,
                  explanation='客户总额必须先算出来再按门槛筛。')
        self.assert_table(self.engine.run('build-B','run')['attempt']['actual'],B_ROWS)
        self.assertGreaterEqual(len(self.state()['tasks']['build-B']['prediction_history']),2)

    def test_help_is_monotonic_draft_untouched_and_new_C_has_separate_history(self):
        draft='-- unfinished\nSELECT customer_id FROM customers ORDER BY customer_id;'
        self.save('build-B',sql=draft)
        helped=self.engine.help('build-B',3)
        self.assertTrue(helped['state']['tasks']['build-B']['answer_viewed'])
        self.assertEqual(helped['state']['tasks']['build-B']['sql'],draft)
        self.assertTrue(helped['content']['sql'])
        try:self.save('build-B',answer_viewed=False,help_level=0,feedback_help=False)
        except AppError:pass
        self.assertTrue(self.state()['tasks']['build-B']['answer_viewed'])
        self.prepare('build-B',BUILD)
        attempted=self.engine.run('build-B','submit')['attempt']
        created=self.engine.new_task();cid=created['task_id'];state=created['state']
        self.assertEqual(state['tasks'][cid]['sql'],'')
        self.assertFalse(state['tasks'][cid]['answer_viewed'])
        self.assertEqual(state['tasks'][cid]['help_level'],0)
        self.assertTrue(state['tasks']['build-B']['answer_viewed'])
        self.assertEqual(self.engine.get_attempt(attempted['id'])['attempt']['snapshot']['answer_viewed'],True)

    def test_save_conflict_reopen_and_stale_evidence_preserve_original_attempt(self):
        self.prepare('report',REPORT)
        before=self.engine.run('report','submit')['attempt']
        old_state=self.state()
        changed=REPORT+'\n-- new learner draft\n'
        state=self.save('report',sql=changed)
        self.assertEqual(state['tasks']['report']['status'],'needs_recheck')
        with self.assertRaises(AppError) as caught:
            self.engine.save({'expected_revision':old_state['revision'],'task':{'id':'report','sql':'SELECT 1;'}})
        self.assertEqual(caught.exception.status,409)
        self.engine.close();self.engine=SqlEngine(self.root)
        self.assertEqual(self.state()['tasks']['report']['sql'],changed)
        self.assertEqual(self.state()['tasks']['report']['status'],'needs_recheck')
        original=self.engine.get_attempt(before['id'])['attempt']
        self.assertEqual(original['snapshot']['sql'],REPORT)
        self.assertEqual(original['status'],'passed')

    def test_readonly_engine_denies_writes_attach_pragma_extension_and_multistatement(self):
        before=self.engine.bootstrap()['snapshots']['base']['tables']
        attacks=["DELETE FROM customers;", "UPDATE orders SET status='paid';",
          "DROP TABLE customers;", "PRAGMA writable_schema=ON;",
          "ATTACH DATABASE ':memory:' AS x;", "SELECT load_extension('missing');",
          "SELECT customer_id FROM customers; DELETE FROM customers;",
          "WITH chosen AS (SELECT 1) DELETE FROM orders;"]
        for sql in attacks:
            with self.subTest(sql=sql):
                a=self.run_query('report',sql)
                self.assertNotEqual(a['status'],'passed',a)
                self.assertIsNotNone(a['error'],a)
        after=self.engine.bootstrap()['snapshots']['base']['tables']
        self.assertEqual(after,before)
        self.assert_table(self.run_query('report',CORRELATED)['actual'],BASE_ROWS)

    def test_invalid_parameter_save_is_atomic_and_preserves_existing_draft(self):
        self.save('build-B',sql='-- my saved draft',prediction='我的预测')
        before=self.state()
        for invalid in [-1,100001,True,3.5,'3000']:
            with self.subTest(threshold=invalid):
                with self.assertRaises(AppError):
                    self.engine.save({'expected_revision':before['revision'],
                        'task':{'id':'build-B','sql':'-- should not overwrite',
                                'threshold':invalid}})
                after=self.state()
                self.assertEqual(after['revision'],before['revision'])
                self.assertEqual(after['tasks']['build-B'],before['tasks']['build-B'])

    def test_shape_null_integer_and_order_checks_do_not_accept_lookalike_results(self):
        bad={
          'float_instead_of_integer':REPORT.replace('COUNT(DISTINCT o.order_id) AS','1.0 * COUNT(DISTINCT o.order_id) AS'),
          'null_instead_of_zero':REPORT.replace('COALESCE(SUM(i.qty * i.unit_price_cents), 0)','SUM(i.qty * i.unit_price_cents)'),
          'wrong_column_name':REPORT.replace('AS revenue_cents','AS total'),
          'descending_order':REPORT.replace('ORDER BY c.customer_id;','ORDER BY c.customer_id DESC;'),
          'order_words_only_in_comment':REPORT.replace('ORDER BY c.customer_id;','; -- ORDER BY c.customer_id'),
        }
        for label,sql in bad.items():
            with self.subTest(label=label):
                a=self.run_query('report',sql,'submit')
                self.assertEqual(a['status'],'failed',a)

    def test_syntax_error_and_execution_timeout_have_distinct_evidence(self):
        syntax=self.run_query('report','SELECT customer_id, FROM customers ORDER BY customer_id;')
        self.assertEqual(syntax['status'],'failed')
        self.assertIsNotNone(syntax['error'])
        self.assertIn('syntax',syntax['error']['message'].lower())
        self.engine.close();self.engine=SqlEngine(self.root,timeout=0.03)
        sql='WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT sum(x) AS total FROM n ORDER BY total;'
        timed=self.run_query('report',sql)
        self.assertEqual(timed['status'],'incomplete',timed)
        self.assertNotEqual(self.state()['tasks']['report']['status'],'passed')
        self.assertEqual(timed['snapshot']['sql'],sql)


if __name__=='__main__':
    unittest.main()
