"""Public teaching content: contracts, decisions and traces are distinct activities.

Executable cases and private help belong to rules_tasks. These descriptions are
not execution evidence, automatic judgments of explanations, or learner mastery.
"""
from copy import deepcopy


def _step(id, title, explanation, instructions, expected, recovery):
    return {"id": id, "title": title, "explanation": explanation,
            "instructions": instructions, "expected": expected, "recovery": recovery}


def _prompt(id, label, prompt):
    return {"id": id, "label": label, "prompt": prompt}


def _column(key, label, prompt):
    return {"key": key, "label": label, "prompt": prompt}


MINUTES = {
    "id": "minutes", "source_requirement": "Q002", "stage_id": "S02",
    "title": "先把工时话语写成合同", "subtitle": "合同、变量意义与独立手算",
    "activity_type": "contract_and_predictions",
    "goal": "说清输入、单位、边界和返回结构，先写预期，再用已提供程序核对。",
    "provided": ["主任务提供可以直接运行的函数与循环；本课开头不要求自己写循环。",
                 "课程提供隔离运行和JSON展示；真正计算结果来自函数返回对象。"],
    "not_claimed": ["运行提供的代码不证明你已独立编写循环或设计函数。",
                    "合同与变量说明保存成功不等于解释已评阅；至少四组手算要先自己填写。"],
    "contract_prompts": [
        _prompt("ambiguities", "先问清三件事", "排班状态是什么？单位是否为分钟？取消记录是否计入？当前列表没有状态字段，不能假装程序能自行辨认。"),
        _prompt("input", "输入与前置约定", "本例只接收由上游按状态规则筛选后的分钟列表，非列表为TypeError；写清整数、零、负数、布尔值及字符串各如何处理。"),
        _prompt("output", "返回合同", "列出返回字段和单位。空列表、全非法列表也必须返回相同字段；调用者读取对象，不解析print文字。"),
        _prompt("boundaries", "边界与变更", "写清本任务的负数含义和类型边界；切换冲销或原因分组时，先记录哪些规则变化、哪些不变。"),
    ],
    "variable_prompts": [
        _prompt("value", "当前记录", "value表示本次看到的哪一条分钟记录？它与整个列表有什么区别？"),
        _prompt("total_minutes", "有效分钟累计", "total_minutes记录的是什么，初始为什么为0，什么时候变化？"),
        _prompt("invalid_count", "无效条数累计", "invalid_count数的是记录条数还是分钟？一个非法值会让它怎样变化？"),
    ],
    "prediction_columns": [
        _column("input", "自己选择的输入", "用JSON数组填写；至少四组不同边界，不能四行复制同一例。"),
        _column("expected", "运行前的返回预期", "用JSON对象填写完整返回字段，先独立手算再运行。"),
        _column("reason", "判断根据", "指出哪条记录累计、哪条被拒绝，以及本模式的负数含义。"),
    ],
    "minimum_prediction_rows": 4,
    "variants": {
        "main": {
            "task_id": "minutes-main", "title": "主合同：负数不合法，零合法",
            "rule_notes": ["只接受真正的整数；布尔值、浮点数、字符串和null不转成分钟。",
                           "非负整数累加；负整数和类型错误各计一条无效。",
                           "提供者示例：[30,0,-5,90]的返回是120分钟、1条无效；不要把这一行抄四遍当独立手算。"],
            "steps": [
                _step("clarify", "先把业务问题问清", "一句‘算一下工时’没有说明状态、单位和取消记录；本程序只看分钟值。",
                      ["填写三项业务歧义及本例采用的前置约定。", "把类型、零和负数规则写进合同，不让程序偷偷猜。"],
                      "合同说明列表由谁筛选，以及程序实际能够判断的字段。", "无法从列表回答状态问题时注明上游约定，不编造字段。"),
                _step("variables", "读懂提供的程序在记什么", "先读给定函数；循环和返回结构已经提供，你要说明变量的业务意义。",
                      ["在变量说明中分别解释当前记录、总分钟和无效条数。", "找出return，把它与屏幕打印的展示区分开。"],
                      "知道哪个变量数条数，哪个变量累加分钟。", "混淆时只拿一条0和一条负数，在纸上分别走一次。"),
                _step("predict", "先手算至少四组不同输入", "独立预期是后来发现错误的依据；运行后照抄结果不算运行前预测。",
                      ["自己写至少四组：普通混合、空列表、全非法、零或类型边界。", "逐组填写完整返回对象和理由，再保存。", "不要提前看提示中的参考结果。"],
                      "每组有明确输入和运行前预期；空与全非法仍保留返回字段。", "写不出预期时回到合同，先缩到一条记录，再扩成列表。"),
                _step("compare", "用真实执行核对自己的预期", "这次运行的是提供者已经写好的主程序；比较帮助你核对合同理解，不给独立编程盖章。",
                      ["保存后运行提供程序，读取实际返回与错误。", "找第一组不一致，判断是合同、手算、输入格式还是代码被改动。", "在说明里记录为什么修改自己的判断。"],
                      "预期和实际可逐组对照，解释仍待人工核对。", "执行失败保留手算和合同；不要用打印正确文字替代返回对象。"),
            ],
        },
        "transfer": {
            "task_id": "minutes-transfer", "title": "迁移：负数是已批准冲销",
            "rule_notes": ["本实例中的负整数均已由业务流程批准，直接参与总额；没有额外审批字段。",
                           "总额可以为负，不截断成0；类型错误仍拒绝，零仍合法。",
                           "先修订合同和预期，再修改给出的TODO；不要求凭空重写整个循环。"],
            "steps": [
                _step("change_contract", "先改负数的业务含义", "相同输入在不同合同下可以有不同结果；不能把主任务记录悄悄改成冲销模式。",
                      ["写明每个负数已获批准及其计入规则。", "保留整数类型和固定返回字段约定。", "先用正负抵消、负总额、空列表和类型错误四类输入手算。"],
                      "新合同允许负总额；新的四组预期属于这个实例。", "仍把负数计无效时先核对当前模式，不改旧任务的历史。"),
                _step("change_rule", "只改合同要求变化的部分", "给定骨架继续负责遍历和返回；你要调整负数判断，而非把所有输入强制转整数。",
                      ["补全TODO，保留类型错误处理。", "运行自己的预期，再核对公开反例。"],
                      "负整数进入总额，类型边界与返回结构保持。", "失败先区分负数被拒绝、总额被截断和非法类型被转换三种问题。"),
                _step("compare_modes", "说明新旧合同为什么不同", "比较的是业务约定，而不是宣布一个程序永远正确。",
                      ["选择同一个含负数输入，写出两个实例各自的预期。", "注明帮助使用情况和未验证的输入。"],
                      "能解释变化来自合同，旧主任务仍独立保留。", "若引用的是旧模式运行记录，切回新模式重新核对。"),
            ],
        },
        "extension": {
            "task_id": "minutes-extension", "title": "新增条件：拒绝要有原因分组",
            "rule_notes": ["此实例回到主合同：负数非法，不沿用冲销变式。",
                           "保留total_minutes和invalid_count；新增rejected_by_reason，固定包含negative和invalid_type。",
                           "原因分组相加等于invalid_count；零仍合法，空列表也保留全部字段。"],
            "steps": [
                _step("compatible_fields", "先列旧字段和新增字段", "扩充输出不能顺便改变原来有效总分钟的含义。",
                      ["写清两个兼容字段和新的分组字段。", "说明负整数与类型错误分别进入哪个组，布尔值不算整数。"],
                      "兼容性说明可以与主合同逐项对照。", "误用冲销规则时恢复本实例负数非法约定，不改迁移实例。"),
                _step("group_cases", "先设计能区分两种拒绝的输入", "只测一个负数不能证明类型组或空输入结构正确。",
                      ["至少四组独立手算覆盖负数、非法类型、空列表及混合有效输入。", "给每组写全原因对象，即使某组计数为0。"],
                      "分组之和与无效总条数可核对。", "总数对不上时逐条只归一组，避免同一记录重复拒绝。"),
                _step("extend_run", "补充分组，再重验旧行为", "程序应返回结构化原因，不把原因拼成供人猜的打印文本。",
                      ["补全骨架的分组处理并运行。", "同时核对旧总分钟、旧无效条数和新增原因字段。", "记录哪些旧输入行为没有变化。"],
                      "结构与算术由真实执行核对；兼容性解释另外评阅。", "新增字段通过但旧总数失败时仍未完成，保留失败记录再修正。"),
            ],
        },
    },
}


