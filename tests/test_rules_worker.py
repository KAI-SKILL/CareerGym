import json
import threading
import time
import unittest

from rules_tasks import get_task, list_tasks, validation_cases, review_forms, custom_validation_cases
from rules_worker import evaluate


class RulesWorkerTests(unittest.TestCase):
    def reference(self, task):
        return get_task(task, include_reference=True)['reference_code']

    def test_nine_definitions_no_public_answers(self):
        tasks=list_tasks()
        self.assertEqual(len(tasks),9)
        self.assertEqual({t['unit_id'] for t in tasks},{'minutes','tickets','batch'})
        for task in tasks:
            self.assertNotIn('reference_code',task)
            self.assertNotIn('hints',task)
            self.assertFalse(task['automatic_mastery'])
            for case in task['public_cases']:
                self.assertNotIn('expected',case)
                self.assertNotIn('expected_exception',case)
                self.assertIsInstance(case['input_text'],str)
        tasks[0]['public_cases'].clear()
        self.assertEqual(len(list_tasks()[0]['public_cases']),4)

    def test_nine_contracts_execute_in_real_child_process(self):
        for task in list_tasks():
            with self.subTest(task=task['id']):
                result=evaluate(task['id'],self.reference(task['id']))
                self.assertEqual(result['status'],'passed',result)
                self.assertEqual(result['returncode'],0)
                self.assertEqual(len(result['case_results']),result['planned_cases'])
                self.assertTrue(all(c['repeat_consistent'] and c['input_unchanged'] for c in result['case_results']))
                self.assertFalse(result['understanding_verified'])

    def test_minutes_base_is_provided_not_independent(self):
        main=get_task('minutes-main')
        result=evaluate(main['id'],main['starter_code'])
        self.assertEqual(result['status'],'passed')
        self.assertTrue(result['provided_demo'])
        self.assertFalse(result['independent_mastery'])
        for task in ('minutes-transfer','minutes-extension','tickets-main','batch-main'):
            self.assertEqual(evaluate(task,get_task(task)['starter_code'])['status'],'failed')

    def test_minutes_original_transfer_and_extension_keep_distinct_semantics(self):
        expected=[{'total_minutes':120,'invalid_count':1},
                  {'total_minutes':115,'invalid_count':0},
                  {'total_minutes':120,'invalid_count':1,'rejected_by_reason':{'negative':1,'invalid_type':0}}]
        for kind,wanted in zip(('main','transfer','extension'),expected):
            result=evaluate('minutes-'+kind,self.reference('minutes-'+kind))
            mixed=next(c for c in result['case_results'] if c['id']=='mixed')
            self.assertEqual(mixed['actual'],wanted)

    def test_boolean_result_is_not_integer_one(self):
        code=self.reference('minutes-main').replace('"invalid_count": invalid_count','"invalid_count": bool(invalid_count)')
        result=evaluate('minutes-main',code)
        self.assertEqual(result['status'],'failed')
        self.assertTrue(any(c['status']=='failed' for c in result['case_results']))

    def test_print_is_not_return_and_bad_structure_fails(self):
        for code in ('def summarize(values):\n print({"total_minutes":120,"invalid_count":1})\n',
                     'def summarize(values):\n return [120,1]\n'):
            result=evaluate('minutes-main',code)
            self.assertEqual(result['status'],'failed')
            self.assertEqual(result['returncode'],0)

    def test_input_mutation_is_rejected_even_with_correct_return(self):
        code=self.reference('minutes-main').replace('    return {','    values.append(999)\n    return {')
        result=evaluate('minutes-main',code)
        self.assertEqual(result['status'],'failed')
        self.assertFalse(result['case_results'][0]['input_unchanged'])

    def test_repeated_call_state_leak_is_rejected(self):
        code='calls=0\n'+self.reference('minutes-main').replace('    total_minutes = 0','    global calls\n    calls += 1\n    total_minutes = calls')
        result=evaluate('minutes-main',code)
        self.assertEqual(result['status'],'failed')
        self.assertFalse(result['case_results'][0]['repeat_consistent'])

    def test_maintenance_never_overrides_outage(self):
        result=evaluate('tickets-extension',self.reference('tickets-extension'))
        outage=next(c for c in result['case_results'] if c['id']=='maintenance-outage')
        self.assertEqual(outage['actual'],{'level':'urgent','reason':'downtime'})
        invalid=next(c for c in result['case_results'] if c['id']=='bool-count')
        self.assertEqual(invalid['actual'],{'level':'error','reason':'invalid_affected'})

    def test_batch_stop_reasons_and_counts_are_not_interchangeable(self):
        for kind,reason,total,processed,rejected in [('main','sentinel',60,3,1),('transfer','processed_limit',60,3,1),('extension','valid_limit',60,3,1)]:
            result=evaluate('batch-'+kind,self.reference('batch-'+kind))
            row=next(c for c in result['case_results'] if c['id']=='walkthrough')
            self.assertEqual(row['actual'],{'total_minutes':total,'processed_count':processed,'rejected_count':rejected,'stop_reason':reason})

    def test_eager_consumption_fails_even_if_output_matches(self):
        for kind in ('main','transfer','extension'):
            code=self.reference('batch-'+kind).replace('    iter(records)', '    records = list(records)\n    iter(records)')
            result=evaluate('batch-'+kind,code)
            self.assertEqual(result['status'],'failed')
            self.assertTrue(any(c['max_consumed'] is not None and c['status']=='failed' for c in result['case_results']))

    def test_zero_cap_consumes_nothing_and_invalid_cap_is_explicit(self):
        result=evaluate('batch-extension',self.reference('batch-extension'))
        zero=next(c for c in result['case_results'] if c['id']=='probe-zero')
        self.assertEqual(zero['consumed'],0)
        self.assertEqual(zero['actual']['stop_reason'],'valid_limit')
        for c in result['case_results']:
            if c['id'].startswith('bad-limit-'):
                self.assertEqual(c['error']['type'],'ValueError')
                self.assertEqual(c['status'],'passed')

    def test_syntax_and_nonzero_exit_do_not_pass(self):
        syntax=evaluate('minutes-main','def summarize(:\n pass\n')
        self.assertEqual(syntax['status'],'failed')
        self.assertNotEqual(syntax['returncode'],0)
        self.assertEqual(syntax['error']['type'],'SyntaxError')
        exited=evaluate('minutes-main','import os\nos._exit(7)\n')
        self.assertEqual(exited['returncode'],7)
        self.assertEqual(exited['status'],'failed')
        self.assertEqual(exited['case_results'],[])

    def test_total_timeout_and_cancel_are_incomplete(self):
        looping='def summarize(values):\n while True: pass\n'
        started=time.monotonic()
        result=evaluate('minutes-main',looping,timeout=.15)
        self.assertEqual(result['status'],'incomplete')
        self.assertTrue(result['timed_out'])
        self.assertLess(time.monotonic()-started,2)
        cancel=threading.Event();timer=threading.Timer(.1,cancel.set);timer.start()
        try:result=evaluate('minutes-main',looping,cancel_event=cancel)
        finally:timer.cancel()
        self.assertTrue(result['cancelled'])
        self.assertEqual(result['status'],'incomplete')

    def test_output_overflow_is_bounded_not_passed(self):
        result=evaluate('minutes-main','print("x"*1000000)\n'+self.reference('minutes-main'))
        self.assertEqual(result['status'],'incomplete')
        self.assertTrue(result['output_truncated'])
        self.assertLessEqual(len(result['stdout'].encode()),65536)

    def test_run_and_check_scope_is_explicit(self):
        run=evaluate('minutes-main',self.reference('minutes-main'),mode='run')
        check=evaluate('minutes-main',self.reference('minutes-main'),mode='check')
        self.assertEqual(run['planned_cases'],4)
        self.assertGreater(check['planned_cases'],run['planned_cases'])
        self.assertTrue(all(c['visibility']=='public' for c in run['case_results']))

    def test_custom_inputs_run_current_code_preserving_float_and_boolean(self):
        row={'case_id':'custom-types','input_text':'[1.0,true,-2,7]','input':{'values':[1,True,-2,7]},'prediction':{'total_minutes':999,'invalid_count':0}}
        result=evaluate('minutes-main',self.reference('minutes-main'),predictions=[row])
        case=next(c for c in result['case_results'] if c['id']=='custom-types')
        self.assertEqual(case['actual'],{'total_minutes':7,'invalid_count':3})
        self.assertEqual(case['expected'],case['actual'])
        self.assertIs(type(case['input']['values'][0]),float)
        wrong=evaluate('minutes-main','def summarize(values):\n return {"total_minutes":999,"invalid_count":0}\n',predictions=[row])
        self.assertEqual(next(c for c in wrong['case_results'] if c['id']=='custom-types')['status'],'failed')

    def test_custom_ticket_and_bad_json_never_fake_execution(self):
        row={'case_id':'custom-ticket','input_text':'{"affected":10.0,"downtime":true}','prediction':{'level':'urgent','reason':'downtime'}}
        result=evaluate('tickets-main',self.reference('tickets-main'),predictions=[row])
        self.assertEqual(result['case_results'][-1]['actual'],{'level':'error','reason':'invalid_affected'})
        bad=evaluate('minutes-main',self.reference('minutes-main'),predictions=[{'case_id':'custom-bad','input_text':'[1,'}])
        self.assertEqual(bad['status'],'failed')
        self.assertEqual(bad['error']['code'],'custom_input_invalid')
        self.assertFalse(any(c['id']=='custom-bad' for c in bad['case_results']))

    def test_custom_count_and_length_are_bounded(self):
        rows=[{'case_id':'custom-'+str(i),'input_text':'[1]'} for i in range(21)]
        cases,errors=custom_validation_cases('minutes-main',rows)
        self.assertEqual(len(cases),20)
        self.assertEqual(len(errors),1)
        cases,errors=custom_validation_cases('minutes-main',[{'case_id':'custom-long','input_text':json.dumps([1]*129)}])
        self.assertEqual(cases,[]);self.assertEqual(len(errors),1)

    def test_form_numbers_need_four_distinct_custom_examples(self):
        values=[([7,0,-2,8],15,1),([],0,0),([-4,-6],0,2),([False,3,'2',1.0],3,3)]
        rows=[{'case_id':'custom-'+str(i),'input_text':json.dumps(v),'prediction':{'total_minutes':str(total),'invalid_count':str(invalid)}} for i,(v,total,invalid) in enumerate(values)]
        result=review_forms('minutes-main','我的合同',rows,[])
        self.assertEqual(result['predictions']['status'],'passed')
        self.assertEqual(result['contract']['status'],'manual_review_required')
        self.assertFalse(result['understanding_verified'])
        rows[-1]['prediction']['invalid_count']=''
        result=review_forms('minutes-main','非空',rows,[])
        self.assertEqual(result['predictions']['status'],'incomplete')
        self.assertFalse(result['predictions']['coverage']['complete'])

    def test_form_priority_and_trace_show_real_differences(self):
        result=review_forms('tickets-main','',[{'case_id':'outage-low','prediction':{'level':'normal','reason':'normal'}}],[])
        self.assertEqual(result['predictions']['rows'][0]['status'],'failed')
        trace=[{'case_id':'walkthrough','index':0,'total_minutes':20,'processed_count':1,'rejected_count':0,'stop_reason':'continue'},
               {'case_id':'walkthrough','index':1,'total_minutes':20,'processed_count':2,'rejected_count':1,'stop_reason':'continue'},
               {'case_id':'walkthrough','index':2,'total_minutes':60,'processed_count':3,'rejected_count':1,'stop_reason':'continue'},
               {'case_id':'walkthrough','index':3,'total_minutes':60,'processed_count':3,'rejected_count':1,'stop_reason':'sentinel'}]
        result=review_forms('batch-main','',[],trace)
        self.assertEqual(result['trace']['status'],'passed')
        trace[-1]['processed_count']=4
        result=review_forms('batch-main','',[],trace)
        self.assertEqual(result['trace']['status'],'failed')
        self.assertTrue(result['trace']['rows'][-1]['differences'])

    def test_empty_forms_and_duplicate_examples_cannot_be_complete(self):
        self.assertEqual(review_forms('minutes-main','nonempty',[],[])['predictions']['status'],'incomplete')
        self.assertEqual(review_forms('batch-main','nonempty',[],[])['trace']['status'],'incomplete')
        rows=[{'case_id':'custom-'+str(i),'input_text':'[1]','prediction':{'total_minutes':1,'invalid_count':0}} for i in range(4)]
        self.assertFalse(review_forms('minutes-main','',rows,[])['predictions']['coverage']['complete'])

    def test_malformed_form_ids_and_duplicate_custom_ids_are_not_accepted(self):
        result=review_forms('minutes-main','',[{'case_id':{},'prediction':{}}],[])
        self.assertEqual(result['predictions']['status'],'incomplete')
        result=review_forms('batch-main','',[],[{'case_id':{},'index':0}])
        self.assertEqual(result['trace']['status'],'failed')
        rows=[{'case_id':'custom-a','input_text':'[1]'}, {'case_id':'custom-a','input_text':'[2]'}]
        result=evaluate('minutes-main',self.reference('minutes-main'),predictions=rows)
        self.assertEqual(result['status'],'failed')
        self.assertEqual(len(result['custom_input_errors']),1)

    def test_batch_teaching_comparison_inputs_are_available(self):
        transfer=get_task('batch-transfer')['public_cases']
        extension=get_task('batch-extension')['public_cases']
        self.assertIn({'records':[20,-3,40,-1,100],'limit':5},[c['input'] for c in transfer])
        self.assertIn({'records':[-3,20,-2,40,100],'limit':2},[c['input'] for c in extension])


if __name__=='__main__':
    unittest.main()
