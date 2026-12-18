# 配置模板与提交边界

`.env.example` 只含无效占位符和字段说明；当前离线CLI无数据库/天气API依赖。真实本地配置可由环境变量提供，但不要把真实秘密填进训练夹具、截图、日志或提交。未来天气项目优先本地mock URL，核心计算不请求真实外部服务。

先用 `python tools/repository_exercise.py` 在临时Git仓库执行：stage带显然假的标记的local.env → 后加入ignore仍被scanner从working-tree和index发现（退出1）→ 仅清除工作文件仍从index发现（退出1）→ git add更新index后扫描0。真实子进程记录在artifacts/evidence/repository-*.log与repository-boundary.json；删除仅限该临时仓库，不碰用户项目。

实际交付仓库中运行 `git status --short`、`git diff`、`git diff --cached`、`git ls-files`，逐个检查已跟踪文件与本次暂存内容，再运行 `python tools/check_repository.py --repo .`。扫描器按内容检查，不靠文件名或ignore；只输出路径与代码，不输出匹配秘密本身。其窄模式集合只能发现训练标记、部分令牌形状与常见个人绝对路径；返回0不意味着完整安全审计。人工检查个人资料、绝对路径、授权范围、依赖与大型产物。

这个练习不扫描完整Git历史、不替代专业secret scanning、权限审查、远端PR或GitHub CI。真实凭据曾经提交，即使当前删除也可能留在历史、克隆、缓存与fork：先按服务流程吊销/轮换，再协调历史清理和访问审查；不要把“gitignore”或重写一次提交当恢复秘密性的保证。练习永远只用明确无效的假值。