TICKETS = {
    "id": "tickets", "source_requirement": "Q003", "stage_id": "S02",
    "title": "让工单规则有顺序和依据", "subtitle": "决策表、原因代码与分支实现",
    "activity_type": "decision_table",
    "goal": "先展开重叠条件与边界，再实现带原因代码的分类，并保持旧规则。",
    "provided": ["函数入口、输入格式、规则合同和运行器已提供；不用真实个人信息。"],
    "not_claimed": ["决策表填满不证明优先级合理，需和实际输入、代码结果一起核对。",
                    "原因代码是合同的一部分；只返回级别或只写说明均不完整。"],
    "contract_prompts": [
        _prompt("input", "字段与非法输入", "downtime为布尔值；affected为非负真正整数。先写错误处理，再安排有效输入的业务优先级。"),
        _prompt("output", "级别和原因", "列出每个分支的level与reason，使用当前任务合同指定的代码。"),
        _prompt("priority", "重叠条件顺序", "多个条件同时为真时哪一个决定结果？为什么停机不能被人数或维护状态盖掉？"),
        _prompt("change", "新条件如何保留旧行为", "说明新增字段缺省值、插入位置，以及必须重跑的原边界。"),
    ],
    "decision_columns": [
        _column("input", "工单输入", "填写JSON对象；包含能区分重叠条件、9/10边界和非法输入的行。"),
        _column("expected", "预期返回", "填写包含level与reason的JSON对象；非法输入按当前合同返回错误。"),
        _column("reason", "先命中的规则", "标注是输入校验、停机、人数、关键服务还是已审批维护。"),
    ],
    "reason_codes": [
        {"code": "downtime", "meaning": "有效工单中发生停机，级别urgent。"},
        {"code": "critical_service", "meaning": "关键服务变式中未停机但涉及关键服务，级别high；优先于人数原因。"},
        {"code": "affected_threshold", "meaning": "未被更高优先级规则决定、受影响人数至少10，级别high。"},
        {"code": "normal", "meaning": "其余有效工单为normal；原本normal的审批维护工单仍用此原因。"},
        {"code": "approved_maintenance", "meaning": "仅新增条件中原high、未停机、维护且已审批，降为normal。"},
        {"code": "invalid_ticket", "meaning": "输入不是工单对象，level为error。"},
        {"code": "invalid_affected", "meaning": "人数缺失、为负或不是真正整数，level为error。"},
        {"code": "invalid_downtime", "meaning": "downtime不是真正布尔值，level为error。"},
        {"code": "invalid_critical_service", "meaning": "迁移/新增条件的关键服务字段类型不正确，level为error。"},
        {"code": "invalid_status", "meaning": "新增条件的status不是active或maintenance，level为error。"},
        {"code": "invalid_approved", "meaning": "新增条件的approved不是真正布尔值，level为error。"},
    ],
    "validation_order": ["先验证工单对象，再验证affected和downtime。",
                         "迁移再验证critical_service；新增条件继续验证status和approved。",
                         "遇到首个非法字段返回相应error；所有输入合法后，才判断业务优先级。"],
    "variants": {
        "main": {
            "task_id": "tickets-main", "title": "主规则：先停机，再看人数",
            "rule_notes": ["先校验输入；人数负数或非真正整数不能归为normal，即使downtime为真也不能隐藏非法输入。",
                           "有效输入中：停机为urgent；否则人数至少10为high；其他为normal。"],
            "steps": [
                _step("table", "先铺开决策表", "分支是否正确，要看条件交叉处，而不是只看一条典型输入。",
                      ["先填写页面给出的停机、人数边界和非法输入决策行。", "用‘新增自选工单’补自己设计的人数0/9/10/11、条件重叠或非法类型输入。", "给每行写level和reason，不先运行抄结果。"],
                      "表中包含阈值两侧、条件重叠与错误输入。", "在重叠行里先指出两个同时成立的条件；自选输入保存运行前不冒充已执行。"),
                _step("reason_codes", "把结果和原因同时写清", "urgent/high/normal只说结果；reason让后续报表知道为何这么分。",
                      ["对照当前任务合同记下原因代码。", "说明人数校验为何在业务分级之前。"],
                      "每个返回分支有合法级别和对应原因。", "不要用任意中文句子替代要求的代码；解释写在说明区。"),
                _step("implement", "按表实现条件分支", "骨架提供函数入口，你负责判断先后；不以是否长得像参考代码评分。",
                      ["先处理非法输入，再实现停机、人数、其余情况。", "运行并逐行对照决策表。"],
                      "人数10满足high，停机在有效输入中优先。", "结果不符时定位第一行错误及命中分支，不同时乱改多条规则。"),
                _step("counterexample", "让反例推翻看似可用的规则", "只用大人数的停机例，可能看不出停机被人数覆盖。",
                      ["运行公开组里的低人数停机和恰好10，再用完整检查核对其他反例。", "修正后重跑整组旧例，保存前后差异。"],
                      "错误优先级和边界可以由具体输入暴露。", "测试通过只说明已测合同；优先级解释仍需人工核对。"),
            ],
        },
        "transfer": {
            "task_id": "tickets-transfer", "title": "迁移：关键服务也可以升为high",
            "rule_notes": ["critical_service为布尔值，缺省false；缺少新字段的旧工单保持原结果。",
                           "先校验，再停机urgent；未停机时关键服务或人数至少10为high。",
                           "原因代码的重叠选择按当前任务合同，不用两个并列if让后写结果覆盖前面。"],
            "steps": [
                _step("new_rows", "先补关键服务的决策行", "新规则最有价值的例子是人数不足10但关键服务受影响。",
                      ["填写新实例公开表中的低人数关键服务行。", "用‘新增自选工单’补停机且关键服务真、缺少新字段或非法布尔值，先预测再运行。"],
                      "能区分新增行为与必须不变的旧行为。", "不要只测试人数本来就足够10的关键服务工单。"),
                _step("insert_rule", "在不覆盖停机的位置插入规则", "满足新high条件不意味着可以把urgent降成high。",
                      ["先标出新规则在旧优先级中的位置，再补空白判断。", "运行新行和原阈值、停机、错误输入回归。"],
                      "关键服务支持新增high，停机和旧工单输出保持。", "停机降级时先查条件顺序，保留错误记录再修。"),
                _step("explain_change", "交代变了什么、没变什么", "变更说明应指向具体表行和运行，不以一句‘向后兼容’代替。",
                      ["列出新触发例与旧回归例。", "说明缺省false及原因代码重叠选择。"],
                      "说明和当前实现可逐项对照。", "引用旧实例结果不足以证明新代码兼容，需本实例重跑。"),
            ],
        },
        "extension": {
            "task_id": "tickets-extension", "title": "新增条件：审批维护不能盖掉真实停机",
            "rule_notes": ["在关键服务规则上增加status与approved；缺省status='active'、approved=false。",
                           "status仅允许active或maintenance，approved为真正布尔值；先校验所有使用的字段。",
                           "停机仍urgent。未停机且维护已审批时，原high降到normal，reason为approved_maintenance；原normal保持normal原因。",
                           "维护未审批不能降级；没有新增字段时保持旧输入输出。"],
            "steps": [
                _step("overlaps", "把三种重叠冲突写到表里", "maintenance只是条件，不是见到就返回normal的总开关。",
                      ["填写公开表中的停机+维护+已审批行。", "填写维护未审批和已审批的公开行，说明各条件作用。", "新增自选的原normal、关键服务及缺省字段工单，预测后真实运行，再做完整检查。"],
                      "表里分别看得到停机优先、审批必要性与降级范围。", "表中没写approved时先补字段；不要把字符串'false'当布尔false。"),
                _step("maintenance_rule", "仅在允许范围降级", "本轮明确降级为high到normal，既不改urgent，也不把原normal改成另一原因。",
                      ["按合同补全判断并返回level和reason。", "运行重叠表，观察哪一个分支最后决定输出。"],
                      "批准维护只影响允许的high，停机与错误输入不被隐藏。", "停机被降级时先撤掉最前面的维护捷径，再按表重排。"),
                _step("regression", "新条件通过后再核对旧条件", "新例正确而旧例坏掉仍是变更失败。",
                      ["重跑人数9/10、停机低人数、关键服务低人数与非法输入。", "记录维护规则新增字段的默认行为。"],
                      "新增规则与旧回归一起有真实结果。", "保留失败的表行和代码快照，不用只看最后一次绿灯。"),
            ],
        },
    },
}


