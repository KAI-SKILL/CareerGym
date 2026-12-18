# B4 独立状态与恢复审计

审计依据为原 `full_plan/creation_execution_plan.md` 的B4条目、§2活动差异、§3状态/证据/恢复约束，以及Python、SQL、Docker各自既有合同。审计日期2026-11-16。本审计只写独立测试及本报告，问题修复由相应实现者完成；没有改写120项原规划。B3真实Docker端到端仍未验证，B4状态测试不能填补它。

## 本批必须保留的义务

| 编号 | 原要求 | 独立反例与观察方法 |
|---|---|---|
| B4-A01 | 三个流程只共享必要基础设施 | 文件/代码、关系查询、Compose/命令/HTTP/SQL/卷仍保持各自工作区与证据；不统一成solve |
| B4-A02 | 跨流程状态不串题 | 三课同root同时保存不同草稿和帮助，核对各自revision、任务身份及历史 |
| B4-A03 | 旧结果不覆盖新草稿 | 延迟执行/保存响应时继续改稿，保留运行快照和本页新改动；不能先清dirty再判断响应是否完整 |
| B4-A04 | 并发保存不覆盖另一页 | 同一revision同时提交两份稿，恰好一份成功，另一份409且原稿可恢复 |
| B4-A05 | 目录身份决定恢复边界 | 同端口换data-dir、复制data-dir、同目录重启分别核对；换token不等于可写另一目录 |
| B4-A06 | 缓存不能被另一页或课程消掉 | course/root/tab分别定位；已读恢复稿被源tab再次修改后不得删除新版本 |
| B4-A07 | 未知完成状态不可当成功或自动重放 | 200坏JSON、缺state、断线/正文不完整保留草稿；有副作用请求不自动重试 |
| B4-A08 | 求助按题实例、包含执行期间 | 运行中仍可取帮助，后端将实际发生的最高帮助状态记入该attempt，不保存另一份新稿替换运行快照 |
| B4-A09 | 恢复与切换保留可判断的状态 | 草稿、数据/参数、步骤、帮助与历史保留；Docker环境重新检查；异步导航只在保存确认后发生 |
| B4-A10 | 单课程故障隔离 | 损坏一个课程state不覆盖坏文件、不阻断其他两个工作台和启动导航 |

## 审计发现与修复跟踪

| 问题 | 可复现方式 | 当前记录 |
|---|---|---|
| B3 Docker缓存key缺目录身份 | 同一host换data-dir，前端读取environment.data_root，但bootstrap原来没有此字段，均落到default | B4绑定持久seed+规范目录身份，再区分course/tab；真实HTTP及缓存反例通过 |
| Python未确认保存可能清空dirty | 返回HTTP200但body无法解析，原api吞成空对象，saveInside先清dirty、adopt(undefined)直接返回 | JSON、课程形状、目标及保存版本推进均确认后才清dirty；Python页面真实函数回归通过 |
| Python旧状态与跨任务覆盖 | adopt没有revision倒退保护；global serial变动时还把未编辑任务的旧字段覆盖进新state | 按任务、字段及单个CSV叠本页patch；A未保存稿、A另一CSV及B服务端新稿同时保留；回归通过 |
| 重新连接可能把旧稿写入新目录 | 同端口切换data-dir，拿到新token后沿用旧pending及固定任务ID | 共享runtime先绑定目录，换目录锁写；服务端GET/POST均拒绝异地workspace头，真实HTTP通过 |
| 共享导航异步读取currentTarget | dispatch后event.currentTarget归null，await save后再getAttribute报错 | 作者已改为await前捕获href；独立真实JS处理器反例通过 |
| 旧bootstrap响应倒退令牌与状态 | 并发两次bootstrap，第二次rev8/token-new先回，第一次rev3/token-old后回 | 作者已增加请求代数和revision边界；独立deferred-fetch反例通过 |
| 残缺回复污染已知revision，导致无法重新连接 | request收到缺任务的state/revision999，课程拒绝后真实完整revision5仍被共享层永久拒绝 | request不再自行确认版本；bootstrap先课程完整性校验，课程采用后confirmState推进；两项独立反例通过，旧稿和有效token保留 |
| SQL/Docker残缺或未推进回复误清patch | state只有revision、缺目标任务/字段，或revision等于发送版本 | 在清patch前检查课程形状、全部已知目标及新版本；实际页面函数14项测试含这些反例并通过 |
| 求助排在长运行之后，或求助先保存下一版稿 | 运行时编辑新稿并立即请求提示 | 三课帮助请求独立发送，不提交新草稿；后端最高帮助合入对应attempt，前端乱序回复不倒退状态；前后端回归通过 |
| 复制数据目录仍持有原Docker项目绝对路径 | 复制整个data-dir后，点击保存或start可能触及原目录/Compose项目 | 原项目标为ownership unavailable，读取/保存/执行拒绝；允许在副本创建新项目；真实HTTP和禁止原路径读取反例通过 |
| 已保留备用副本缺少可取回入口 | 冲突选择后只知道备用稿存在，却无法在界面列出/下载 | 三课增加公共备用稿入口；listBackups只列当前目录/课程，下载完整JSON且不修改文件/删除恢复源；独立API与入口处理器测试通过 |

