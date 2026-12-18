# 从项目练习到GitHub简历作品


## 01 先选一个项目，不要同时混着做

先按目标选一条路线：数据/预测做 ops-data-pipeline → delivery-risk-ml；测试/后端做 shift-quality-lab → support-ticket-api → shift-allocation-pg；优化在掌握 Python、规则和测试后进入 roster-optimizer。先完成一个项目自己的构建、验收和独立变更，再开下一个。路线表示学习依赖，不是岗位数量排名。
解压后的 portfolio/templates/<项目名>/starter 是起始材料，reference 是课程提供的完整参考，handbook.json 是逐步流程。你自己的工作放到 my_projects/<项目名>。github_ready/<项目名> 是本次制作时验证过的参考源码交付副本，便于查阅或从参考版开始；其中的功能不自动算作你的独立成果。
本机浏览器的“项目实操”只展示步骤和代码。点下一步、复制命令、复制参考文件都不会产生已掌握标记。真正执行在你自己的终端中发生。


## 02 从起始文件夹开始

在解压后的 CareerGym 根文件夹打开 PowerShell。主工作台需要 Python 3.11 或以上；本批项目优先使用 Python 3.12，各项目支持范围以其手册为准。以下以数据项目为例；项目名可替换为 list 返回的其他准确名称；PostgreSQL项目另需独立测试数据库。
create 会拒绝覆盖已有目录。已有项目继续用原目录；想重做时换一个新目录名。接下来按网页对应阶段依次执行 apply，每一步说明当前目录、需要的文件、运行命令、预期输出和排错办法。


```powershell
python --version
python tools/portfolio.py list
python tools/portfolio.py create ops-data-pipeline --dest my_projects/ops-data-pipeline
cd my_projects/ops-data-pipeline
python ../../tools/portfolio.py guide ops-data-pipeline
```


## 03 复制参考代码前，知道它会改哪些文件

每阶段 copy_files 是精确文件列表。apply 默认只写新文件或内容相同的文件；遇到已有不同内容便停止，避免覆盖你的修改。手册指定 --replace-with-backup 时，先核对列表，它会把冲突旧文件保存在 .careergym/backups/<本次编号>/，再写入课程参考。
只在当前阶段需要取用参考时执行 apply。你已经写好的独立变更不要再用参考覆盖。apply 的结果是 materials_applied，不是学习通过；代码来源与掌握证据始终分开。
需要回看旧文件时，先复制到旁边比较，不要盲目整目录还原。查看 .careergym/project.json 的 materials_applied 可追溯哪些材料被取用。


## 04 创建独立环境，运行项目自己的命令

六份手册分别给出完整 Windows PowerShell 和 Linux/macOS 命令。PowerShell不要求执行激活脚本，直接调用 .venv 里的 Python，可避免执行策略问题。requirements.txt 属于当前项目，不能在CareerGym根目录找。
安装失败时保留完整报错：确认Python版本、联网和正在使用的解释器；不要把未安装依赖的结果记成项目失败或通过。主学习网页只依赖Python标准库，项目环境单独安装。 下面的unittest是数据项目示例；质量项目使用pytest，PostgreSQL项目必须先按手册配置独立数据库，再执行自己的verify命令。


```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```


## 05 完成一项真正属于自己的改动

每份手册的独立变更阶段及independent_change栏目都给出新需求与验收标准，刻意不提供答案。数据项目按导入批次回看历史；工单API补原子合并；模型项目比较成本或复核容量；质量项目补跨站点唯一员工汇总；PostgreSQL项目补跨班次原子调岗；优化项目补多人覆盖。以各自手册的完整验收条件为准。
先写输入、输出、边界与预期结果，再改代码，并新增能让旧实现失败、让新实现通过的测试。保存你遇到的一个失败、如何定位、最终修复证据。不能只改名字、颜色或README，就把整套参考程序称为独立开发。
在该手册指定的贡献记录文件（contribution.md或MY_CONTRIBUTIONS.md，目录按手册）里记录：课程提供的部分、自己改的文件和理由、借助AI的部分、测试命令与实际结果、仍未实现的内容。没有完成独立改动时明确写“参考实现复现”，简历可描述复现与验证，不能写独立设计了全部系统。