BATCH = {
    "id": "batch", "source_requirement": "Q004", "stage_id": "S02",
    "title": "先追踪一次循环，再决定怎样停止", "subtitle": "状态表、continue、break与两种上限",
    "activity_type": "state_trace",
    "goal": "逐项说明累计、拒绝、处理和停止，保留输入并在不同停止合同下实现循环。",
    "provided": ["函数入口和运行器已提供；主任务与两种变化使用各自实例。",
                 "迁移和新增条件只给空白实现骨架，不能继承主任务通过状态。",
                 "页面用列表练习；records合同允许逐项读取的可迭代记录，运行核验另检查停止后不多读。"],
    "not_claimed": ["最后总数正确不证明逐步追踪正确，状态表需另行核对。",
                    "已处理上限和有效上限是两种合同，不能用一个含糊计数器代替。"],
    "contract_prompts": [
        _prompt("input", "输入与类型", "records是按次取下一项的可迭代记录（页面用列表）；不能先list(records)把后面全读掉。str、bytes、dict或不可迭代输入为TypeError。记录内只接受真正整数；先判断类型，再认整数-1。"),
        _prompt("counts", "每个计数数什么", "说明total_minutes、processed_count、rejected_count；已处理=有效+拒绝，sentinel本身不计。"),
        _prompt("stop", "本实例怎样停止", "自然耗尽、整数-1、处理条数上限或有效条数上限：本实例有哪些，先遇到哪个就怎样返回？"),
        _prompt("limit", "上限边界", "主模式只允许None；两种变式的None表示无上限，非负真正整数设置上限。0立即停止不读记录，负数/bool/其他非整数为参数错误。"),
    ],
    "trace_columns": [
        _column("index", "准备读的下标", "读取从0开始；空输入或limit=0没有读取时用-1。停止之后不要再新增一行假装读过后续记录。"),
        _column("value", "当前记录", "保留类型，例如-1和-1.0在本合同中不同。"),
        _column("action", "这一步做什么", "累计、拒绝继续、遇标记停止或达到上限；给出理由。"),
        _column("total_minutes", "处理后的分钟", "写本步结束后的累计值。"),
        _column("processed_count", "处理条数", "只计真正处理过的有效与拒绝记录。"),
        _column("rejected_count", "拒绝条数", "结束标记不属于拒绝记录；无sentinel模式的-1则属于拒绝。"),
        _column("stop_reason", "是否停止及原因", "未停止选continue；停止填exhausted/sentinel/processed_limit/valid_limit中本模式允许的一项，空白表示尚未判断。"),
    ],
    "variants": {
        "main": {
            "task_id": "batch-main", "title": "主合同：-1结束，其他非法记录继续",
            "rule_notes": ["本模式limit为None；非负整数累计，整数-1立即停止，其他非法记录拒绝后继续。",
                           "sentinel不计processed_count或rejected_count，后续记录完全不处理。",
                           "停止原因只有sentinel或exhausted；输入不修改，重复调用结果一致。"],
            "steps": [
                _step("trace_first", "先逐行追踪原批次", "先用[20,-3,40,-1,100]填状态表，不直接猜最终总数。",
                      ["从三个计数为0开始，每次只看一条。", "遇-3说明为何继续，遇-1说明为何不再处理100。", "写出停止标记是否进入各计数的口径。"],
                      "每行有动作和更新后的状态，停止之后没有100的处理行。", "最后数字对不上时回到第一处分歧，不先照抄整个答案。"),
                _step("loop_body", "把状态动作写成循环", "continue跳过本条后续工作，break终止整个循环，两者不能互换。",
                      ["先分清类型，再处理结束标记和非法记录。", "按状态表补全循环，把累计变量留在循环外初始化。", "返回四个约定字段。"],
                      "拒绝后仍可处理后续合法记录，sentinel之后不再累计。", "处理条数错时逐项检查计数更新发生在停止判断前还是后。"),
                _step("edges", "核对空批次、全非法和重复调用", "循环必须处理没有有效记录的情况，也不能把上次总数带入下次。",
                      ["选择空列表、全非法等公开输入填写追踪并运行。", "再用完整检查核对首条标记、非法类型、输入不变和重复调用；查看实际检查结果。"],
                      "字段稳定，无原地删除或跨调用状态残留。", "不要用pop删除输入来规避后续读取；改回局部计数。"),
            ],
        },
        "transfer": {
            "task_id": "batch-transfer", "title": "迁移：没有结束标记，按处理条数停止",
            "rule_notes": ["本模式取消sentinel；-1与其他负数一样拒绝并计入processed_count。",
                           "limit=None表示不设上限，耗尽后返回exhausted；只有本模式的-1不会停止。",
                           "limit限制处理条数，包含有效与拒绝；达到后立即停止，reason为processed_limit。",
                           "耗尽但未达上限为exhausted；恰在最后一条达到上限仍是processed_limit，不额外看下一条。"],
            "steps": [
                _step("new_count", "先改计数合同，不复制旧break", "旧代码遇-1停止在这里是错误；上限数的是已处理，不是有效条数。",
                      ["选择公开输入[20,-3,40,-1,100]、limit=3追踪；再选择[4,-1,8]、limit=5的取消标记例。", "标出第二例的-1为什么会被拒绝而非结束；页面只切换已提供输入，不编辑其limit。"],
                      "拒绝条目也消耗处理配额，两组停止位置可比较。", "如果跳过非法项却没占配额，回头核对processed_count口径。"),
                _step("blank_loop", "从空白骨架实现新停止机制", "函数入口给定，循环由你根据新状态表组织；这不是修改一个预填答案开关。",
                      ["先校验limit，处理0，再逐条更新状态。", "达到处理上限马上返回，不为探测后续而再读一条。", "运行自己的追踪输入与公开反例。"],
                      "limit=0没有消费，有限上限与自然耗尽明确区分。", "参数错误属于调用合同问题；不要把负上限默认为0。"),
                _step("compare_stops", "说明旧标记与新上限的差别", "两个模式可能碰巧总分钟相同，但停止原因与处理条数不同。",
                      ["用含-1的输入对照两个实例。", "说明取消sentinel后，原来被忽略的内容什么时候会被处理。"],
                      "解释引用真实状态和运行，不能只比较最后总数。", "确认对照属于两个独立实例，不用旧通过替代新条件。"),
            ],
        },
        "extension": {
            "task_id": "batch-extension", "title": "新增条件：保留-1，但限制有效条数",
            "rule_notes": ["恢复主合同sentinel，limit只限制有效非负整数条数；拒绝项不消耗有效配额。",
                           "limit=None表示不设有效上限，但仍保留sentinel；没有标记时自然耗尽。",
                           "先遇sentinel为sentinel，先达到有效上限为valid_limit，自然耗尽为exhausted。",
                           "limit=0立即valid_limit，不读取输入；达到上限后不偷看下一项，即使它恰好是-1。"],
            "steps": [
                _step("valid_counter", "把有效配额与已处理条数分开", "有效条数不是当前数组下标，也不是processed_count。",
                      ["选择公开输入[20,-3,40,-1,100]且limit=2，逐项追踪到有效上限。", "单独在说明记录有效计数，同时在表中更新已处理与拒绝数。", "说明-3为什么不占有效配额，以及为什么尚未读取后面的-1。"],
                      "上限由有效计数触发，最终仍返回原四个字段。", "不能直接用循环下标比较limit；从状态表找被错误扣除的拒绝项。"),
                _step("stop_order", "决定究竟因什么先停止", "上限和sentinel可能相邻；先触发的机制决定原因，不能事后扫描剩余输入改理由。",
                      ["分别选择公开的先遇标记、达到有效上限、自然耗尽和limit=0输入追踪。", "在表里标出最后实际读取的项；额外边界通过完整检查观察。"],
                      "sentinel、valid_limit、exhausted不会被合成一个‘结束’。", "原因错时检查是否读取了停止之后的记录。"),
                _step("implement_limits", "从空白骨架实现并对照两种cap", "虽然名字都叫limit，迁移模式限制处理条数，本模式限制有效条数。",
                      ["根据状态表实现本模式，保留输入和重复调用稳定性。", "用同一含非法项输入跑两种上限实例，比较处理条数和原因。", "记录帮助与尚未确认的解释。"],
                      "真实执行核对数值和停止合同；理解与独立迁移仍另外观察。", "结果不符保留追踪表与失败代码；不把迁移代码的计数器直接换名字。"),
            ],
        },
    },
}