## 已执行的独立检查

`python -m unittest discover -s tests -p test_b4_acceptance.py -q`：**24项全部通过，无跳过**。

其中15项`SharedRuntimeAcceptance`直接通过Node载入交付的`web/common.js`，控制响应完成次序及localStorage，不复制实现。覆盖响应不完整/断线不自动重试、state版本拒绝、仅确认未再次编辑字段、跨课/跨root/多tab缓存、恢复消费不删新版本、目录切换锁写、同目录新token、乱序bootstrap、异步导航、失败后保存队列继续有序、两类残缺revision污染、完整备份取回及下载不改源、Docker job缓存作用域。

另9项使用真实本机HTTP服务：同目录同端口重启保留稿且旧token被拒；同端口换data-dir即使取得新token仍拒旧workspace头；复制目录身份不同；三个工作台稿/帮助/revision分开；三个工作台分别并发保存恰一成功、一409；逐个损坏Python/SQL/Docker state都返回该课503、另外两课可用且坏文件原样保留；复制Docker项目不能改原文件或start但可另建新项目；完成的环境检查job和历史重启后可读，历史只保留原1条、不自动重放。

上述Docker环境检查仅调用实际环境探测。本机没有Docker引擎，记录为incomplete；没有启动容器，也没有用替身生成实作通过。

## 源码交叉审阅及独立重跑

审计完整阅读下列针对已报问题的测试与相关最终实现，并实际重新执行。它们由实现者编写，与独立测试分开列出，不仅采信作者总结。

| 命令 | 结果 | 实际证明范围 |
|---|---|---|
| `python -m unittest discover -s tests -p test_b4_engine_state.py -q` | 15通过 | Python/SQLite真实执行及不可变快照；运行中外部修改和求助；Docker控制器归属、完成前文件复核、持久job、证据写入失败，不是Docker容器验收 |
| `node tests/frontend_python_state.js` | 13组通过 | 真实app.js函数与受控DOM/响应：新稿/多CSV不被覆盖、运行中求助、未知执行结果、冲突备份失败保稿、重连、错误回复拒绝与旧结果标识 |
| `node tests/frontend_state.js` | 14组通过 | 真实sql.js/docker.js函数：延迟保存、缺容器/目标/字段、同版与旧版回复、运行中帮助不保存新稿 |
| `python -m unittest discover -s tests -p test_workspace_lifecycle.py -q` | 3通过 | 坏身份文件不重建、启动失败释放锁、异地workspace头的GET拒绝，均通过实际文件/进程/HTTP |

Docker补充边界已经逐项审阅及复测：

- portable evidence副本目录不可写时，学习根目录仍保存完整脱敏attempt与history，结果包含portable_copy.failed；不会把副本失败当成整个记录丢失。
- evidence目录被换成符号链接时，不写链接目标，根目录记录仍可读。
- 根history持久化失败时，不把新的validation发布为已保存通过；已写成的attempt仍可供检查。
- queued/running/终态job分别持久化；测试用真实子进程`os._exit(23)`制造服务硬中断，重开后未完成job为failed/interrupted/outcome_unknown，未自动重放，没有凭空生成attempt或通过记录。
- 已完成job重启后通过job_id关联原history/attempt，而不是改成新的操作。复制目录后的项目所有权仍被隔离，不因job恢复重新认领。

保留的活动差异没有削平：Python仍对真实文件与代码快照执行，SQL仍使用SQLite查询/数据版本/预测活动，Docker仍具有独立异步job、真实配置/命令/HTTP/SQL/卷证据要求。共享层只承担连接身份、请求、版本确认、排队、导航与浏览器备用稿。

## 原范围保持

此次将B4的`docs/full_plan/`七份文件与B3基线逐字节比较，全部相同。Q001–Q120连续且无重复；`capability_map.json`的120个coverage_rows、24个domains、47个capability_stage_nodes全部保留。原范围没有因本次共享结构重构删减；这仍是范围保留证据，不是120项实现完成或学员掌握证明。

## 尚未由本批证明的事项

本轮独审发现的问题均已有必要修复及上述回归证据，未发现尚未修复的新增代码阻断缺陷。此结论局限于已覆盖反例，不是无缺陷保证。

Node受控响应验证的是实际JavaScript的状态行为，不是浏览器布局或Windows实机；浏览器操作与显示走查由主集成验证另记。真实Docker容器、命名卷、运行网络与WindowsPowerShell目标环境仍需相应真实环境，B4不改写B3的未完成状态。初学者走读、解释人工评阅与迁移效果属于B5及后续证据，未由本轮状态回归认证。
