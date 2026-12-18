# 三种规则活动的实现合同

本轮逐条读取冻结能力图的 Q002、Q003、Q004 原任务、可观察验收、交付物、迁移与追加约束，再建立九份独立定义。原七份规划文件不改。九任务是三个不同活动各有主任务、迁移和扩展，不是九个同型 `solve(list)` 小题。

| 活动 | 函数接口 | 学习者工件 | 提供与独立工作边界 |
|---|---|---|---|
| 分钟业务合同 | `summarize(values)` | 三项业务歧义、合同、变量/字段含义、至少四组不同自选输入的手算 | 主任务给完整可运行函数与循环。运行它不计独立编程；迁移与扩展从旧合同代码开始，须实际改规则或字段 |
| 工单决策 | `classify(ticket)` | 原因代码表、阈值与重叠决策行、条件插入说明 | 提供类型检查骨架；有效工单优先规则留给学习者补充。可添加自选工单并真实运行 |
| 批次追踪 | `process_batch(records, limit=None)` | 每次读取后的状态表、计数口径、停止原因比较 | 提供接口、输入检查与初始计数；循环、累计、跳过与停止逻辑留给学习者完成 |

## Q002：分钟合同

values 必须是 list，否则抛 TypeError。成员仅 `type(value) is int` 视为整数，明确拒绝 bool、浮点数、字符串、None 等；零有效。不修改原输入，同一输入重复调用一致。

| 定义 | 规则及精确返回字段 |
|---|---|
| minutes-main | 非负整数累计，负数及非法类型计拒绝。返回 `total_minutes`、`invalid_count` 两个严格整数键。先问排班状态、时间单位、取消记录是否计入；输入列表本身不假装携带这些尚未确认的业务信息 |
| minutes-transfer | 整数负数都已经获批准，直接计入净分钟，不增加 approved 字段，不把负总值截为零；只有非法类型计拒绝。字段仍为两个整数键 |
| minutes-extension | 独立回到主合同的有效总分钟及拒绝数语义，额外返回 `rejected_by_reason`，恰含 `negative` 与 `invalid_type` 两个整数键；空输入也保留这些字段。不是把冲销和拒绝分组混成一个规则 |

手算不是只复制给定答案：每个版本保留自己的至少四组不同自选 JSON 数组、预测与解释。数量核对按不同且已填正确的自选输入计数，重复四次同一输入不能满足覆盖。合同歧义、兼容说明及推理质量仍需人工评阅。

## Q003：优先规则及维护

函数返回恰有 `level` 和 `reason` 的对象。先验证：非 dict 为 error/invalid_ticket；affected 必须严格非负整数，否则 error/invalid_affected；downtime 必须 bool，否则 error/invalid_downtime。无效人数即便与停机同时出现，也先报错误，不能静默归 normal。

| 定义 | 优先级与原因 |
|---|---|
| tickets-main | downtime→urgent/downtime；否则 affected≥10→high/affected_threshold；否则 normal/normal |
| tickets-transfer | 增加 critical_service，默认 False，非 bool 为 error/invalid_critical_service。停机仍优先；关键服务 high/critical_service 放在人数分支前，双命中时原因用 critical_service；旧输入不变 |
| tickets-extension | 在迁移规则上加入 status（默认 active，仅 active/maintenance，否则 error/invalid_status）与 approved（默认 False，非 bool 为 error/invalid_approved）。完成输入校验后，仅未停机且 maintenance、approved=True、原级别 high 时降至 normal/approved_maintenance；原 normal 仍为 normal/normal，真实停机永远 urgent |

维护从 high 降至 normal 是本轮明确选择的合同，不声称原来源已经给出唯一降级代码。决策反馈同时比较级别和原因，不能仅有正确级别却给错依据。固定四个公开案例之外可添加自选工单，真实执行当前函数；非法输入也能作为合同案例。

## Q004：消费边界与三种停止

records 接受可迭代记录。页面展示列表，验收另使用明确告知学习者的可迭代消费探针；不得先 `list(records)` 消费整个输入再截断。拒绝 str、bytes、dict 和不可迭代对象（TypeError）。普通非负严格整数有效，零算有效；bool、浮点数、None 等非法。返回恰有 `total_minutes`、`processed_count`、`rejected_count` 三个严格整数和 `stop_reason` 字符串。processed=有效条数+拒绝条数；哨兵不计入其中。

