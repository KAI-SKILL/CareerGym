# GIT-P01 工程验收

对象：版本3.5.0-b6-pilot的git_engine.py、git_lesson.py及真实Git2.52.0，Linux/Python运行环境。活动范围是S06的本地版本交付，不代表Q031全部目标或S11完成。

## 已实际执行

`python -m unittest discover -s tests -p test_git_engine.py -v`：21/21通过，无跳过，11.219秒。使用真实Git，无Git状态/提交/检出的模拟返回。

本组覆盖订单与库存两种独立项目、暂存后继续编辑三版本、初次与已有HEAD取消暂存且文件不丢、允许多个小提交形成原始可运行版本、两个说明提交不能替代数据变更、提供程序替换不执行、路径参数与符号链接、父目录链接、local config及hooks污染、外部编辑冲突、旧revision拒绝、assume-unchanged反例、身份损坏后当前通过过期、真实ignore演示、帮助/草稿/多项目重开、inflight中断恢复、坏状态文件不重置、Git缺失、真实子进程超时与关闭、验证期间外部修改以及本地exclude不能代替可交付.gitignore。

每个完整成功路径均实际产生提交，克隆到另一个新目录，检出固定SHA，并用报告程序返回规定JSON。测试中的PowerShell、Windows、远程GitHub或真人教学没有运行，不计入成功。

独立HTTP与原要求验收见 `git_scope_audit.md` 和 `tests/test_b6_acceptance.py`；独立执行边界复核见 `git_runtime_review.md`。它们直接读取真实仓库，检出过固定假凭据混入README/历史、索引标志隐藏变更、身份错误沿用旧绿勾、验证期间外改、仅本地exclude而未提交忽略规则等问题；修正分别落在树/索引/历史检查、当前验证过期、目录与配置边界，以及新检出目录的实际ignore检查。

## 验收状态解释

命令completed说明该命令实际返回成功；run给当前文件结果；verify的passed仅说明本次固定Git资料交付符合已声明检查。只读inspect不撤掉当前有效验证；仓库内容、索引、HEAD变化，或身份/配置无法核实时，当前验证过期。历史记录不因新动作消失。模型评语、演示观看、非空解释与自动测试不能认证理解或长期掌握。

当前未做：目标Windows机实测、真人走读及复测、延迟迁移、Q031后期SQL报告/环境骨架和仅一项逻辑改动、Q032时间修复、Q039语义合并、Q051独立依赖审计、远程CI/GitHub协作。原范围在完整规划中继续保留。
