"""Independent HTTP acceptance for the three early rule units.

Solutions below are independently derived from Q002/Q003/Q004 and the declared
product decisions. They do not import the author's private reference solutions.
All user-style operations go through the actual loopback server.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from tests.test_b6_acceptance import B6HttpAcceptance, ROOT


def independent_minutes(kind):
    return f'''def summarize(values):
    if not isinstance(values, list):
        raise TypeError("minutes input must be a list")
    total = 0
    groups = {{"negative": 0, "invalid_type": 0}}
    for value in values:
        if type(value) is not int:
            groups["invalid_type"] += 1
        elif value < 0 and {kind!r} != "transfer":
            groups["negative"] += 1
        else:
            total += value
    result = {{"total_minutes": total, "invalid_count": sum(groups.values())}}
    if {kind!r} == "extension":
        result["rejected_by_reason"] = groups
    return result
'''


def independent_tickets(kind):
    return f'''def classify(ticket):
    def outcome(level, reason):
        return {{"level": level, "reason": reason}}
    if not isinstance(ticket, dict):
        return outcome("error", "invalid_ticket")
    affected = ticket.get("affected")
    if type(affected) is not int or affected < 0:
        return outcome("error", "invalid_affected")
    if type(ticket.get("downtime")) is not bool:
        return outcome("error", "invalid_downtime")
    critical = False
    if {kind!r} != "main":
        critical = ticket.get("critical_service", False)
        if type(critical) is not bool:
            return outcome("error", "invalid_critical_service")
    if {kind!r} == "extension":
        if ticket.get("status", "active") not in ("active", "maintenance"):
            return outcome("error", "invalid_status")
        if type(ticket.get("approved", False)) is not bool:
            return outcome("error", "invalid_approved")
    if ticket["downtime"]:
        return outcome("urgent", "downtime")
    if critical:
        level, reason = "high", "critical_service"
    elif affected >= 10:
        level, reason = "high", "affected_threshold"
    else:
        level, reason = "normal", "normal"
    if {kind!r} == "extension" and level == "high" and ticket.get("status") == "maintenance" and ticket.get("approved", False):
        level, reason = "normal", "approved_maintenance"
    return outcome(level, reason)
'''


def independent_batch(kind):
    return f'''def process_batch(records, limit=None):
    if isinstance(records, (str, bytes, dict)):
        raise TypeError("records must be an iterable of records")
    iterator = iter(records)
    if {kind!r} == "main" and limit is not None:
        raise ValueError("the main contract has no record limit")
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("limit must be a nonnegative integer or None")
    total = processed = rejected = valid = 0
    stop = "exhausted"
    if limit == 0:
        stop = "processed_limit" if {kind!r} == "transfer" else "valid_limit"
    else:
        for value in iterator:
            if {kind!r} != "transfer" and type(value) is int and value == -1:
                stop = "sentinel"
                break
            processed += 1
            if type(value) is int and value >= 0:
                total += value
                valid += 1
            else:
                rejected += 1
            if limit is not None:
                counted = processed if {kind!r} == "transfer" else valid
                if counted >= limit:
                    stop = "processed_limit" if {kind!r} == "transfer" else "valid_limit"
                    break
    return {{"total_minutes": total, "processed_count": processed,
            "rejected_count": rejected, "stop_reason": stop}}
'''


INDEPENDENT_CODE = {f'{unit}-{kind}': factory(kind)
    for unit, factory in (('minutes', independent_minutes), ('tickets', independent_tickets),
                          ('batch', independent_batch))
    for kind in ('main', 'transfer', 'extension')}

MINUTES_PREDICTIONS = [
    {'case_id': 'custom-mixed', 'input_text': '[7,0,-2,8]',
     'prediction': {'total_minutes': 15, 'invalid_count': 1}, 'reasoning': 'Reject -2; zero is valid.'},
    {'case_id': 'custom-empty', 'input_text': '[]',
     'prediction': {'total_minutes': 0, 'invalid_count': 0}, 'reasoning': 'No records.'},
    {'case_id': 'custom-negatives', 'input_text': '[-4,-6]',
     'prediction': {'total_minutes': 0, 'invalid_count': 2}, 'reasoning': 'Both records are negative.'},
    {'case_id': 'custom-types', 'input_text': '[1.0,true,null,"5",2]',
     'prediction': {'total_minutes': 2, 'invalid_count': 4},
     'reasoning': 'Only the final integer is valid; raw 1.0 must remain a float.'},
]

TICKETS_PREDICTIONS = [
    {'case_id': 'outage-low', 'prediction': {'level': 'urgent', 'reason': 'downtime'}},
    {'case_id': 'threshold', 'prediction': {'level': 'high', 'reason': 'affected_threshold'}},
    {'case_id': 'below', 'prediction': {'level': 'normal', 'reason': 'normal'}},
    {'case_id': 'invalid', 'prediction': {'level': 'error', 'reason': 'invalid_affected'}},
]

BATCH_TRACE = [
    {'case_id': 'walkthrough', 'index': 0, 'total_minutes': 20,
     'processed_count': 1, 'rejected_count': 0, 'stop_reason': 'continue'},
    {'case_id': 'walkthrough', 'index': 1, 'total_minutes': 20,
     'processed_count': 2, 'rejected_count': 1, 'stop_reason': 'continue'},
    {'case_id': 'walkthrough', 'index': 2, 'total_minutes': 60,
     'processed_count': 3, 'rejected_count': 1, 'stop_reason': 'continue'},
    {'case_id': 'walkthrough', 'index': 3, 'total_minutes': 60,
     'processed_count': 3, 'rejected_count': 1, 'stop_reason': 'sentinel'},
]


class B6bRulesHttpAcceptance(B6HttpAcceptance):
    def rules_boot(self):
        return self.boot('rules')

    def rules_post(self, endpoint, payload, boot=None, expected=200):
        boot = boot or self.rules_boot()
        status, data = self.request('/api/rules/' + endpoint, payload, boot)
        self.assertEqual(status, expected, data)
        return data

    def save_code(self, task_id, code, **fields):
        boot = self.rules_boot()
        task = boot['state']['tasks'][task_id]
        return self.rules_post('save', {'expected_revision': boot['state']['revision'],
            'task': {'id': task_id, 'expected_revision': task['revision'], 'code': code, **fields}}, boot)

    def run_task(self, task_id, mode='check'):
        boot = self.rules_boot()
        task = boot['state']['tasks'][task_id]
        return self.rules_post('run', {'task_id': task_id,
            'expected_revision': task['revision'], 'mode': mode}, boot)

    def passed(self, task_id, code=None):
        self.save_code(task_id, code or INDEPENDENT_CODE[task_id])
        response = self.run_task(task_id)
        self.assertEqual(response['attempt']['status'], 'passed', response)
        return response

    def test_nine_contracts_have_real_independent_implementations(self):
        others = {course: self.boot(course)['state'] for course in ('python', 'sql', 'docker', 'git')}
        boot = self.rules_boot()
        self.assertEqual(set(boot['state']['tasks']), set(INDEPENDENT_CODE))
        self.assertEqual(len(boot['tasks']), 9)
        for task_id, code in INDEPENDENT_CODE.items():
            with self.subTest(task_id=task_id):
                response = self.passed(task_id, code)
                attempt = response['attempt']
                self.assertEqual(attempt['snapshot']['code'], code)
                self.assertEqual(Path(attempt['source_path']).read_text(encoding='utf-8'), code)
                self.assertEqual(attempt['returncode'], 0)
                self.assertGreaterEqual(len(attempt['case_results']), 4)
                self.assertFalse(attempt['understanding_verified'])
                self.assertFalse(attempt['explanation_verified'])
                current = self.rules_boot()['state']['tasks'][task_id]
                self.assertTrue(Path(current['code_path']).is_file())
                self.assertEqual(Path(current['code_path']).read_text(encoding='utf-8'), code)
                self.assertIsNotNone(current['validation'])
                self.assertEqual(current['validation']['status'], 'passed')
                self.assertFalse(current['answer_viewed'])
        for course, state in others.items():
            self.assertEqual(self.boot(course)['state'], state, course)

    def test_printed_answer_cannot_substitute_for_structured_return(self):
        self.save_code('minutes-main', '''def summarize(values):
    print({"total_minutes": 120, "invalid_count": 1})
''')
        response = self.run_task('minutes-main')
        self.assertEqual(response['attempt']['status'], 'failed', response)

    def test_minutes_rejects_zero_bool_reversal_and_reason_regressions(self):
        errors = [
            ('minutes-main', independent_minutes('main').replace('value < 0', 'value <= 0')),
            ('minutes-main', independent_minutes('main').replace('type(value) is not int', 'not isinstance(value, int)')),
            ('minutes-transfer', independent_minutes('main')),
            ('minutes-extension', independent_minutes('extension').replace('result["rejected_by_reason"] = groups',
                'result["rejected_by_reason"] = {"negative": 0, "invalid_type": 0}')),
        ]
        for task_id, code in errors:
            with self.subTest(task_id=task_id, code=code):
                self.save_code(task_id, code)
                rejected = self.run_task(task_id)
                self.assertEqual(rejected['attempt']['status'], 'failed', rejected)
        self.passed('minutes-main')
        self.passed('minutes-transfer')
        self.passed('minutes-extension')

    def test_ticket_threshold_critical_service_and_maintenance_priority_are_checked(self):
        errors = [
            ('tickets-main', independent_tickets('main').replace('affected >= 10', 'affected > 10')),
            ('tickets-transfer', independent_tickets('main')),
            ('tickets-extension', independent_tickets('extension').replace(
                'if ticket["downtime"]:',
                'if ticket.get("status") == "maintenance" and ticket.get("approved", False):\n'
                '        return outcome("normal", "approved_maintenance")\n'
                '    if ticket["downtime"]:')),
            ('tickets-extension', independent_tickets('extension').replace(
                ' and ticket.get("approved", False):', ':')),
        ]
        for task_id, code in errors:
            with self.subTest(task_id=task_id, code=code):
                self.save_code(task_id, code)
                response = self.run_task(task_id)
                self.assertEqual(response['attempt']['status'], 'failed', response)
        self.passed('tickets-extension')

    def test_batch_break_continue_limit_and_consumption_are_not_interchangeable(self):
        errors = [
            ('batch-main', independent_batch('main').replace('rejected += 1', 'rejected += 1\n                break')),
            ('batch-main', independent_batch('main').replace('stop = "sentinel"', 'processed += 1\n                rejected += 1\n                stop = "sentinel"')),
            ('batch-transfer', independent_batch('transfer').replace("'transfer' != \"transfer\"", 'True')),
            ('batch-extension', independent_batch('extension').replace('else valid', 'else processed')),
            ('batch-extension', independent_batch('extension').replace('iterator = iter(records)', 'iterator = iter(list(records))')),
        ]
        for task_id, code in errors:
            with self.subTest(task_id=task_id, code=code):
                self.save_code(task_id, code)
                response = self.run_task(task_id)
                self.assertEqual(response['attempt']['status'], 'failed', response)
        self.passed('batch-transfer')
        self.passed('batch-extension')

    def test_input_mutation_and_cross_call_state_leak_are_rejected(self):
        mutating = independent_minutes('main').replace('for value in values:',
            'values.reverse()\n    for value in values:')
        self.save_code('minutes-main', mutating)
        self.assertEqual(self.run_task('minutes-main')['attempt']['status'], 'failed')
        leaking = ('seen_total = 0\n' + independent_minutes('main').replace(
            'total = 0', 'global seen_total\n    total = seen_total').replace(
            'return result', 'seen_total = total\n    return result'))
        self.save_code('minutes-main', leaking)
        self.assertEqual(self.run_task('minutes-main')['attempt']['status'], 'failed')

    def test_empty_and_wrong_hand_calculations_do_not_inherit_code_success(self):
        empty = self.passed('minutes-main')['attempt']
        self.assertNotEqual(empty['form_checks']['predictions']['status'], 'passed')
        wrong = copy.deepcopy(MINUTES_PREDICTIONS)
        wrong[0]['prediction']['total_minutes'] = 13
        self.save_code('minutes-main', INDEPENDENT_CODE['minutes-main'], predictions=wrong)
        checked = self.run_task('minutes-main')['attempt']
        self.assertEqual(checked['status'], 'passed', checked)
        self.assertNotEqual(checked['form_checks']['predictions']['status'], 'passed')
        row = next(row for row in checked['form_checks']['predictions']['rows']
                   if row['case_id'] == 'custom-mixed')
        self.assertEqual(row['submitted']['total_minutes'], 13)
        self.assertEqual(row['expected']['total_minutes'], 15)
        self.assertTrue(row['differences'])
        self.assertFalse(checked['understanding_verified'])
        self.assertFalse(checked['explanation_verified'])
        self.save_code('minutes-main', INDEPENDENT_CODE['minutes-main'], predictions=MINUTES_PREDICTIONS)
        corrected = self.run_task('minutes-main')['attempt']
        self.assertEqual(corrected['status'], 'passed', corrected)
        self.assertEqual(corrected['form_checks']['predictions']['status'], 'passed', corrected['form_checks'])
        self.assertEqual(corrected['snapshot']['predictions'][3]['input_text'], '[1.0,true,null,"5",2]')
        actual_types = next(case for case in corrected['case_results'] if case['case_id'] == 'custom-types')
        self.assertIs(type(actual_types['input']['values'][0]), float)
        self.assertIs(type(actual_types['input']['values'][1]), bool)
        self.assertEqual(actual_types['actual'], {'total_minutes': 2, 'invalid_count': 4})
        status, historical = self.request('/api/rules/attempt?id=' + checked['id'])
        self.assertEqual(status, 200)
        self.assertEqual(historical['attempt']['snapshot']['predictions'], wrong)
        self.assertEqual(historical['attempt']['form_checks'], checked['form_checks'])

    def test_custom_inputs_run_actual_code_and_invalid_or_duplicate_rows_do_not_disappear(self):
        duplicates = [{**copy.deepcopy(MINUTES_PREDICTIONS[0]), 'case_id': 'custom-duplicate-' + str(i)}
                      for i in range(4)]
        self.save_code('minutes-main', INDEPENDENT_CODE['minutes-main'], predictions=duplicates)
        repeated = self.run_task('minutes-main')['attempt']
        self.assertNotEqual(repeated['form_checks']['predictions']['status'], 'passed')
        malformed = copy.deepcopy(MINUTES_PREDICTIONS)
        malformed[0]['input_text'] = '[1,'
        self.save_code('minutes-main', INDEPENDENT_CODE['minutes-main'], predictions=malformed)
        bad_json = self.run_task('minutes-main')['attempt']
        self.assertNotEqual(bad_json['form_checks']['predictions']['status'], 'passed')
        self.assertEqual(bad_json['status'], 'failed')
        self.assertEqual(bad_json['error']['code'], 'custom_input_invalid')
        self.assertEqual(bad_json['snapshot']['predictions'][0]['input_text'], '[1,')
        self.assertGreaterEqual(len(bad_json['form_checks']['predictions']['rows']), 4)
        only_custom_is_wrong = INDEPENDENT_CODE['minutes-main'].replace('    return result',
            '    if values == [7, 0, -2, 8]:\n'
            '        return {"total_minutes": 999, "invalid_count": 1}\n'
            '    return result')
        self.save_code('minutes-main', only_custom_is_wrong, predictions=MINUTES_PREDICTIONS)
        actual = self.run_task('minutes-main')['attempt']
        self.assertEqual(actual['status'], 'failed', actual)
        self.assertEqual(actual['form_checks']['predictions']['status'], 'passed')
        self.assertGreaterEqual(len(actual['case_results']), 4)
        custom_failure = next(case for case in actual['case_results'] if case['case_id'] == 'custom-mixed')
        self.assertEqual(custom_failure['actual'], {'total_minutes': 999, 'invalid_count': 1})
        self.assertEqual(custom_failure['expected'], {'total_minutes': 15, 'invalid_count': 1})
        self.assertEqual(custom_failure['status'], 'failed')
        self.assertTrue(all(case['status'] == 'passed' for case in actual['case_results']
                            if case['visibility'] in ('public', 'hidden')))

    def test_wrong_priority_and_trace_get_row_feedback_separate_from_running_code(self):
        wrong_decision = copy.deepcopy(TICKETS_PREDICTIONS)
        wrong_decision[0]['prediction'] = {'level': 'normal', 'reason': 'normal'}
        self.save_code('tickets-main', INDEPENDENT_CODE['tickets-main'], predictions=wrong_decision)
        ticket = self.run_task('tickets-main')['attempt']
        self.assertEqual(ticket['status'], 'passed')
        self.assertNotEqual(ticket['form_checks']['predictions']['status'], 'passed')
        priority = ticket['form_checks']['predictions']['rows'][0]
        self.assertEqual(priority['submitted']['level'], 'normal')
        self.assertEqual(priority['expected']['level'], 'urgent')
        self.assertTrue(priority['differences'])
        self.save_code('tickets-main', INDEPENDENT_CODE['tickets-main'], predictions=TICKETS_PREDICTIONS)
        ticket = self.run_task('tickets-main')['attempt']
        self.assertEqual(ticket['form_checks']['predictions']['status'], 'passed', ticket['form_checks'])
        empty_trace = self.passed('batch-main')['attempt']
        self.assertNotEqual(empty_trace['form_checks']['trace']['status'], 'passed')
        wrong_trace = copy.deepcopy(BATCH_TRACE)
        wrong_trace[1]['total_minutes'] = 17
        self.save_code('batch-main', INDEPENDENT_CODE['batch-main'], trace=wrong_trace)
        traced = self.run_task('batch-main')['attempt']
        self.assertEqual(traced['status'], 'passed')
        self.assertNotEqual(traced['form_checks']['trace']['status'], 'passed')
        self.assertEqual(traced['form_checks']['trace']['rows'][1]['expected']['total_minutes'], 20)
        self.assertTrue(traced['form_checks']['trace']['rows'][1]['differences'])
        self.save_code('batch-main', INDEPENDENT_CODE['batch-main'], trace=BATCH_TRACE)
        corrected = self.run_task('batch-main')['attempt']
        self.assertEqual(corrected['form_checks']['trace']['status'], 'passed', corrected['form_checks'])
        self.assertFalse(corrected['understanding_verified'])

    def test_timeout_and_syntax_failure_preserve_draft_and_allow_recovery(self):
        task_id = 'minutes-main'
        nonterminating = 'def summarize(values):\n    while True:\n        pass\n'
        self.save_code(task_id, nonterminating)
        timed = self.run_task(task_id)['attempt']
        self.assertEqual(timed['status'], 'incomplete', timed)
        self.assertTrue(timed['timed_out'])
        self.assertEqual(timed['snapshot']['code'], nonterminating)
        self.assertEqual(self.rules_boot()['state']['tasks'][task_id]['code'], nonterminating)
        syntax_error = 'def summarize(:\n    return 1\n'
        self.save_code(task_id, syntax_error)
        failed = self.run_task(task_id)['attempt']
        self.assertEqual(failed['status'], 'failed', failed)
        self.assertEqual(failed['snapshot']['code'], syntax_error)
        fixed = self.passed(task_id)['attempt']
        self.assertEqual(fixed['status'], 'passed')
        status, old = self.request('/api/rules/attempt?id=' + timed['id'])
        self.assertEqual(status, 200)
        self.assertEqual(old['attempt']['status'], 'incomplete')
        self.assertEqual(old['attempt']['snapshot']['code'], nonterminating)

    def test_save_conflicts_and_external_file_edits_keep_current_work(self):
        task_id = 'minutes-main'
        self.passed(task_id)
        stale = self.rules_boot()
        old_task = stale['state']['tasks'][task_id]
        changed = INDEPENDENT_CODE[task_id] + '\n# Current browser draft.\n'
        self.save_code(task_id, changed)
        self.rules_post('save', {'expected_revision': stale['state']['revision'],
            'task': {'id': task_id, 'expected_revision': old_task['revision'], 'code': 'obsolete'}},
            boot=stale, expected=409)
        path = Path(old_task['code_path'])
        self.assertEqual(path.read_text(encoding='utf-8'), changed)
        external = changed + '\n# Written by a separate terminal.\n'
        path.write_text(external, encoding='utf-8')
        current = self.rules_boot()['state']['tasks'][task_id]
        self.assertEqual(current['code'], external)
        self.assertTrue(current['validation']['stale'])
        self.assertNotEqual(current['status'], 'passed')
        self.assertEqual(path.read_text(encoding='utf-8'), external)

    def test_new_instance_does_not_copy_old_pass_or_help(self):
        task_id = 'minutes-transfer'
        self.passed(task_id)
        boot = self.rules_boot()
        self.rules_post('help', {'task_id': task_id,
            'expected_revision': boot['state']['tasks'][task_id]['revision'], 'level': 3}, boot)
        before = self.rules_boot()
        original = copy.deepcopy(before['state']['tasks'][task_id])
        created = self.rules_post('new-task', {'expected_revision': before['state']['revision'],
            'source_task_id': task_id}, before)
        after = self.rules_boot()
        new_ids = set(after['state']['tasks']) - set(before['state']['tasks'])
        self.assertEqual(len(new_ids), 1, created)
        new_task = after['state']['tasks'][new_ids.pop()]
        self.assertEqual(new_task['definition_id'], task_id)
        self.assertIsNone(new_task['validation'])
        self.assertIsNone(new_task['last_result'])
        self.assertEqual(new_task['help_level'], 0)
        self.assertFalse(new_task['answer_viewed'])
        self.assertNotEqual(new_task['code_path'], original['code_path'])
        self.assertEqual(after['state']['tasks'][task_id], original)

    def test_original_scope_and_three_source_mappings_remain_explicit(self):
        status, catalog = self.request('/api/catalog')
        self.assertEqual(status, 200)
        self.assertEqual(catalog['counts'], {
            'domains': 24, 'stages': 47, 'requirements': 120, 'routes': 5, 'units': 13})
        units = {unit['id']: unit for unit in catalog['units']}
        for uid, source in (('RULES-MINUTES', 'Q002'), ('RULES-TICKETS', 'Q003'), ('RULES-BATCH', 'Q004')):
            self.assertEqual(units[uid]['source_requirement_ids'], [source])
            self.assertEqual(len(units[uid]['task_variants']), 3)
        for kind in ('domains', 'stages', 'requirements'):
            self.assertTrue(all(not item['implementation']['full_scope_completed'] for item in catalog[kind]))
        baseline = ROOT.parent / 'careergym_b6/docs/full_plan'
        if baseline.is_dir():
            original_files = sorted(path for path in baseline.iterdir() if path.is_file())
            self.assertEqual(len(original_files), 7)
            for original in original_files:
                self.assertEqual(original.read_bytes(), (ROOT / 'docs/full_plan' / original.name).read_bytes())


if __name__ == '__main__':
    unittest.main()
