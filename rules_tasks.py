"""Nine source-bound rules tasks. Public definitions never contain answer tables."""
from __future__ import annotations
import copy
import json
import re
import textwrap

RULE_VERSION = '2026-11-16.1'
INPUT_VERSION = 'rules-cases-v1'


def _code(text):
    return textwrap.dedent(text).strip() + '\n'


MINUTES_BASE = _code('''
def summarize(values):
    # 课程提供的完整骨架；先写合同与四组手算，再运行核对。
    if not isinstance(values, list):
        raise TypeError("values must be a list")
    total_minutes = 0
    invalid_count = 0
    for value in values:
        if type(value) is not int or value < 0:
            invalid_count += 1
        else:
            total_minutes += value
    return {"total_minutes": total_minutes, "invalid_count": invalid_count}
''')

MINUTES_TRANSFER = _code('''
def summarize(values):
    if not isinstance(values, list):
        raise TypeError("values must be a list")
    total_minutes = 0
    invalid_count = 0
    for value in values:
        if type(value) is not int:
            invalid_count += 1
        else:
            total_minutes += value
    return {"total_minutes": total_minutes, "invalid_count": invalid_count}
''')

MINUTES_EXTENSION = _code('''
def summarize(values):
    if not isinstance(values, list):
        raise TypeError("values must be a list")
    total_minutes = 0
    invalid_count = 0
    reasons = {"negative": 0, "invalid_type": 0}
    for value in values:
        if type(value) is not int:
            invalid_count += 1
            reasons["invalid_type"] += 1
        elif value < 0:
            invalid_count += 1
            reasons["negative"] += 1
        else:
            total_minutes += value
    return {"total_minutes": total_minutes, "invalid_count": invalid_count,
            "rejected_by_reason": reasons}
''')


def _ticket_code(kind, starter=False):
    header = '''def classify(ticket):
    if not isinstance(ticket, dict):
        return {"level": "error", "reason": "invalid_ticket"}
    affected = ticket.get("affected")
    if type(affected) is not int or affected < 0:
        return {"level": "error", "reason": "invalid_affected"}
    downtime = ticket.get("downtime")
    if type(downtime) is not bool:
        return {"level": "error", "reason": "invalid_downtime"}
'''
    if kind != 'main':
        header += '''    critical = ticket.get("critical_service", False)
    if type(critical) is not bool:
        return {"level": "error", "reason": "invalid_critical_service"}
'''
    if kind == 'extension':
        header += '''    status = ticket.get("status", "active")
    approved = ticket.get("approved", False)
    if type(status) is not str or status not in ("active", "maintenance"):
        return {"level": "error", "reason": "invalid_status"}
    if type(approved) is not bool:
        return {"level": "error", "reason": "invalid_approved"}
'''
    if starter:
        return header + '    # TODO：按决策表填写有效工单的优先规则与原因代码。\n    raise NotImplementedError("请补充分级规则")\n'
    body = '''    if downtime:
        return {"level": "urgent", "reason": "downtime"}
'''
    if kind != 'main':
        body += '''    if critical:
        level, reason = "high", "critical_service"
    elif affected >= 10:
        level, reason = "high", "affected_threshold"
    else:
        level, reason = "normal", "normal"
'''
    else:
        body += '''    if affected >= 10:
        level, reason = "high", "affected_threshold"
    else:
        level, reason = "normal", "normal"
'''
    if kind == 'extension':
        body += '''    if level == "high" and status == "maintenance" and approved:
        level, reason = "normal", "approved_maintenance"
'''
    return header + body + '    return {"level": level, "reason": reason}\n'


