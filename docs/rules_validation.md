# 业务规则课程：执行与证据验收

本轮版本为 `3.6.0-b6-rules`。Q002 排班分钟合同、Q003 支持工单决策、Q004 工时批次循环各有 main / transfer / extension 三个独立任务，共九个。原需求与后续课保留；本文件只说明本轮规则单元的执行和持久化边界。

## 证据分别回答什么

| 证据 | 可以回答 | 不能据此推断 |
|---|---|---|
| `mode=run` 的真实函数结果 | 本次保存代码在公开样例上实际返回什么 | 完整规则检查、学员独立理解 |
| `mode=check` 的多输入结果 | 本次代码在执行器列出的边界、反例及不变性检查中是否符合合同 | 覆盖所有可能输入、生产环境可用 |
| `form_checks` | 本次手算、决策或追踪中可计算字段与对应合同的逐项比较 | 自由解释正确、学员理解或能力认证 |
| 合同、笔记、原因解释 | 学员实际写了什么、对应哪个规则与原稿版本 | 非空即正确、关键词命中即理解 |
| 帮助与比较记录 | 主动请求参考或运行对照已可用的事实（可用不等于已被用户看到） | 未使用其他外部帮助 |

Q002 main 的函数是有意提供的可运行骨架。即使代码检查通过，尝试也标记 `provided_code=true`、`evidence_kind=provided_demo`；不得计为独立实现循环或函数设计。Q004 才要求学员补齐循环逻辑。所有尝试保留 `understanding_verified=false` 与 `explanation_verified=false`。

## 状态和不可变尝试

工作区只在传入根目录下建立 `rules/`，不修改已有 Python、SQL、Docker、Git 课程状态。

- `rules/state.json`：全局版本、九任务及新增重做任务、草稿、最近结果、历史索引。
- `rules/tasks/<task_id>/solution.py`：学员保存的原始代码文件，保留实际换行；不重新格式化、不静默修复。
- `rules/requests/<attempt_id>.py` 与 `.json`：执行开始前固化原稿及请求，随后持久化 inflight；新编辑不会覆盖该源文件。
- `rules/attempts/<attempt_id>.json`：完整实际结果，一次写入。历史索引保存内容摘要；读取发现损坏或被改写时报错，不使用当前结果替代。

保存采用全局 `state.revision` 乐观锁；运行和帮助采用对应 `task.revision`，因此另一个任务保存不会使本任务无关失效。代码、合同、预测表、追踪表、笔记的变化更新任务版本。绑定还包含公开输入版本、规则版本、任务定义摘要和执行器源码摘要。

运行期间允许保存更新的原稿。旧请求继续执行它启动时的原稿；结果保留，但标记 `stale`，不把新原稿判成通过。外部编辑 `solution.py` 后，bootstrap 重新读取实际文件并让旧结果过期；在旧页面直接保存会返回 409，不覆盖外部编辑。文件丢失、不可读或被换成符号链接时保留内存稿和现场，拒绝代替磁盘运行。

执行开始后响应未知或进程重启，inflight 恢复为 `incomplete` 尝试，不自动重放执行。若最终结果文件已经写入而状态尚未提交，恢复只认对应请求的结果文件，仍要求当前版本重新核对。损坏的主状态不会触发重置。

## API 合同

`RulesEngine(root, timeout=3.0)` 使用共享 `AppError`、`atomic_write` 与时间格式。HTTP 路由由公共服务器集成，课程不自建服务。

| 方法 | 输入 | 返回 |
|---|---|---|
| `bootstrap()` | 无 | `state, lesson, tasks, environment, version` |
| `save(payload)` | 全局 `expected_revision`，可选 `stage/active_task`，`task:{id,expected_revision?,code?,contract?,predictions?,trace?,notes?}` | `state, task` |
| `run(payload)` | `task_id, expected_revision`（任务版本），`mode:run\|check` | `state, task, attempt` |
| `help(payload)` | `task_id, expected_revision`（任务版本），`level:1\|2\|3` | `state, task, content` |
| `new_task(payload)` | 全局 `expected_revision, source_task_id` | `state, task, task_id` |
| `get_attempt(id)` | 历史尝试编号 | `attempt` |
| `export()` | 无 | 当前状态和完整历史尝试 |
| `close()` | 无 | 设置取消事件，执行器结束仍在运行的子进程 |

`contract`、`notes` 为文本，前端可将分栏合同编码为 JSON 字符串；引擎原样保存。`predictions`、`trace` 为对象数组。每次保存支持部分字段更新。代码上限 50,000 字符；合同/笔记各 20,000 字符；表格每项最多 200 行、50,000 字符。拒绝非 JSON 值。可计算字段由任务定义侧验证，合同与自由解释保留为待人工核对。预测行使用 `case_id` 与 `prediction` 对象；自选输入使用 `custom-*` 编号和原始 `input_text`，保留 JSON 中 `1.0` 与 `1` 的类型差别。有限自选输入由内部合同独立算预期，同一保存代码再真实调用，不把学员填写的预期当答案。追踪行记录 `case_id/index` 和累计字段，停止后的虚构行会被指出。

`new_task` 是同一已公开任务定义的新原稿，不声称自动生成未见的新业务需求。新原稿来自任务骨架，不复制上一份完成代码、合同、预测或追踪；新实例自己的帮助等级从零开始，旧任务、帮助与尝试继续保留。尝试额外记录 `reference_seen_for_definition`，同一规则曾请求过三级参考不会因重开原稿被抹去。三个命名迁移/扩展任务本身各有不同合同，不能用新增一个重做实例替代覆盖。

## 执行边界与失败

运行真实 Python 子进程，输入、规则和输出结构由任务执行器确定；执行器使用固定入口 `summarize(values)`、`classify(ticket)`、`process_batch(records, limit=None)`。代码输出不能用终端文本代替返回结构。布尔值与整数的区别、错误输入、优先级、结束标记后不消费、原输入不变和重复调用等由相应任务的真实断言覆盖。

这是本机可信练习环境，与原 Python 课边界一致，不是运行恶意代码的安全沙箱。执行受总时限、输出上限和关闭取消约束；没有 shell 拼接。超时、非零退出、错误结构或执行器异常均保留真实错误，不能当作通过。一次 run 只表示运行成功；仅完整 check 成功且未过期时，当前任务的代码状态为 passed。手工工件和理解状态另列。

## 验证记录

代码测试入口：

```sh
python -m unittest discover -s tests -p test_rules_engine.py -v
```

执行器测试由 `tests/test_rules_worker.py` 覆盖。独立 HTTP 与手工实现反例由 `tests/test_b6b_acceptance.py` 覆盖，具体范围见 `docs/rules_scope_audit.md`。本轮 Linux / Python 环境实际运行 `tests/test_rules_engine.py`：**20/20 通过，无跳过，3.422 秒**。测试覆盖九参考实现的真实执行、部分保存和原换行、运行与检查区分、空工件不认证理解、真实语法/返回结构/异常/超时、外部文件改变、版本冲突、执行中保存和晚响应、帮助不覆盖原稿、新任务隔离、未知中断恢复、缺失/符号链接草稿、状态与尝试损坏、关闭取消、自选样例真实调用、错误手算与正确代码分列、非法自选输入以及同定义历史参考暴露。

这 20 项属于引擎测试；不将执行器或独立 HTTP 测试数量重复相加。引擎测试全通过之后，其他作者继续修改任务定义或前端时仍需根代理重新跑发布集成检查。

本文件不声称 Windows 实测、学员试教、跨机器认证或生产部署完成。
