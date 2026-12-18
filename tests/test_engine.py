"""Additional engine edge contracts, complementary to independent acceptance tests."""
import tempfile
import unittest
import threading
import time
from pathlib import Path
import lesson
from engine import LearningEngine, AppError, validate_csv, result_matches


class InputContractTests(unittest.TestCase):
    def test_invalid_inputs_are_typed_input_errors(self):
        for text in ['', '\ufeff'+lesson.DEMO_CSV,
                     'order_id,item,quantity,status\nx,a,'+'9'*5000+',confirmed\n',
                     'order_id,item,quantity,status\nx,a,0,confirmed\n',
                     'order_id,item,quantity,status\nx,a,2,unknown\n',
                     'order_id,item,quantity,status\nx,a,2,confirmed\nx,b,3,pending\n',
                     'order_id,item,quantity,status\nx,a,2,confirmed,extra\n',
                     'order_id,item,quantity,quantity\nx,a,2,confirmed\n']:
            with self.subTest(text=text[:50]):
                with self.assertRaises(AppError) as ctx:validate_csv(text)
                self.assertEqual(ctx.exception.code,'input_invalid')

    def test_leading_zero_and_reordered_quoted_csv(self):
        text='status,quantity,order_id,item\nconfirmed,00012,id1,"刀,叉"\n'
        rows=validate_csv(text)
        self.assertEqual(rows[0]['quantity'],'00012')
        self.assertEqual(rows[0]['item'],'刀,叉')

    def test_bool_is_not_a_count(self):
        self.assertFalse(result_matches({'order_count':True,'unit_count':1},{'order_count':1,'unit_count':1}))


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.engine=LearningEngine(self.temp.name)
        state=self.engine.get_state()
        self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','code':lesson.ANSWERS['practice']}})
    def tearDown(self):self.temp.cleanup()

    def test_missing_real_file_never_executes_cached_copy(self):
        task=self.engine.get_state()['tasks']['practice'];Path(task['paths'][task['selected_file']]).unlink()
        result=self.engine.run('practice','submit')['attempt']
        self.assertEqual(result['status'],'input_invalid')
        self.assertTrue(result['source_unavailable'])
        reopened=LearningEngine(self.temp.name)
        self.assertFalse(Path(task['paths'][task['selected_file']]).exists())
        self.assertEqual(reopened.run('practice')['attempt']['status'],'input_invalid')

    def test_crlf_does_not_create_fake_conflict(self):
        state=self.engine.get_state();text=lesson.DEMO_CSV.replace('\n','\r\n')
        saved=self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','files':{'orders_demo.csv':text}}})['state']
        fetched=self.engine.get_state()
        self.assertEqual(saved['revision'],fetched['revision'])
        self.assertEqual(fetched['tasks']['practice']['files']['orders_demo.csv'],text)

    def test_selected_order_predictions_persist_without_changing_code_evidence(self):
        state=self.engine.get_state();task_revision=state['tasks']['practice']['revision']
        saved=self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','prediction':{
            'order_count':'3','unit_count':'10','selected_order_ids':['A01','A03','A05']}}})['state']
        self.assertEqual(saved['tasks']['practice']['revision'],task_revision)
        reopened=LearningEngine(self.temp.name)
        self.assertEqual(reopened.get_state()['tasks']['practice']['prediction']['selected_order_ids'],['A01','A03','A05'])
        attempt=reopened.run('practice')['attempt']
        self.assertEqual(attempt['snapshot']['prediction']['selected_order_ids'],['A01','A03','A05'])

    def test_selected_order_predictions_validate_input_without_losing_draft(self):
        state=self.engine.get_state()
        for selected in ['A01',[1],['x'*101],['A']*1001]:
            with self.subTest(selected=str(selected)[:30]):
                with self.assertRaises(AppError) as ctx:
                    self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','prediction':{'selected_order_ids':selected}}})
                self.assertEqual(ctx.exception.code,'invalid_prediction')
        self.assertEqual(self.engine.get_state()['revision'],state['revision'])

    def test_unreadable_external_edit_is_not_overwritten(self):
        state=self.engine.get_state();path=Path(state['tasks']['practice']['paths']['orders_demo.csv']);path.write_bytes(b'\xff\xfe')
        self.assertEqual(self.engine.run('practice')['attempt']['status'],'input_invalid')
        with self.assertRaises(AppError) as ctx:
            self.engine.save({'expected_revision':self.engine.get_state()['revision'],'task':{'id':'practice','code':lesson.ANSWERS['practice']}})
        self.assertEqual(ctx.exception.code,'external_file_conflict')
        self.assertEqual(path.read_bytes(),b'\xff\xfe')

    def test_subprocess_exit_is_incomplete(self):
        state=self.engine.get_state()
        self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','code':'import os\nos._exit(0)'}})
        attempt=self.engine.run('practice','submit')['attempt']
        self.assertEqual(attempt['status'],'incomplete')
        self.assertEqual(attempt['error']['type'],'ExecutionTerminated')

    def test_initial_skeleton_gets_specific_none_feedback(self):
        state=self.engine.get_state()
        self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','code':lesson.PRACTICE_CODE}})
        attempt=self.engine.run('practice')['attempt']
        self.assertEqual(attempt['status'],'failed')
        self.assertEqual(attempt['actual'],{'order_count':None,'unit_count':None})
        self.assertIn('从0开始记账',attempt['feedback'])
        self.assertTrue(attempt['help']['feedback'])

    def test_unrelated_typeerror_is_not_misdiagnosed_as_csv_text(self):
        feedback=self.engine._feedback({'error':{'type':'TypeError','message':"'str' object is not callable"}},'practice')
        self.assertNotIn('quantity',feedback)
        self.assertIn('原始错误',feedback)

    def test_shutdown_cancels_inflight_child_and_keeps_incomplete_evidence(self):
        state=self.engine.get_state()
        self.engine.timeout=10
        self.engine.save({'expected_revision':state['revision'],'task':{'id':'practice','code':"def summarize_orders(path):\n    print('started')\n    while True: pass\n"}})
        result={}
        thread=threading.Thread(target=lambda:result.update(self.engine.run('practice','submit')))
        thread.start();time.sleep(.15)
        self.engine.close();thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result['attempt']['status'],'incomplete')


if __name__=='__main__':unittest.main()