def _batch_code(kind, starter=False):
    source = '''def process_batch(records, limit=None):
    if isinstance(records, (str, bytes, dict)):
        raise TypeError("records must be an iterable of records")
    iter(records)  # 非可迭代输入抛 TypeError；不转换为 list，不提前消费。
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("limit must be None or a nonnegative integer")
'''
    if kind == 'main':
        source += '    if limit is not None:\n        raise ValueError("main task uses no limit")\n'
    source += '''    total_minutes = 0
    processed_count = 0
    rejected_count = 0
    stop_reason = "exhausted"
'''
    if starter:
        return source + '''    # TODO：先考虑上限为0，再逐条累计/跳过/停止；不要改变输入。
    raise NotImplementedError("请按追踪表补充循环和停止规则")
'''
    cap_reason = 'processed_limit' if kind == 'transfer' else 'valid_limit'
    if kind != 'main':
        source += f'''    if limit == 0:
        return {{"total_minutes": 0, "processed_count": 0,
                "rejected_count": 0, "stop_reason": "{cap_reason}"}}
'''
    source += '    valid_count = 0\n    for value in records:\n'
    if kind != 'transfer':
        source += '''        if type(value) is int and value == -1:
            stop_reason = "sentinel"
            break
'''
    source += '''        processed_count += 1
        if type(value) is not int or value < 0:
            rejected_count += 1
        else:
            total_minutes += value
            valid_count += 1
'''
    if kind != 'main':
        count = 'processed_count' if kind == 'transfer' else 'valid_count'
        source += f'''        if limit is not None and {count} >= limit:
            stop_reason = "{cap_reason}"
            break
'''
    return source + '''    return {"total_minutes": total_minutes, "processed_count": processed_count,
            "rejected_count": rejected_count, "stop_reason": stop_reason}
'''


def _case(case_id, title, inputs, expected=None, exception=None, probe=None):
    row = {'id': case_id, 'title': title, 'input': inputs}
    if exception:
        row['expected_exception'] = exception
    else:
        row['expected'] = expected
    if probe is not None:
        row['max_consumed'] = probe
    return row


def _minutes_result(total, invalid, negative=0, invalid_type=0, extension=False):
    result = {'total_minutes': total, 'invalid_count': invalid}
    if extension:
        result['rejected_by_reason'] = {'negative': negative, 'invalid_type': invalid_type}
    return result


def _minutes_cases(kind):
    ext = kind == 'extension'
    transfer = kind == 'transfer'
    def c(i, title, values, total, invalid, negative=0, invalid_type=0):
        return _case(i, title, {'values': values}, _minutes_result(total, invalid, negative, invalid_type, ext))
    public = [c('mixed', '先手算：正数、零与负数', [30, 0, -5, 90], 115 if transfer else 120, 0 if transfer else 1, 1),
              c('empty', '空输入的字段与数值', [], 0, 0),
              c('negatives', '全负数的业务含义', [-3, -7], -10 if transfer else 0, 0 if transfer else 2, 2),
              c('zero-and-types', '零与布尔值不能混淆', [0, True, 8, '5'], 8, 2, 0, 2)]
    hidden = [c('types', '非法类型分开识别', [False, 2.0, None, {}, []], 0, 5, 0, 5),
              c('independent', '独立的新数值', [17, -9, 4, 0], 12 if transfer else 21, 0 if transfer else 1, 1),
              c('all-zero', '零全部有效', [0, 0, 0], 0, 0),
              c('negative-total', '不擅自截断净分钟', [-40, 5], -35 if transfer else 5, 0 if transfer else 1, 1),
              _case('bad-container', '容器合同', {'values': '30,5'}, exception='TypeError')]
    return public, hidden