## 06 交付前：检查当前源码而不是旧绿勾

在项目文件夹执行下面命令。verify 会真正运行该项目的测试和有限时的端到端检查，记录当时源码摘要；修改源码后，旧通过会过期，需要重跑。运行结果保存在 .careergym/verification/，其中原始日志只留本机。
数据项目应能解释有效行、隔离行、金额单位、重复导入、冲突回滚与迟到修订；API项目要演示真实HTTP、幂等请求、错误输入、版本冲突与重启持久化；ML项目要说明合成数据、时间切分、标签可用时间、基线、阈值选择、指标与重载预测。
ML自动smoke在临时目录训练验证，证明程序可运行；正式交付还要按手册在自己的 artifacts/run-001 中生成报告并逐项核对。自动化不替代你自己的演示、独立变更和口头解释。

质量项目要展示独立预期、故障版真实失败、修复后回归、夹具隔离与文件不覆盖；PostgreSQL项目要展示事务回滚、最后名额并发、对象授权、撤权后的旧事件重放与取消/恢复；优化项目要展示贪心失败反例、小规模枚举、CP-SAT状态、预算和独立可行性检查。测试数据库、demo token和DSN只留本机，按项目手册配置环境后再运行verify。


```powershell
.\.venv\Scripts\python.exe ../../tools/portfolio.py verify --project .
.\.venv\Scripts\python.exe ../../tools/portfolio.py publish-check --project .
```


## 07 导出干净仓库

publish-check 核对当前源码是否仍对应成功验证，并扫描常见凭据格式、敏感文件名、大文件和不应发布的生成物。它只报告位置，不回显凭据；扫描不能保证发现所有私人内容，仍要检查文件列表和实际文字。
export 只在该检查通过后生成一个新目录，不覆盖现有目录。它排除虚拟环境、缓存、运行数据库、训练模型、原始运行日志、个人学习状态；生成的 docs/LOCAL_VERIFICATION.json 仅保留简化的本地验证证据，明确不是GitHub CI或你的独立掌握。
项目数据是随课程生成的合成数据。不要把后来加入的真实客户、个人或雇主数据直接公开。网页、README和简历统一说明数据性质。


```powershell
.\.venv\Scripts\python.exe ../../tools/portfolio.py export --project . --dest ../../github_projects/ops-data-pipeline
cd ../../github_projects/ops-data-pipeline
```


## 08 在本机初始化Git

在刚导出的项目文件夹执行。先检查已有.git：若是你之前创建的仓库，先看状态和远端，不重复创建或改远端。下面的新仓库流程不会连接其他学习日志仓库。
git add . 之前看 .gitignore 和实际文件；暂存后再看文件名与差异。发现不该上传的文件，先取消暂存并保留工作文件：已有提交的仓库用 git restore --staged -- <路径>；还没有首次提交的仓库用 git rm --cached -- <路径>，目录加 -r。处理后重新核对暂存区再提交。不要用force推送解决历史冲突。
首次提交提示身份未配置时，仅在这个项目设置 user.name 与 GitHub Settings → Emails 中确认的 noreply 邮箱；不要把示例占位文字当成真实身份，也不要改全局设置。


```powershell
git init -b main
git status --short
git add .
git diff --cached --stat
git diff --cached --check
git diff --cached
git commit -m "Add reproducible portfolio project with documented provenance"
```


## 09 创建GitHub仓库并上传

先安装官方GitHub CLI，运行 gh --version。gh auth status 显示当前账户；未登录时亲自在终端运行 gh auth login，按交互操作，不把token贴到聊天或文件中。使用 gh api user --jq .login 核对将要创建仓库的账户。
下面以公开简历作品为例：--public 会让仓库内容公开。尚不想公开就改为 --private，验证与整理完后再调整。命令从刚才的项目文件夹执行，默认在当前已登录账户创建仓库。
仓库名已存在时先用 gh repo view <账户>/<仓库名> 核对。不要覆盖现有项目；选新名称或按已有仓库正常分支/提交流程处理。上传出错时先查看 git remote -v 和 git status，禁止盲目删除远端或强推。


