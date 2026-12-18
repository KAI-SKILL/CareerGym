"""Read-only projection of the original scope and current unit coverage.

The frozen plan is not a completion ledger. A sample can touch a domain without
implementing every requirement in it; no learner state is read or written here.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path


PLAN_PATH = Path(__file__).resolve().parent / 'docs' / 'full_plan' / 'capability_map.json'
ROUTE_NAMES = {
    'software': '软件与后端', 'data': '数据工程与分析',
    'predictive_ai': '预测式 AI', 'retrieval_generative_ai': '检索与生成式 AI',
    'optimisation': '优化与求解',
}
CONDITION_NAMES = {
    'advanced_time_reporting': '选择进阶时间报表',
    'python_baseline_comparison': '选择 Python 基线对照',
    'self_built_api': '独立编写 API', 'full_service': '独立构建完整服务',
    'real_model': '连接真实模型',
    **ROUTE_NAMES,
}
UNITS = [
    {
        'id': 'P-CSV-01', 'title': '从一份订单开始', 'course': 'python', 'href': '/',
        'stage_ids': ['S05'], 'domain_ids': ['D02', 'D03', 'D04'],
        'source_requirement_ids': ['Q004', 'Q007', 'Q008'],
        'operation': '编辑真实 CSV 和 Python，预测后运行，再换数据与条件提交。',
        'evidence': '真实文件、代码快照、Python 返回值、错误与帮助记录。',
        'implementation': '完整样例已实现', 'engineering': '已有 B5 工程回归',
        'human_validation': '真人教学校准待验证',
        'boundary': '覆盖文件统计样例；不能代替全部基础表达、文件协议、CLI、原子写入或测试调试要求。',
    },
    {
        'id': 'SQL-P01', 'title': '让三张表说清一件事', 'course': 'sql', 'href': '/sql',
        'stage_ids': ['S08'], 'domain_ids': ['D07'],
        'source_requirement_ids': ['Q022', 'Q023'],
        'operation': '观察客户、订单和明细；实际执行 SQL，比较连接、分组与新需求。',
        'evidence': 'SQLite 结果、查询与数据版本、多输入检查和帮助记录。',
        'implementation': '14 步样例已实现', 'engineering': '已有 B5 工程回归',
        'human_validation': '真人教学校准待验证',
        'boundary': 'SQLite 三表查询样例；PostgreSQL、事务和文件数据库报告闭环仍需独立建设。',
    },
    {
        'id': 'DOCKER-D01', 'title': '服务启动了，为什么还不能用', 'course': 'docker', 'href': '/docker',
        'stage_ids': ['S21', 'S22'], 'domain_ids': ['D11'],
        'source_requirement_ids': ['Q052', 'Q053'],
        'operation': '使用提供的双服务骨架，收集故障证据、修复配置并核对重建后的原数据。',
        'evidence': '真实容器、HTTP、SQL、日志、容器实例与命名卷证据。',
        'implementation': '22 步样例已实现', 'engineering': '真实容器全链与 Windows 实机待验收',
        'human_validation': '真人教学校准待验证',
        'boundary': 'API 与数据库骨架由提供者给出，不计独立 API 开发；D02、完整发布恢复与更广 Q053 目标仍保留。',
    },
    {
        'id': 'GIT-P01', 'title': '把一次修改交给下一位同事', 'course': 'git', 'href': '/git',
        'stage_ids': ['S06'], 'domain_ids': ['D01'],
        'source_requirement_ids': ['Q031', 'Q038'],
        'operation': '观察工作区、暂存区与提交，选择边界、真实提交，再从固定提交检出运行。',
        'evidence': '真实 Git 差异、提交与文件身份、忽略边界、新目录运行结果。',
        'implementation': '已有局部单元', 'engineering': '已有 B6 真实 Git 工程检查与浏览器交付',
        'human_validation': '真人教学校准待验证',
        'boundary': '这是 S06 早期 Git；Q031 后期报告仓库、分支与语义冲突、依赖环境审计留在 S11，不计整张 Q031 或 D01 完成。',
    },
    {
        'id': 'RULES-MINUTES', 'unit_key': 'minutes', 'title': '把排班工时说成明确规则',
        'course': 'rules', 'href': '/rules?unit=minutes',
        'stage_ids': ['S02'], 'domain_ids': ['D02'], 'source_requirement_ids': ['Q002'],
        'operation': '确认排班状态、分钟单位与取消规则；手算输入，填写合同，再运行提供的函数与循环骨架。',
        'evidence': '合同、变量含义、独立手算样例、固定返回结构与真实 Python 执行结果。',
        'implementation': '三个条件实例已实现', 'engineering': '真实 Python、独立 HTTP 与浏览器检查通过',
        'human_validation': '真人教学校准待验证',
        'boundary': '明确对应 Q002；提供函数和循环骨架，不计独立循环或函数设计，也不代表整个 S02/D02 完成。',
        'task_variants': [
            {'id': 'minutes-main', 'kind': 'main', 'title': '负数非法、零可接受的分钟合同'},
            {'id': 'minutes-transfer', 'kind': 'transfer', 'title': '负数改为批准冲销，先改合同与样例'},
            {'id': 'minutes-extension', 'kind': 'extension', 'title': '增加拒绝原因分组并保留原字段语义'},
        ],
    },
    {
        'id': 'RULES-TICKETS', 'unit_key': 'tickets', 'title': '让工单优先级有据可查',
        'course': 'rules', 'href': '/rules?unit=tickets',
        'stage_ids': ['S02'], 'domain_ids': ['D02'], 'source_requirement_ids': ['Q003'],
        'operation': '编写决策表与分级函数，核对停机优先、人数阈值、错误输入和新增条件的插入位置。',
        'evidence': '分级函数、原因代码表、重叠与阈值决策表、变更说明及真实 Python 返回结果。',
        'implementation': '三个条件实例已实现', 'engineering': '真实 Python、独立 HTTP 与浏览器检查通过',
        'human_validation': '真人教学校准待验证',
        'boundary': '明确对应 Q003 的支持工单；不使用真实个人信息，不将这一套优先级规则推广为全部条件分支能力。',
        'task_variants': [
            {'id': 'tickets-main', 'kind': 'main', 'title': '停机优先与十人阈值'},
            {'id': 'tickets-transfer', 'kind': 'transfer', 'title': '关键服务也升为 high，保留旧行为'},
            {'id': 'tickets-extension', 'kind': 'extension', 'title': '维护窗口仅在未停机且已审批时降级'},
        ],
    },
    {
        'id': 'RULES-BATCH', 'unit_key': 'batch', 'title': '说清每条记录何时处理、何时停止',
        'course': 'rules', 'href': '/rules?unit=batch',
        'stage_ids': ['S02'], 'domain_ids': ['D02'], 'source_requirement_ids': ['Q004'],
        'operation': '先逐步追踪批次状态，再编写循环、累计和停止判断；核对结束后的记录与原输入未被改动。',
        'evidence': '批处理函数、逐步状态表、计数口径、终止原因与真实 Python 执行结果。',
        'implementation': '三个条件实例已实现', 'engineering': '真实 Python、独立 HTTP 与浏览器检查通过',
        'human_validation': '真人教学校准待验证',
        'boundary': '明确对应 Q004；区分结束标记、消费条数与有效记录上限，不把批处理样例当成整个 S02/D02 已完成。',
        'task_variants': [
            {'id': 'batch-main', 'kind': 'main', 'title': '-1 结束，其他负数跳过并计数'},
            {'id': 'batch-transfer', 'kind': 'transfer', 'title': '取消结束标记，改用批次处理数量'},
            {'id': 'batch-extension', 'kind': 'extension', 'title': '限制有效记录数并区分停止原因'},
        ],
    },
    {
        'id': 'PROJECT-OPS-DATA', 'project_key': 'ops-data-pipeline',
        'title': '交付可追溯的订单数据管道与业务报告',
        'course': 'projects', 'href': '/projects?project=ops-data-pipeline',
        'stage_ids': ['S10', 'S26', 'S27'], 'domain_ids': ['D07', 'D12', 'D13'],
        'source_requirement_ids': ['Q030', 'Q063', 'Q065', 'Q066', 'Q067'],
        'operation': '在终端建独立项目目录，核对输入合同、隔离与对账，运行真实 SQLite 管道、重试和修订，再提出独立变更。',
        'evidence': '源码与 SQL、原始输入、质量与运行记录、真实数据库、业务报告和独立变更评阅。',
        'implementation': '分阶段项目材料与本地实操流程已实现',
        'engineering': 'Linux 构建、真实验收与源码导出通过；Windows 实机、GitHub 上传与远端 CI 待完成',
        'human_validation': '独立变更与真人教学校准待人工评阅',
        'boundary': '订单场景只映射原要求的局部能力；提供者参考实现不计学习者独立编程。Q067 的历史 as-of 查询仍是未提供答案的独立任务；不替代全部班次规则、多源键碰撞、隔离补录或生产数据平台要求。',
    },
    {
        'id': 'PROJECT-TICKET-API', 'project_key': 'support-ticket-api',
        'title': '构建可重试、可验证的支持工单 API',
        'course': 'projects', 'href': '/projects?project=support-ticket-api',
        'stage_ids': ['S16', 'S18'], 'domain_ids': ['D09', 'D10'],
        'source_requirement_ids': ['Q041', 'Q043', 'Q094'],
        'operation': '在终端组装 FastAPI 与 SQLite 项目，通过独立 HTTP 客户端验证合同、幂等冲突和版本更新，再完成个人变更。',
        'evidence': '请求响应合同、真实 HTTP 结果、持久化与重启证据、重复请求/冲突测试及个人修改差异。',
        'implementation': '分阶段项目材料与本地实操流程已实现',
        'engineering': 'Linux 构建、真实验收与源码导出通过；Windows 实机、GitHub 上传与远端 CI 待完成',
        'human_validation': '独立变更与真人教学校准待人工评阅',
        'boundary': '仅覆盖 S16/S18 和 Q041/Q043/Q094 的工单场景局部；不含可信认证、对象授权、跨租户重放隔离或 PostgreSQL。SQLite 乐观版本不等同原排班容量抢占与完整并发规则；提供者代码不计独立 API 设计。',
    },
    {
        'id': 'PROJECT-DELIVERY-ML', 'project_key': 'delivery-risk-ml',
        'title': '用真实训练与冻结评估交付配送风险模型',
        'course': 'projects', 'href': '/projects?project=delivery-risk-ml',
        'stage_ids': ['S30', 'S31'], 'domain_ids': ['D14', 'D15'],
        'source_requirement_ids': ['Q071', 'Q073', 'Q074', 'Q075', 'Q076'],
        'operation': '声明预测时点，按时间切分，比较基线并实际训练 scikit-learn 流水线；冻结决策后核对测试与重载预测。',
        'evidence': '数据与标签可用时点、真实训练模型、切分身份、基线与预测文件、指标与阈值策略、个人变更记录。',
        'implementation': '分阶段项目材料与本地实操流程已实现',
        'engineering': 'Linux 构建、真实验收与源码导出通过；Windows 实机、GitHub 上传与远端 CI 待完成',
        'human_validation': '独立变更与真人教学校准待人工评阅',
        'boundary': '合成配送数据上的局部训练与 CLI 预测；Q076 每日复核容量仍是未提供答案的独立任务。不代表全部 S30/S31、真实 HTTP 模型服务、生产监控或真实业务成效；参考实现不计独立迁移。',
    },
    {
        'id': 'PROJECT-SHIFT-QUALITY', 'project_key': 'shift-quality-lab',
        'title': '用反例、红绿反馈与隔离证据守住排班规则',
        'course': 'projects', 'href': '/projects?project=shift-quality-lab',
        'stage_ids': ['S03', 'S05', 'S12'], 'domain_ids': ['D03', 'D04'],
        'source_requirement_ids': ['Q009', 'Q010', 'Q011', 'Q033', 'Q034', 'Q037'],
        'operation': '先手算独立预期，再运行断言与 pytest；复现已知缺陷、检查跨调用状态和夹具隔离，对照重构前后的行为。',
        'evidence': '输入与手算表、真实失败和恢复记录、最小缺陷工单、单独/整套/反序运行、CLI 产物与个人修改。',
        'implementation': '分阶段项目材料与本地实操流程已实现',
        'engineering': '提供者 Linux 独立构建、真实 pytest/故障/隔离验收与源码导出通过；Windows 实机、GitHub 上传与远端 CI 待完成',
        'human_validation': '独立测试设计、独立变更与真人教学校准待人工评阅',
        'boundary': '仅映射排班测试与重构的局部；提供者测试、已知缺陷和参考修复不证明学习者会独立设计测试。含冻结 CSV/SQLite 单体与纯核心的行为对照，但不交付生产数据库适配器或完整 Q037 数据库工单；每日工时迁移、临时数据库夹具与 HTTP 入口仍未完成，规划分配不计已发生工时成本。',
    },
    {
        'id': 'PROJECT-SHIFT-PG', 'project_key': 'shift-allocation-pg',
        'title': '在真实 PostgreSQL 中验证分配、授权与容量竞争',
        'course': 'projects', 'href': '/projects?project=shift-allocation-pg',
        'stage_ids': ['S13', 'S17', 'S18', 'S19'], 'domain_ids': ['D04', 'D08', 'D09', 'D10'],
        'source_requirement_ids': ['Q035', 'Q042', 'Q043', 'Q044', 'Q046'],
        'operation': '运行真实 PostgreSQL 和 HTTP 服务，直接查 SQL 核对事务、重启和授权；以多连接同步请求检查不同事件争容量与同事件重放。',
        'evidence': '数据库身份、HTTP/SQL 对照、故障前后两表状态、可信身份权限矩阵、实际重叠竞争证据与个人变更评阅。',
        'implementation': '分阶段项目材料与本地实操流程已实现',
        'engineering': '提供者 Linux 独立构建、真实 PostgreSQL/HTTP/并发验收与源码导出通过；Windows 实机、GitHub 上传与远端 CI 待完成',
        'human_validation': '独立 API/事务设计、独立变更与真人教学校准待人工评阅',
        'boundary': '合成身份映射与本地 PostgreSQL 排班服务的局部；不是生产认证。S19 的稳定分页和 S14 迁移/性能仍保留原先修边界；库存迁移与原要求的全部变式未据此完成。旧 SQLite 工单项目不因此获得 PostgreSQL 或容量并发能力。',
    },
    {
        'id': 'PROJECT-ROSTER-OPT', 'project_key': 'roster-optimizer',
        'title': '用独立检查器与真实求解器构建可核验排班',
        'course': 'projects', 'href': '/projects?project=roster-optimizer',
        'stage_ids': ['S37'], 'domain_ids': ['D22'],
        'source_requirement_ids': ['Q101', 'Q102', 'Q103'],
        'operation': '区分事实、硬约束与目标，先用反例检验独立检查器和贪心基线，再以真实 CP-SAT 求解并用微型枚举核对最优成本。',
        'evidence': '规则版本与单位合同、每类违规反例、贪心失败的可行见证、真实求解版本/参数/状态与独立核验报告。',
        'implementation': '分阶段项目材料与本地实操流程已实现',
        'engineering': '提供者 Linux 独立构建、真实 OR-Tools/独立检查/微枚举验收与源码导出通过；Windows 实机、GitHub 上传与远端 CI 待完成',
        'human_validation': '独立建模、独立变更与真人教学校准待人工评阅',
        'boundary': '只映射 Q101–Q103 的明确支持规则与基础求解；次数上限不等于周工时、休息、跨周连续工作或公平政策，Q104/S38 尚未实现。参考求解成功不计学习者独立建模，未提供答案的迁移任务继续待人工评阅。',
    },
]


def dependency_closure(stages, target, route=None, conditions=None):
    """Return prerequisite-first nodes and explicit edge reasons for one target.

    ``conditions`` is a mapping of stage IDs to selected non-route branch names.
    S43 route branches are mutually exclusive and only ``route`` selects one.
    No selection means common prerequisites only, never all branches together.
    """
    nodes = {node['id']: node for node in stages}
    if len(nodes) != len(stages) or target not in nodes:
        raise ValueError('Unknown or duplicate capability stage')
    if route is not None and route not in ROUTE_NAMES:
        raise ValueError('Unknown route')
    conditions = conditions or {}
    for stage_id, choices in conditions.items():
        if stage_id not in nodes or not isinstance(choices, (list, tuple, set)):
            raise ValueError('Unknown conditional stage or invalid choices')
        allowed = nodes[stage_id].get('conditional_requirements', {})
        if any(choice not in allowed or choice in ROUTE_NAMES for choice in choices):
            raise ValueError('Unknown condition or route supplied as a condition')
    order, active, done, edges = [], set(), set(), []

    def visit(stage_id):
        if stage_id in active:
            raise ValueError('Cyclic capability dependency')
        if stage_id in done:
            return
        if stage_id not in nodes:
            raise ValueError('Missing prerequisite stage')
        active.add(stage_id)
        node = nodes[stage_id]
        requirements = [(parent, '共同前置') for parent in node['requires']]
        optional = node.get('conditional_requirements', {})
        selected = list(conditions.get(stage_id, []))
        if route in optional:
            selected.append(route)
        for branch in selected:
            requirements.extend((parent, CONDITION_NAMES.get(branch, branch)) for parent in optional[branch])
        for parent, reason in requirements:
            edge = {'stage_id': stage_id, 'requires_id': parent, 'reason': reason}
            if edge not in edges:
                edges.append(edge)
            visit(parent)
        active.remove(stage_id)
        done.add(stage_id)
        order.append(stage_id)

    visit(target)
    return {'target': target, 'stage_ids': order, 'edges': edges,
            'route': route, 'selected_conditions': {key: sorted(value) for key, value in conditions.items()}}


def _coverage(unit_ids):
    return {'status': '有局部单元' if unit_ids else '待建设',
            'unit_ids': unit_ids, 'full_scope_completed': False,
            'learner_mastery': '此地图不判断个人掌握'}


def build_catalog():
    raw = PLAN_PATH.read_bytes()
    plan = json.loads(raw)
    domains = deepcopy(plan['domains'])
    stages = deepcopy(plan['capability_stage_nodes'])
    requirements = deepcopy(plan['coverage_rows'])
    routes = deepcopy(plan['routes'])
    units = deepcopy(UNITS)
    if (len(domains), len(stages), len(requirements), len(routes)) != (24, 47, 120, 5):
        raise ValueError('Original plan counts changed; review coverage before publishing')
    domain_ids = {d['id'] for d in domains}
    stage_ids = {s['id'] for s in stages}
    requirement_ids = {r['old_id'] for r in requirements}
    requirement_domains = {r['old_id']: r['target_domain'] for r in requirements}
    if len(domain_ids) != 24 or len(stage_ids) != 47 or requirement_ids != {f'Q{i:03d}' for i in range(1, 121)}:
        raise ValueError('Original plan identities are missing or duplicated')
    for unit in units:
        if any(x not in stage_ids for x in unit['stage_ids']) or any(x not in domain_ids for x in unit['domain_ids']):
            raise ValueError('Unit coverage references unknown scope')
        sources = unit.get('source_requirement_ids', [])
        if not sources or len(sources) != len(set(sources)) or any(x not in requirement_ids for x in sources):
            raise ValueError('Unit needs explicit, valid source requirements')
        if any(requirement_domains[x] not in unit['domain_ids'] for x in sources):
            raise ValueError('Unit source requirement is outside its declared domains')
        unit['source_scope'] = 'partial'
        unit['full_scope_completed'] = False
    for requirement in requirements:
        if requirement['target_domain'] not in domain_ids:
            raise ValueError('Original requirement has no domain')
        related = [u for u in units if requirement['old_id'] in u['source_requirement_ids']]
        rules = [u for u in related if u['course'] == 'rules']
        requirement['implementation'] = {
            'status': (rules[0]['implementation'] if rules else
                       '有局部实现，完整原要求尚未逐条验收' if related else '待建设'),
            'source_scope': 'partial' if related else 'unimplemented',
            'full_scope_completed': False,
            'related_unit_ids': [u['id'] for u in related],
            'mapping_note': ('以下单元明确引用这条原要求，覆盖仍按局部登记；完整要求、真实环境与真人证据须分别核对。' if related else
                             '未登记直接实现单元；同领域其他样例不作为这条原要求的覆盖证据。'),
        }
    for domain in domains:
        domain['implementation'] = _coverage([u['id'] for u in units if domain['id'] in u['domain_ids']])
        domain['requirement_ids'] = [r['old_id'] for r in requirements if r['target_domain'] == domain['id']]
    for stage in stages:
        if any(d not in domain_ids for d in stage['domains']):
            raise ValueError('Stage refers to an unknown domain')
        stage['implementation'] = _coverage([u['id'] for u in units if stage['id'] in u['stage_ids']])
        stage['domain_requirement_ids'] = [r['old_id'] for r in requirements if r['target_domain'] in stage['domains']]
        stage['requirement_mapping_note'] = '这些是所属领域的完整要求；单一阶段或样例不自动覆盖它们。'
        stage['common_closure'] = dependency_closure(stages, stage['id'])
    for route in routes:
        if route['id'] not in ROUTE_NAMES:
            raise ValueError('Unknown route in original plan')
        route['name'] = ROUTE_NAMES[route['id']]
        route['delivery_closure'] = dependency_closure(stages, 'S47', route['id'])
        route['view_note'] = ('核心领域用于筛选候选能力，不表示这些领域的每个阶段都必须先学完。'
                              '下列默认依赖从完整作品交接 S47 追溯，仅加入当前路线分支；其他条件需明确选择后才生效。'
                              '专项学习与完整作品交付不同：例如优化 S37/S38 本身不强制数据库服务，'
                              '而 S47 包含 S42 的持久化纵向切片及原 Q113 的真实数据库要求。可打开单个阶段查看它自己的前置。')
    return {
        'schema_version': 1,
        'title': '完整课程地图',
        'plan_version': plan['version'],
        'plan_sha256': hashlib.sha256(raw).hexdigest(),
        'counts': {'domains': 24, 'stages': 47, 'requirements': 120, 'routes': 5, 'units': len(units)},
        'notes': [
            '24 个领域是能力组织，47 个节点是候选能力阶段；它们不是已经生成的课数。',
            '120 条原要求保留完整任务、产物、验收和新条件；已登记不等于已实现、已验证或已学会。',
            '地图仅浏览范围与前置，不读写学习成绩，也不提供总体掌握百分比。',
            '原规划的旧状态属于设计基线；当前实现以单元卡片与覆盖说明为准。',
        ],
        'dependency_semantics': plan['dependency_semantics'],
        'condition_names': CONDITION_NAMES,
        'phases': deepcopy(plan['phases']),
        'domains': domains, 'stages': stages, 'requirements': requirements,
        'routes': routes, 'units': units,
    }