def _tickets_cases(kind):
    def c(i, title, ticket, level, reason):
        return _case(i, title, {'ticket': ticket}, {'level': level, 'reason': reason})
    public = [c('outage-low', '停机与少量影响', {'downtime': True, 'affected': 2}, 'urgent', 'downtime'),
              c('threshold', '恰在人数阈值', {'downtime': False, 'affected': 10}, 'high', 'affected_threshold'),
              c('below', '阈值前一位', {'downtime': False, 'affected': 9}, 'normal', 'normal'),
              c('invalid', '负人数不能归入普通', {'downtime': False, 'affected': -1}, 'error', 'invalid_affected')]
    hidden = [c('overlap', '重叠优先顺序', {'downtime': True, 'affected': 20}, 'urgent', 'downtime'),
              c('zero', '无人受影响', {'downtime': False, 'affected': 0}, 'normal', 'normal'),
              c('bool-count', '布尔值不是人数', {'downtime': True, 'affected': True}, 'error', 'invalid_affected'),
              c('float-count', '浮点人数非法', {'downtime': False, 'affected': 10.0}, 'error', 'invalid_affected'),
              c('str-count', '不静默转换字符串', {'downtime': False, 'affected': '12'}, 'error', 'invalid_affected'),
              c('bad-flag', '停机标记必须布尔', {'downtime': 1, 'affected': 0}, 'error', 'invalid_downtime'),
              c('missing-count', '缺少人数', {'downtime': False}, 'error', 'invalid_affected'),
              c('bad-container', '工单必须对象', None, 'error', 'invalid_ticket')]
    if kind != 'main':
        public[2] = c('critical', '关键服务与较少人数', {'downtime': False, 'affected': 1, 'critical_service': True}, 'high', 'critical_service')
        hidden += [c('critical-overlap', '关键服务与人数双命中', {'downtime': False, 'affected': 12, 'critical_service': True}, 'high', 'critical_service'),
                   c('critical-downtime', '关键服务不能覆盖停机', {'downtime': True, 'affected': 1, 'critical_service': True}, 'urgent', 'downtime'),
                   c('bad-critical', '关键服务标记类型', {'downtime': False, 'affected': 1, 'critical_service': 1}, 'error', 'invalid_critical_service')]
    if kind == 'extension':
        public[2] = c('approved', '已批准维护中的高影响', {'downtime': False, 'affected': 10, 'status': 'maintenance', 'approved': True}, 'normal', 'approved_maintenance')
        hidden += [c('maintenance-outage', '维护不能盖住真实停机', {'downtime': True, 'affected': 12, 'status': 'maintenance', 'approved': True}, 'urgent', 'downtime'),
                   c('not-approved', '未批准不得降级', {'downtime': False, 'affected': 12, 'status': 'maintenance', 'approved': False}, 'high', 'affected_threshold'),
                   c('active-approved', '仅审批但非维护', {'downtime': False, 'affected': 12, 'approved': True}, 'high', 'affected_threshold'),
                   c('maintenance-critical', '维护覆盖高优先但不覆盖停机', {'downtime': False, 'affected': 1, 'critical_service': True, 'status': 'maintenance', 'approved': True}, 'normal', 'approved_maintenance'),
                   c('already-normal', '已有normal保持原因', {'downtime': False, 'affected': 1, 'status': 'maintenance', 'approved': True}, 'normal', 'normal'),
                   c('bad-approved', '审批标记类型', {'downtime': False, 'affected': 12, 'approved': 1}, 'error', 'invalid_approved'),
                   c('bad-status', '未知维护状态', {'downtime': False, 'affected': 12, 'status': 'pending'}, 'error', 'invalid_status')]
    return public, hidden


def _batch_result(total, processed, rejected, reason):
    return {'total_minutes': total, 'processed_count': processed, 'rejected_count': rejected, 'stop_reason': reason}