# Only show reason codes relevant to the active rule, rather than suggesting
# maintenance codes are valid in the base task. These are public contracts.
_base_codes = {"downtime", "affected_threshold", "normal", "invalid_ticket", "invalid_affected", "invalid_downtime"}
for _kind, _extra_codes in (
    ("main", set()),
    ("transfer", {"critical_service", "invalid_critical_service"}),
    ("extension", {"critical_service", "invalid_critical_service", "approved_maintenance", "invalid_status", "invalid_approved"}),
):
    TICKETS["variants"][_kind]["reason_codes"] = [item for item in TICKETS["reason_codes"] if item["code"] in _base_codes | _extra_codes]


LESSON = {
    "id": "rules-foundations", "title": "把规则变成可以核对的程序",
    "units": [MINUTES, TICKETS, BATCH],
    "help_note": "提示从观察线索逐级展开；使用情况记在当前任务，参考不会覆盖原稿。",
    "evidence_note": "代码结果、手算/决策/追踪逐行核对与自由解释分开显示；空表即使代码通过也仍未完成表格，解释须人工评阅。保存或运行成功不等于长期掌握。",
}


def get_lesson(unit, variant="main"):
    """Convenience view; bootstrap may instead return the complete public LESSON."""
    for definition in LESSON["units"]:
        if definition["id"] == unit:
            if variant not in definition["variants"]:
                raise KeyError(variant)
            result = deepcopy(definition)
            result["current_variant"] = result["variants"][variant]
            return result
    raise KeyError(unit)