| 定义 | 停止与上限合同 |
|---|---|
| batch-main | limit 只能 None，其他值 ValueError。严格整数 -1 是哨兵，读到后停止且不计处理/拒绝；其他负数拒绝并继续。stop_reason 为 sentinel 或 exhausted |
| batch-transfer | 取消哨兵，-1 也按普通非法记录处理。limit 是最大处理数，拒绝项也占数量；None 无上限。达到上限立即停止并返回 processed_limit，否则 exhausted |
| batch-extension | 保留 -1 哨兵；limit 是最大有效记录数，拒绝项不占名额，None 无上限。先遇哨兵返回 sentinel，达到有效上限立即 valid_limit，自然结束 exhausted |

变式的非 None limit 必须为严格非负整数；bool、负数、浮点数、字符串均 ValueError。零上限不读取第一条。达到上限后连后面的哨兵也不读取；即使最后一项恰好达到上限，原因仍是上限。消费探针会拒绝偷偷多取一条但仍返回正确数字的实现。

公开可选批次包含教学正文要求的比较组：同一 `[20,-3,40,-1,100]` 的处理上限 3 与 5，以及 `[-3,20,-2,40,100]` 的有效上限 2。追踪未停止行用 continue，结束行用合同原因；空批次或零上限用 index=-1 表示尚未读取任何记录。停止后的虚构行不通过；主追踪案例必须覆盖所有实际读取行。

## 执行、答案与有限工件核对

`rules_tasks.list_tasks()` / `get_task(id)` 只提供规则、未填好的变式、公开输入及 input_text，不提供正确手算、隐藏案例、完整参考或提示。三级帮助通过私有定义取得参考；主分钟代码是明确标识的已提供材料。run 运行公开案例，check 增加隐藏边界；二者都附加有效自选输入并调用当前代码，参考值由宿主合同计算，不信任学员填写的 expected。

自选输入保留原始 JSON 文本。Python 重新解析，避免浏览器把 `1.0` 转成 `1` 导致类型合同失真；每次最多20组，每组原文8000字符，分钟数组最多128项。缺少或错误 JSON 的草稿可以保存，但执行明确报告哪行未执行，整次不能因为跳过无效自选行而通过。相同 custom ID 不可重复。执行后的 case_results 才是 actual；手算反馈里的 submitted/expected 是填写值与合同预期，不冒充运行事实。

`review_forms(task, contract, predictions, trace)` 有限核对手算、级别/原因及逐行状态的可判定字段。空格不当零，bool 不当整数，缺行和不完整输入不计完成。合同自由文字、变量解释、变更理由、理解与迁移仍 manual_review_required；仅代码通过不会把空表或非空解释升级为理解证明。

worker 使用真实独立 Python 子进程和临时目录，结果回执与 stdout 分开；调用方无须解析打印文字。每案例用独立深拷贝调用两次，检查字段集合和严格类型、原输入不变、重复结果一致；预期异常只在明确错误输入案例匹配。语法错误、函数缺失、非零退出、错结构不计通过。

总执行期限默认3秒，覆盖整组而不是每例各3秒；支持取消和进程终止，stdout/stderr各最多保留64KiB，超限/超时/取消记 incomplete。POSIX 子进程另设文件大小、CPU与地址空间上限。这是本机可信练习运行器，不是恶意代码安全沙箱。Windows行为、真人走读、近迁移解释与延迟保持必须另行验证。

## 已执行的本层检查

`python -m unittest discover -s tests -p test_rules_worker.py -v`：24项通过，2.427秒。使用真实子进程，覆盖九合同正例、未完成骨架不会自动全过的反例、严格 bool/float 类型、输入修改、跨调用状态、缺 return、错结构、非零退出、总超时、取消、输出上限、超额消费、自选 JSON 类型保真与真实执行、重复 ID、手算四组和追踪缺口。独立 HTTP 验收另由 `rules_scope_audit.md` 记录，不把本层测试等同教学效果。