def _batch_cases(kind):
    def c(i, title, records, total, processed, rejected, reason, limit=None, probe=None):
        return _case(i, title, {'records': records, 'limit': limit}, _batch_result(total, processed, rejected, reason), probe=probe)
    if kind == 'main':
        public = [c('walkthrough', '逐条追踪到结束标记', [20, -3, 40, -1, 100], 60, 3, 1, 'sentinel'),
                  c('empty', '空批次', [], 0, 0, 0, 'exhausted'),
                  c('invalid', '全非法但无标记', [-3, True, '8'], 0, 3, 3, 'exhausted'),
                  c('zero', '零与自然结束', [0, 7], 7, 2, 0, 'exhausted')]
        hidden = [c('stop-first', '标记在首位', [-1, 999], 0, 0, 0, 'sentinel', probe=1),
                  c('no-sentinel', '没有标记自然结束', [4, -8, 6], 10, 3, 1, 'exhausted'),
                  c('probe-sentinel', '标记以后不再取值', [20, -3, 40, -1, 100], 60, 3, 1, 'sentinel', probe=4),
                  _case('main-limit', '主合同不启用上限', {'records': [1], 'limit': 1}, exception='ValueError')]
    elif kind == 'transfer':
        public = [c('walkthrough', '按处理数截断而非按有效数', [20, -3, 40, -1, 100], 60, 3, 1, 'processed_limit', 3),
                  c('removed-sentinel', '取消哨兵后的负一', [4, -1, 8], 12, 3, 1, 'exhausted', 5),
                  c('zero-limit', '上限零不处理', [20, 50], 0, 0, 0, 'processed_limit', 0),
                  c('exact-limit', '最后一项恰达上限', [2, 3], 5, 2, 0, 'processed_limit', 2),
                  c('compare-five', '同一批次把处理数上限改为五', [20, -3, 40, -1, 100], 160, 5, 2, 'processed_limit', 5)]
        hidden = [c('probe-limit', '达到处理数上限不再取值', [-5, 7, 900], 7, 2, 1, 'processed_limit', 2, 2),
                  c('probe-zero', '零上限不读取首项', [900], 0, 0, 0, 'processed_limit', 0, 0),
                  c('unbounded', 'None表示不限制处理数', [-1, 0, 8], 8, 3, 1, 'exhausted'),
                  c('empty', '空输入未达到正上限', [], 0, 0, 0, 'exhausted', 3)]
    else:
        public = [c('walkthrough', '非法记录不占有效名额', [20, -3, 40, -1, 100], 60, 3, 1, 'valid_limit', 2),
                  c('sentinel', '未达上限先遇标记', [7, -1, 100], 7, 1, 0, 'sentinel', 3),
                  c('zero-limit', '零个有效名额不消费', [99], 0, 0, 0, 'valid_limit', 0),
                  c('exhausted', '自然结束与截断不同', [-4, 0], 0, 2, 1, 'exhausted', 3),
                  c('valid-counter', '交错非法项与两个有效名额', [-3, 20, -2, 40, 100], 60, 4, 2, 'valid_limit', 2)]
        hidden = [c('probe-limit', '上限后连哨兵也不多读', [5, -3, 8, -1, 900], 13, 3, 1, 'valid_limit', 2, 3),
                  c('probe-zero', '零上限不读取首项', [900], 0, 0, 0, 'valid_limit', 0, 0),
                  c('exact-limit', '恰在末尾达到上限', [0, 7], 7, 2, 0, 'valid_limit', 2),
                  c('all-invalid', '非法项不耗有效名额', [-4, False, 2.0], 0, 3, 3, 'exhausted', 1),
                  c('unbounded', '无有效上限仍识别标记', [5, -1, 90], 5, 1, 0, 'sentinel')]
    hidden += [c('types', '非法记录类型不转整数', [True, 1.0, None, 3], 3, 4, 3, 'exhausted'),
               _case('bad-records', '记录容器不是文本', {'records': '123', 'limit': None}, exception='TypeError'),
               _case('non-iterable', '不可迭代输入', {'records': None, 'limit': None}, exception='TypeError')]
    for i, value in enumerate((True, -2, 2.5, '2')):
        hidden.append(_case('bad-limit-' + str(i), '非法上限先报合同错误', {'records': [1, 2], 'limit': value}, exception='ValueError'))
    return public, hidden


