# B3 Docker原规格逐项核对

本表直接对照 `full_plan/docker_pilot.md` 与 `full_plan/creation_execution_plan.md`。它记录必须保留的操作、实现落点和证据边界，不以本文存在代替运行验收。实际完成的测试及当前环境限制，以发布时的 `docker_validation.md` 与审计记录为准。源码或离线检查通过不能改写为真实容器已通过。

| 原规格 | 必须保留的行为 | 实现落点 | 需要核对的真实证据与边界 |
|---|---|---|---|
| §1 学习目标 | 启动双服务、故障解释、修改生效、重建后数据保留 | 22步 `docker_lesson.py` 与Docker工作区 | 不是用选择题、布尔函数或模拟日志替代实作 |
| §1 提供者边界 | API/数据库表/Dockerfile/依赖/超时/重连由提供者给出 | `docker_lab/`、课程边界 | 不能算学习者独立开发API或容错能力 |
| §1 目录与先修 | 真实Get-Location、定位services/environment、localhost起点判断 | `LESSON.diagnostics`、准备界面 | 终端和文件记录不靠“填了文本”自动通过；错项有补讲和不同例子的重试 |
| §1 位置解释 | 宿主机、API、数据库三个位置分别说明 | `LESSON.locations`、地址图 | 主机端口与容器端口分开；请求起点决定localhost的含义 |
| §1 环境 | 客户端、服务端、Compose、Linux模式、服务列表分开检查 | `check_environment`、真实CLI结果 | 客户端版本或配置解析成功不能证明服务端可用 |
| §1 环境阻塞 | 保留学习稿，显示环境未就绪 | 环境状态与分支 | 不把无Docker改成离线任务后记实作通过 |
| §2 实验身份 | 独立项目名和目录；不覆盖已有陌生项目 | 准备器、manifest | 随机项目名保留；恢复不重生成身份，不碰用户已有数据库 |
| §2 双服务合同 | 主样例api/db，唯一故意错误DB_HOST localhost | `docker_lab/compose.template.yaml` | 不引入第二个未设计故障；健康检查排除启动竞态 |
| §2 镜像依赖 | 明确版本、锁定依赖、镜像摘要记录 | API Dockerfile、依赖文件、`images.lock.json` | 已固定来源或摘要与实际拉取/运行是不同证据，必须如实标记 |
| §2 网络与卷 | API只映射loopback；db无宿主机端口；项目pgdata命名卷 | Compose合同与执行前核对 | 无固定全局卷名、外部卷、用户数据库目录、container_name或未知特权 |
| §2 PostgreSQL版本 | PostgreSQL 17卷路径正确 | Compose及镜像锁 | `/var/lib/postgresql/data`针对17，不盲用18新布局 |
| §2 凭据 | learner/lab/5432固定、两边凭据一致、日志脱敏 | 准备器、API、证据采集 | .env首次生成保留；不让新手猜密码，不导出整份秘密环境 |
| §2 API合同 | live不依赖DB；ready真实查DB；POST事务/幂等/冲突；GET真实读 | `docker_lab/api/` | 200/201/404/409/503及正文各自正确；固定JSON不得成为通过证据 |
| §2 健康与失败预算 | TCP真实查询并确认notes表；每请求有限时间、释放连接 | DB健康检查、API连接实现 | 进程存在或临时初始化状态不算ready；容器内失败预算≤5秒 |
| §2 有限轮询 | 每次真实GET，限制单次/总时限/轮数，失败抛错停止当前步骤 | `tools/LabTools.ps1`、运行器 | 记录最后响应或错误、正文、轮数、耗时；不固定睡眠后假设成功 |
| §3 启动与观察 | 真正up/build、ps、先live后ready、logs、直接SELECT 1 | start、observe | 初始不等待ready200；日志目标/HTTP503与直接SQL成功交叉核对 |
| §3 推断 | 挑两条实际证据，解释请求起点，先预测再修改 | infer、证据选择 | 证据来自本项目本轮，不能只选择两个空ID或两张截图；解释仍待理解审阅 |
| §3 修改 | services→api→environment→DB_HOST，只填主机名 | edit、配置工作区 | DB_PORT保持5432；db:5432不是DB_HOST值；其他方案单列人工审查 |
| §3 应用 | config检查、up更新、容器printenv、ready实际核对 | validate_config、apply、check_ready | 文件保存不能直接记为容器已更新；restart尝试保留但不误判应用完成 |
| §3 分支反馈 | 旧值、未知名、认证、超时分别定位 | 环境/结果反馈与 `environment_branches` | 不以笼统“再试一次”覆盖具体证据，不把所有超时归为同一种错误 |
| §4 本轮随机数据 | 新ID和内容，只生成一次，原值中断续用 | write_note、.lab/attempt.json | API写与直接SQL一致；重复同内容幂等；缺失原记录时不能换ID伪续做 |
| §4 API重建 | 强制替换API实例，随后读同一ID | recreate_api、check_api_persistence | 重建前后容器/instance身份变化；不重新POST后再声称保留 |
| §4 整套重建 | down不删卷、同项目up、ready后HTTP+SQL读回 | down、up、check_stack_persistence | 原ID/内容/卷身份连续，新容器身份成立；禁止删卷并重插种子冒充 |
| §4 运行中故障 | stop数据库后live200、ready/数据503；start后原数据读回 | stop_db、check_outage、start_db、check_recovery | 真实故障和恢复分开留证；service_healthy不等于运行中自动修复 |
| §4 restart边界 | 依赖启动、明确Compose依赖更新、服务restart策略分开 | explain、补充说明 | 不把depends_on.restart:true解释为崩溃或健康变化时自动重启全部依赖 |
| §5 帮助 | 三级帮助，三级才给修复，保留原草稿与帮助历史 | HINTS、help接口/面板 | bootstrap不泄完整参考；刷新不洗掉看答案记录；新项目帮助单独记 |
| §5 工作区 | 文件、真实命令、目录、变化说明、日志和主动作 | Docker独立前端 | 不复用SQL输入框代替容器诊断；复制命令不算执行；不得暗中替学员操作再记其完成 |
| §5 状态分离 | 活动、验证、环境、帮助同时存在 | 项目状态与尝试历史 | 过去通过可与当前暂停并存；配置变更使相关结果需重查，历史不删除 |
| §5 保存恢复 | 草稿/步骤/项目/摘要/帮助/证据时间/本轮ID恢复 | save、refresh、历史/恢复界面 | 重新探测外部事实；未同步编辑保留；失败不静默使用旧稿；恢复不重置数据库 |
| §5 新条件 | 新隔离项目，store服务/18081端口/错误旧名 | new_condition、new_task | 从新配置和日志判断，仍做读写重建；原主样例保留；不自动认证长期掌握 |
| §5 退出 | stop暂停，start恢复，改配置则up | session_commands与会话说明 | 正常退出不清卷；重新打开PowerShell恢复变量；故障阶段等live、修复后等ready |
| §6 环境分流 | daemon/端口/下载/缩进分别处理 | `environment_branches`、实际错误输出 | 端口占用不杀未知进程；改变端口后BaseUri同步；下载失败不改DB_HOST掩盖 |
| §6 D02 | 独立启动就绪变式，不与D01随机混合 | 保留在课程边界与完整范围 | 本轮未实现时明示待建设，不因D01通过勾选D02 |
| §7 完整验收 | 故障→推断→配置→真实环境→ready→随机写入→两类重建→断线恢复→解释；自动验收另写不可预知的新记录 | verify及不可变attempt证据 | 执行前明确提示新增随机验收记录，以POST/GET/直接SQL交叉核对；不更换主attempt_note，不补做重建/恢复，不用探针成功填补缺失主链；仅ready、固定JSON、截图或绿勾不能通过 |
| §7 验证层级 | 开发方实跑、目标Windows实跑与学习效果分别报告 | 发布验证记录 | 当前开发宿主无可用Docker引擎时必须保留未实测限制，不能用程序测试替换 |

对应的22个主步骤：prepare、check_environment、start、observe、infer、edit、validate_config、apply、check_ready、write_note、recreate_api、check_api_persistence、down、up、check_stack_persistence、stop_db、check_outage、start_db、check_recovery、explain、verify、new_condition。暂停、恢复、重新探测和restart比较作为辅助动作保留，不挤掉主链。

完整的120项要求、24个领域和47个候选阶段继续保留在 `scope_plan.md` 与 `full_plan/`。本表只是B3具体落点，不能替代后续全课程。