```powershell
gh auth status
gh api user --jq .login
gh repo create ops-data-pipeline --public --source . --remote origin --push
gh repo view --web
git remote -v
```


## 10 上传后核对CI和干净克隆

六份项目都带GitHub Actions配置。PostgreSQL项目使用Ubuntu与PostgreSQL 17服务；其余项目配置Ubuntu/Windows、Python3.11/3.12矩阵。具体命令以各项目工作流为准，质量项目使用pytest。本地通过并不代表GitHub已通过；只有实际Actions运行才能写“CI通过”。首次失败按失败日志修复后正常提交推送，保留真实历史。
在一个新的文件夹克隆仓库，按照其README重新建立环境、安装依赖、运行测试和演示。不要沿用原项目虚拟环境来证明陌生人能复现。把实际使用的Python版本、命令、关键输出写进自己的交付记录。
如果远端尚未创建，此包中的CI文件只是配置，既没有运行编号也没有真实绿色徽章。不要手填一个成功状态。


```powershell
gh run list --limit 5
gh run view --log-failed
# 只有确实需要查看失败运行时才执行上一条；多个运行可带实际run id。
# 新目录：把下面URL替换成 gh repo view 得到的实际地址。
git clone https://github.com/YOUR_ACCOUNT/ops-data-pipeline.git
```


## 11 README、演示和简历怎么交

每个仓库至少交：清楚的问题与范围、项目结构、可复制安装/运行命令、输入数据说明、真实测试方式、一个成功案例和一个失败案例、设计取舍、未完成项、来源与个人贡献。
README开头让招聘者快速知道它做什么；建议录制2–3分钟演示：提出一个业务需求，运行实际命令，展示结果，再讲一个错误如何被挡住。这里是建议的演示长度，不代表已经录制。
英文简历模板在每份手册cv字段中；只有完成相应工作后才可使用，并把数字替换为你自己的测量。ML的900行合成数据与F1属于教学实验，不能写成真实客户预测成效；SQLite项目不能改写成生产PostgreSQL经验；本地HTTP重启测试不能称为大规模并发验证。
贡献记录中尚空白的部分保留未完成。一个能解释、能复现且做过独立改动的项目，比把六个参考仓库都叫作独立商业项目更有证据。


## 12 最终交付标准

可复现：新环境按照README能安装、测试、运行；依赖和Python版本明确。
正确性：业务边界有正例与反例；数据/HTTP/模型结果来自实际执行。
版本与证据：当前源码对应最新验证；提交历史真实；远端URL可访问；CI状态来自真实运行。
可阅读：文件夹清楚、命令有当前目录、输出有解释、错误能定位。
贡献：提供代码、AI协助、个人独立修改分开写；能说明至少一个设计取舍和一个失败修复。
范围：当前6个是具体局部作品，不等于24领域、47阶段或120条要求全部完成。PostgreSQL项目的本地demo token与对象授权只覆盖教学API边界，生产OAuth/OIDC、云服务、监控与运维仍按项目明确保留；优化项目不声称临床排班合规、公平性或LLM代理已实现。


## 官方资料与检查日期

检查日期：2026-11-16，Pacific/Auckland。命令与CI配置参考GitHub官方文档。云端动作版本以当前README为据，使用actions/checkout@v7与actions/setup-python@v7；自托管runner需要按官方要求更新。本项目使用GitHub托管runner。


- [GitHub CLI创建仓库](https://cli.github.com/manual/gh_repo_create)
- [GitHub本地代码上传流程](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)
- [Python持续集成](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
- [checkout官方仓库](https://github.com/actions/checkout)
- [setup-python官方仓库](https://github.com/actions/setup-python)