def _make_tasks():
    tasks = {}
    for unit in ('minutes', 'tickets', 'batch'):
        for kind in ('main', 'transfer', 'extension'):
            task_id = unit + '-' + kind
            if unit == 'minutes':
                reference = {'main': MINUTES_BASE, 'transfer': MINUTES_TRANSFER, 'extension': MINUTES_EXTENSION}[kind]
                starter = MINUTES_BASE if kind == 'main' else '# TODO：保留已提供循环，按本变式更改合同、规则或返回字段。\n' + MINUTES_BASE
                base = 'summarize(values)：values必须是list，其他容器抛TypeError。成员仅type(value) is int才是分钟；bool、浮点数、字符串、None等都按非法类型处理。零有效。返回恰有total_minutes与invalid_count两个整数键；不修改输入，重复调用一致。'
                if kind == 'extension':
                    base = base.replace('返回恰有total_minutes与invalid_count两个整数键', '返回恰有total_minutes、invalid_count两个整数键和rejected_by_reason对象键')
                variant = {'main': '负数非法，不计入总分钟，但计入invalid_count。先写排班状态、时间单位、取消记录是否计入三项歧义；至少独立手算四组。提供代码已可运行，运行通过不计独立循环或函数设计。',
                           'transfer': '本变式所有整数负数均表示已经批准的冲销，直接计入净总分钟，不再计非法；不增加approved字段，不把负总数截成零。先改合同和手算再改旧代码。',
                           'extension': '本变式回到主合同：负数非法，保留旧total_minutes/invalid_count语义，新增rejected_by_reason对象，恰有negative和invalid_type整数键。空输入两个分组也必须存在。与批准冲销变式分开。'}[kind]
                prompts = ['先记录排班状态、分钟单位、取消记录是否计入，还需要谁确认。', '自己选择至少四组不同输入并独立手算；运行以后再比较，公开案例只作起点。', '说明变量与返回字段；变式注明哪些兼容、哪些改变。']
                public, hidden = _minutes_cases(kind)
                hints = ['先分清输入类型与数值规则；True在Python里能参与整数运算，但本合同拒绝它。', '沿用提供的循环逐项检查，分别维护总分钟与拒绝数；冲销和拒绝分组是两个不同变式。', '参考实现只说明本合同的一种实现；对照自己的合同和手算解释差异。']
                title = {'main': '把排班话语写成分钟合同', 'transfer': '经批准冲销：先改合同再改计算', 'extension': '保持分钟语义并分组拒绝原因'}[kind]
                entry = 'summarize'
            elif unit == 'tickets':
                reference, starter = _ticket_code(kind), _ticket_code(kind, True)
                base = 'classify(ticket)：返回恰有level与reason的对象。非dict→error/invalid_ticket；先验证affected为非负严格整数（bool非法），错误→error/invalid_affected；再验证downtime为bool，错误→error/invalid_downtime。有效输入先downtime→urgent/downtime，再affected>=10→high/affected_threshold，否则normal/normal。不修改输入、重复调用一致；未知额外字段不参与主规则。'
                variant = ''
                if kind != 'main':
                    variant += '新增critical_service布尔字段，缺省False，非法→error/invalid_critical_service。仍停机优先；未停机且critical_service=True为high/critical_service。关键服务与人数双命中时原因用critical_service；旧输入行为保持。'
                if kind == 'extension':
                    variant += '再加入status（默认active，仅active或maintenance，否则error/invalid_status）与approved（默认False，必须bool，否则error/invalid_approved）。先完成输入校验，再处理停机优先。只有未停机、status=maintenance、approved=True且原级别high时，降为normal/approved_maintenance；原normal仍normal/normal，真正停机永远urgent。这是本轮明确的降级合同。'
                prompts = ['填写重叠条件与阈值前后决策表：level、reason和优先理由。', '先补有效输入的分类规则，再用错误输入确认不会静默normal。', '变式注明新条件插入哪里，以及哪些旧行为不能改变。']
                public, hidden = _tickets_cases(kind)
                hints = ['先校验输入，再从最高优先级往下判断；错误人数不能被停机标记掩盖。', '分别列停机/人数阈值重叠、关键服务/人数重叠，以及维护已审批但仍停机的反例。', '参考实现的原因代码是合同的一部分；不要仅比较level而忽略reason。']
                title = {'main': '按优先规则分级工单', 'transfer': '插入关键服务条件', 'extension': '审批维护不能盖住停机'}[kind]
                entry = 'classify'
            else:
                reference, starter = _batch_code(kind), _batch_code(kind, True)
                base = 'process_batch(records, limit=None)：records是可迭代记录；页面输入用list，验收另用可迭代消费探针。拒绝str/bytes/dict和不可迭代对象（TypeError），不要提前list(records)。成员仅严格int且非负有效，bool等非法；processed_count=有效条数+拒绝条数。返回恰有total_minutes、processed_count、rejected_count三个整数及stop_reason字符串。输入不变、重复调用一致。若limit非None，必须严格非负整数，否则ValueError。'
                variant = {'main': '主合同limit必须None，其他值ValueError。整数-1是哨兵：读到立即停止，不计processed或rejected；其他负数计拒绝并继续；后续元素完全不读取。停止原因sentinel或exhausted。',
                           'transfer': '取消哨兵，-1也只是普通非法记录。limit为最多处理条数，包含拒绝项；None无上限。limit=0不读首项；达到上限立即停止，不看后续，即使刚好在最后一项也返回processed_limit；否则exhausted。',
                           'extension': '保留主合同-1哨兵，limit改为有效记录数上限，零也算有效；非法项不占有效名额。None无有效上限；limit=0不读首项。达到上限立即返回valid_limit，不多读后面的哨兵，即使刚好末尾也算valid_limit。先遇哨兵则sentinel，自然耗尽则exhausted。'}[kind]
                prompts = ['运行前逐行追踪索引、当前值、总分钟、processed、rejected和停止原因。', '明确哨兵是否计数、非法项是否占上限，以及零上限是否读取首项。', '对照主任务、处理数上限、有效数上限；说明停止后为什么不能继续消费。']
                public, hidden = _batch_cases(kind)
                hints = ['先画状态表；跳过无效值仍可能增加processed/rejected，结束标记则不同。', '上限零必须在读取循环元素前处理；其他上限在更新相应计数后立即判断，不等下一轮再break。', '参考实现区分自然结束、哨兵与两种上限；不要把有效数上限当处理数上限。']
                title = {'main': '逐条处理并遇哨兵停止', 'transfer': '取消哨兵：按处理数截断', 'extension': '按有效记录数截断并说明原因'}[kind]
                entry = 'process_batch'
            tasks[task_id] = {'id': task_id, 'unit_id': unit, 'kind': kind, 'title': title,
                             'source_ids': [{'minutes':'Q002','tickets':'Q003','batch':'Q004'}[unit]],
                             'rule_version': RULE_VERSION, 'input_version': INPUT_VERSION,
                             'entrypoint': entry, 'signature': {'minutes':'summarize(values)','tickets':'classify(ticket)','batch':'process_batch(records, limit=None)'}[unit],
                             'starter_code': starter, 'contract': base + '\n' + variant, 'prompts': prompts,
                             'evidence_kind': 'provided_demo' if task_id == 'minutes-main' else 'learner_code',
                             'provided_demo': task_id == 'minutes-main', 'automatic_mastery': False,
                             'public_cases': [dict({k:v for k,v in c.items() if k in ('id','title','input')},input_text=json.dumps(c['input'],ensure_ascii=False)) for c in public],
                             '_public_validation': public, '_hidden_validation': hidden,
                             'hints': hints, 'reference_code': reference}
    return tasks


