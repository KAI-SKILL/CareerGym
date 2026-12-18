# Git 版本交付单元：独立运行边界复核

复核日期：2026-11-16。环境：Linux、Python 3.12.14、Git 2.52.0。范围是 `git_engine.py` 的目录与仓库身份、配置隔离、工作区/索引/HEAD、固定提交检出及异常中断；HTTP、课程范围和教学内容由另一份独审记录负责。

复核者只读产品实现，向实现者报告问题并检查修复；没有直接修改引擎。真实 Git 探针全部使用临时新目录，未连接远程、未使用个人仓库、未安装 OpenMAIC。下文的严重度表示本单元发布影响：P1 为验收误通过或当前证据失真，P2 为可恢复的异常未受控处理。

## 复现问题与修复证据

| 问题 | 真实复现 | 修复后核对 |
|---|---|---|
| P1：索引标志掩盖未提交内容 | 正常两次提交后执行 `git update-index --assume-unchanged README.md`，再修改 README；旧实现 `verify` 返回 passed，`clean_worktree` 为 true，而文件视图已能看到 worktree 与 HEAD 不同 | 新实现同时检查 `ls-files -v` 标志和受跟踪文件的 worktree/index/HEAD 内容。相同反例返回 failed/clean=false；另测 `--skip-worktree` 也被拒绝 |
| P1：身份失效后沿用当前通过状态 | 正常通过后修改 `.git/careergym-owner`，重新 bootstrap；旧实现有 repository_identity 错误，但项目仍 passed，旧结果 stale=false | 当前项目变成 needs_recheck；validation 与 last_result 标记 stale。历史通过记录保留，修回身份也不自动重新认证 |
| P1：本地忽略规则伪装成可交付规则 | `.gitignore` 只保留初始注释，把 `.env` 与 `output/` 写入 `.git/info/exclude`，正常两提交和演示后验收；旧实现返回 passed。此本地规则不会随提交交付 | 新实现增加固定 SHA 检出目录的 portable_ignore_rules 检查。原反例返回 failed，portable=false，尽管 fixed_checkout_run=true；规则正确提交的正常项目仍 passed |
| P2：删除仓库配置导致未捕获异常 | 初始化后删除 `.git/config`，bootstrap 抛出 FileNotFoundError，而非受控状态 | 已复测返回 repository_unreadable、needs_recheck，原目录保留；读取错误不会被解释成空仓库或通过 |

源码中的修复落点为 `_verify` 的干净状态与内容检查、`bootstrap` 的当前证据失效处理，以及 `_safe_repo`/`_inspect` 的受控读取错误边界。检查使用实际文件和 Git 输出，未仅断言页面文案。

## 并发、恢复与执行边界

| 场景 | 观测结果 |
|---|---|
| 固定 SHA 检出完成后、验收返回前，外部编辑原项目 README | 固定提交运行结果仍留在记录中；最终工作区摘要与 verified_digest 不同，因此返回 incomplete、stale=true、needs_recheck，没有把旧快照绑定到新文件 |
| 子进程真实完成 commit 后立即 `os._exit(91)`，来不及保存结果 | 重开引擎将持久 inflight 转为 incomplete；Git 提交数重开前后均为 1，没有自动重放 commit |
| Git 包装进程真实完成 commit 后延迟返回，触发 0.3 秒超时 | 尝试为 incomplete、timed_out=true；实际 HEAD 仍可读取；返回后引擎登记的活进程为 0。提交存在不被自动当作收到成功回执 |
| 替换 `.git` 为内容相同、身份标记相同的新目录 | 目录 inode 身份检查拒绝，当前状态 needs_recheck，不只凭可复制标记接管 |
| 将 `git/labs` 变成指向外部临时目录的符号链接 | 初始化阶段受控拒绝 unsafe_path，外部目标仍有 0 个文件 |
| 向专用 empty-hooks 放入可执行 pre-commit | 命令被 unsafe_git_hooks 拒绝，探针标记未生成；“空钩子目录”不是只依赖名称 |
| 修改 empty-git-config | inspect 返回受控 incomplete/read_error，未执行受污染 Git 配置，当前状态 needs_recheck |
| `.gitattributes` 指定自定义 filter，同时在本地 `.git/config` 配置执行命令 | bootstrap 返回 unsafe_git_config；过滤器探针标记未生成，当前状态 needs_recheck |
| 继承 GIT_DIR、GIT_WORK_TREE、GIT_CONFIG_COUNT/KEY/VALUE 指向另一路径 | 在本课仓库正常完成真实提交；外部 GIT_DIR 未创建。继承的 Git 变量未决定实际仓库或钩子路径 |

配置隔离的实际代码还检查本地 `.git/config` 的允许范围，拒绝外部对象目录；命令参数禁用外部 diff、textconv、fsmonitor 和仓库钩子。运行报告前比较课程提供程序的完整内容，使用隔离 Python 启动，并拒绝运行目录内符号链接。以上描述是本地教学工具的明确边界，不是恶意代码沙箱保证。

## 完成边界

本轮测试能证明上述具体输入、真实 Git 状态和恢复路径的行为。没有在 Windows 实机验证 Git 进程与目录身份行为，也没有据此宣布真人已理解暂存、提交或迁移任务。课程是 Git 版本交付单元，不是新完成的 pytest、代码审查、分支冲突或远程 CI 课程。

本次发现的四个具体问题均已复测修复，未留下本审查已知的阻塞项。正常项目在修复后仍通过：目标提交 SHA 与检出 SHA 一致，另一个目录真实输出 `{"order_count":3,"unit_count":12}`，可交付忽略规则也通过。这个结论限定于本文件列出的范围；项目整体验收仍以主验证记录为准。