_TASKS = _make_tasks()


def get_task(task_id, include_reference=False):
    if task_id not in _TASKS:
        raise KeyError('Unknown rules task: ' + str(task_id))
    result = {k:v for k,v in _TASKS[task_id].items() if not k.startswith('_') and (include_reference or k not in ('hints','reference_code'))}
    return copy.deepcopy(result)


def list_tasks():
    return [get_task(task_id) for task_id in _TASKS]


def validation_cases(task_id, mode='check'):
    if mode not in ('run', 'check'):
        raise ValueError('mode must be run or check')
    task = _TASKS[task_id]
    cases = [dict(c, visibility='public') for c in task['_public_validation']]
    if mode == 'check':
        cases += [dict(c, visibility='hidden') for c in task['_hidden_validation']]
    return copy.deepcopy(cases)


def strict_equal(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(strict_equal(left[k],right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(strict_equal(a,b) for a,b in zip(left,right))
    return left == right


def _custom_input(task, row):
    raw = row.get('input_text')
    if raw is not None:
        if not isinstance(raw,str) or not raw.strip() or len(raw) > 8000:
            raise ValueError('自选输入原文不能为空，且最多8000字符。')
        def reject_constant(value):
            raise ValueError('输入必须是标准JSON，不接受NaN或Infinity。')
        value = json.loads(raw, parse_constant=reject_constant)
        inputs = {'values':value} if task['unit_id']=='minutes' else {'ticket':value}
    else:
        inputs = copy.deepcopy(row.get('input'))
        if not isinstance(inputs,dict):
            raise ValueError('缺少自选输入；原草稿已保留。')
    if task['unit_id']=='minutes':
        if set(inputs) != {'values'} or type(inputs['values']) is not list or len(inputs['values'])>128:
            raise ValueError('分钟自选输入需要最多128项的JSON数组。')
    elif task['unit_id']=='tickets':
        if set(inputs) != {'ticket'}:
            raise ValueError('工单输入需要ticket值。')
    else:
        raise ValueError('批次自选追踪当前使用公开案例，不假装执行未登记的输入。')
    if len(json.dumps(inputs,ensure_ascii=False,allow_nan=False))>8000:
        raise ValueError('自选输入过长。')
    return inputs


def _minutes_oracle(kind, values):
    invalid_type = sum(type(v) is not int for v in values)
    negatives = sum(type(v) is int and v<0 for v in values)
    total = sum(v for v in values if type(v) is int and (v>=0 or kind=='transfer'))
    return _minutes_result(total, invalid_type+(0 if kind=='transfer' else negatives),
                           negatives, invalid_type, kind=='extension')


def _ticket_oracle(kind, ticket):
    def result(level,reason):return {'level':level,'reason':reason}
    if type(ticket) is not dict:return result('error','invalid_ticket')
    if type(ticket.get('affected')) is not int or ticket['affected']<0:return result('error','invalid_affected')
    if type(ticket.get('downtime')) is not bool:return result('error','invalid_downtime')
    if kind!='main' and type(ticket.get('critical_service',False)) is not bool:return result('error','invalid_critical_service')
    if kind=='extension':
        if type(ticket.get('status','active')) is not str or ticket.get('status','active') not in ('active','maintenance'):return result('error','invalid_status')
        if type(ticket.get('approved',False)) is not bool:return result('error','invalid_approved')
    if ticket['downtime']:return result('urgent','downtime')
    if kind!='main' and ticket.get('critical_service',False):level,reason='high','critical_service'
    elif ticket['affected']>=10:level,reason='high','affected_threshold'
    else:level,reason='normal','normal'
    if kind=='extension' and level=='high' and ticket.get('status','active')=='maintenance' and ticket.get('approved',False):
        level,reason='normal','approved_maintenance'
    return result(level,reason)


def custom_validation_cases(task_id, predictions):
    task=get_task(task_id)
    cases, errors, seen = [], [], set()
    if not isinstance(predictions,list):
        return [], [{'case_id':None,'message':'自选输入列表格式错误。'}]
    custom=[r for r in predictions if isinstance(r,dict) and str(r.get('case_id','')).startswith('custom-')]
    for index,row in enumerate(custom):
        case_id=row.get('case_id')
        try:
            if index>=20:raise ValueError('每次最多执行20组自选输入。')
            if not isinstance(case_id,str) or not re.fullmatch(r'custom-[A-Za-z0-9_-]{1,50}',case_id):raise ValueError('自选行编号不合法。')
            if case_id in seen:raise ValueError('自选行编号重复。')
            seen.add(case_id)
            inputs=_custom_input(task,row)
            expected=(_minutes_oracle(task['kind'],inputs['values']) if task['unit_id']=='minutes'
                      else _ticket_oracle(task['kind'],inputs['ticket']))
            cases.append(dict(_case(case_id,'自选输入的实际执行',inputs,expected),visibility='custom'))
        except (ValueError,TypeError,KeyError,RecursionError) as exc:
            errors.append({'case_id':case_id,'message':str(exc)})
    return cases, errors


def _filled_number(value):
    if type(value) is str and re.fullmatch(r'-?\d+',value):
        return int(value)
    return value


def _normalize_prediction(value):
    if type(value) is dict:
        return {k:_normalize_prediction(v) for k,v in value.items()}
    return _filled_number(value)


def _differences(actual, expected, path=''):
    if type(expected) is dict and type(actual) is dict:
        diffs=[]
        for key in sorted(set(actual)|set(expected)):
            if key not in actual or key not in expected:
                diffs.append({'field':path+key,'submitted':actual.get(key),'expected':expected.get(key),'message':'字段缺少或多余。'})
            else:diffs.extend(_differences(actual[key],expected[key],path+key+'.'))
        return diffs
    if not strict_equal(actual,expected):
        return [{'field':path.rstrip('.'),'submitted':actual,'expected':expected,'message':'数值、类型或原因代码不一致。'}]
    return []


def _trace_expected(case, kind):
    records,limit=case['input']['records'],case['input'].get('limit')
    total=processed=rejected=valid=0
    rows=[]
    def state(index,reason):return {'index':index,'total_minutes':total,'processed_count':processed,'rejected_count':rejected,'stop_reason':reason}
    if kind!='main' and limit==0:
        return [state(-1,'processed_limit' if kind=='transfer' else 'valid_limit')]
    for index,value in enumerate(records):
        if kind!='transfer' and type(value) is int and value==-1:
            rows.append(state(index,'sentinel'));return rows
        processed+=1
        if type(value) is not int or value<0:rejected+=1
        else:total+=value;valid+=1
        reason='continue'
        count=processed if kind=='transfer' else valid
        if kind!='main' and limit is not None and count>=limit:
            reason='processed_limit' if kind=='transfer' else 'valid_limit'
        rows.append(state(index,reason))
        if reason!='continue':return rows
    if rows:rows[-1]['stop_reason']='exhausted'
    else:rows.append(state(-1,'exhausted'))
    return rows


def review_forms(taskdef, contract, predictions, trace):
    """Finite numerical review only. Never execute text or grade understanding."""
    task_id=taskdef if isinstance(taskdef,str) else taskdef['id']
    task=get_task(task_id)
    public={c['id']:c for c in validation_cases(task_id,'run')}
    custom,custom_errors=custom_validation_cases(task_id,predictions if isinstance(predictions,list) else [])
    available={**public,**{c['id']:c for c in custom}}
    prediction_rows=[];seen=set();valid_custom_inputs=set();valid_public=set()
    error_map={r['case_id']:r['message'] for r in custom_errors}
    for row in predictions if isinstance(predictions,list) else []:
        if not isinstance(row,dict):continue
        case_id=row.get('case_id')
        if not isinstance(case_id,str):
            prediction_rows.append({'case_id':None,'status':'incomplete','submitted':row.get('prediction'),'actual':row.get('prediction'),'expected':None,'differences':[],'message':'行编号必须是公开案例或custom-开头的文本。'});continue
        case=available.get(case_id)
        message=error_map.get(case_id)
        if case_id in seen:message='重复的行编号不计为独立样例。'
        seen.add(case_id)
        if not case:message=message or '先选择公开案例或填写有效自选输入。'
        if message:
            prediction_rows.append({'case_id':case_id,'status':'incomplete','submitted':row.get('prediction'),'actual':row.get('prediction'),'expected':None,'differences':[],'message':message});continue
        submitted=_normalize_prediction(row.get('prediction'))
        expected=case.get('expected')
        diffs=_differences(submitted,expected)
        has_blank=(submitted is None or '""' in json.dumps(submitted,ensure_ascii=False))
        status='incomplete' if has_blank else 'failed' if diffs else 'passed'
        prediction_rows.append({'case_id':case_id,'status':status,'submitted':submitted,'actual':submitted,'expected':expected,'differences':diffs,'message':'仅核对填写值与本合同预期，不是运行输出或理解评分。'})
        if status=='passed':
            if case_id.startswith('custom-'):valid_custom_inputs.add(json.dumps(case['input'],sort_keys=True,ensure_ascii=False))
            else:valid_public.add(case_id)
    if task['unit_id']=='minutes':
        coverage={'required_distinct_custom_inputs':4,'correct_distinct_custom_inputs':len(valid_custom_inputs),'complete':len(valid_custom_inputs)>=4}
    elif task['unit_id']=='tickets':
        coverage={'required_public_cases':list(public),'correct_public_cases':sorted(valid_public),'complete':set(public)<=valid_public}
    else:
        coverage={'required_public_cases':[],'complete':True}
    pstatus='not_applicable' if task['unit_id']=='batch' and not prediction_rows else ('failed' if any(r['status']=='failed' for r in prediction_rows) else 'passed' if prediction_rows and coverage['complete'] and all(r['status']=='passed' for r in prediction_rows) else 'incomplete')
    trace_rows=[];found=set();required=[]
    if task['unit_id']=='batch':
        expected_trace={(cid,r['index']):r for cid,c in public.items() for r in _trace_expected(c,task['kind'])}
        required=[('walkthrough',r['index']) for r in _trace_expected(public['walkthrough'],task['kind'])]
        for row in trace if isinstance(trace,list) else []:
            if not isinstance(row,dict):continue
            cid=row.get('case_id');index=_filled_number(row.get('index'));key=(cid,index)
            expected=expected_trace.get(key) if type(index) is int and isinstance(cid,str) else None
            if not expected or key in found:
                trace_rows.append({'case_id':cid,'index':index,'status':'failed','submitted':row,'actual':row,'expected':None,'differences':[],'message':'此行位于停止后、不属于公开输入，或索引重复；不能虚构额外消费。'});continue
            found.add(key)
            submitted={k:_filled_number(row.get(k)) for k in expected}
            diffs=_differences(submitted,expected)
            blank=any(v is None or v=='' for v in submitted.values())
            trace_rows.append({'case_id':cid,'index':index,'status':'incomplete' if blank else 'failed' if diffs else 'passed','submitted':submitted,'actual':submitted,'expected':expected,'differences':diffs,'message':'逐行合同状态核对；推理和停止理由说明仍待人工评阅。'})
        complete=all(key in found for key in required)
        tstatus='failed' if any(r['status']=='failed' for r in trace_rows) else 'passed' if complete and all(r['status']=='passed' for r in trace_rows) else 'incomplete'
        tcoverage={'required_case':'walkthrough','required_rows':len(required),'submitted_required_rows':sum(k in found for k in required),'complete':complete}
    else:tstatus='not_applicable';tcoverage={'complete':True}
    return {'predictions':{'status':pstatus,'rows':prediction_rows,'coverage':coverage},
            'trace':{'status':tstatus,'rows':trace_rows,'coverage':tcoverage},
            'contract':{'status':'manual_review_required','submitted':bool(isinstance(contract,str) and contract.strip()),'message':'合同歧义、变量含义、原因论证和兼容说明需要按教学标准人工阅读；非空不计正确。'},
            'understanding_verified':False,'automatic_mastery':False,
            'notice':'填写值与预期的比较不是程序运行事实；真实输出见case_results。'}
