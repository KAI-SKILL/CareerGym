# B3独立审计记录

本审计从 `DOCKER_CONTRACT.md` 与原始 `full_plan/docker_pilot.md` 抽取义务，再核对源码、执行独立反例，并回查修复。审计日期：2026-11-16。当前开发环境没有可用Docker服务端；配置解析、纯逻辑测试、真实HTTP组件测试和真实容器验收分别列明，未验证项不计通过。

## 从原规格抽取的验收与反例

| 编号 | 原规格要求 | 必须观察的证据或反例 |
|---|---|---|
| D-A01 | 环境与学习错误分开 | 无CLI、无daemon、非Linux容器或无Compose均不能产生实作通过；仅客户端版本不足 |
| D-A02 | 独立实验，不覆盖已有内容 | 新项目名与凭据；已有陌生目录拒绝覆盖；db不占用户5432，API只loopback |
| D-A03 | 文件与执行合同 | 固定镜像digest、不可变文件摘要、仅DB_HOST/APP_PORT为课程编辑位置；未知镜像/挂载/特权不执行 |
| D-A04 | 初始唯一故障 | API live成功、ready失败、日志主机localhost及直接SQL成功；不是等待ready成功再展示初始状态 |
| D-A05 | 因果判断与帮助 | 选择两条真实诊断记录，保存预测/解释；不存在的记录ID不能代替证据；帮助不可清除且不覆盖草稿 |
| D-A06 | 配置保存不等于生效 | restart不应冒充up更新；保存新配置后旧验证失效，容器实际DB_HOST和ready均需核对 |
| D-A07 | 新随机数据与幂等 | 每轮不可预测note；同轮恢复原ID/内容；重复POST同内容成功，不同内容409；实际直接SQL可查 |
| D-A08 | API重建持久化 | 重建前后容器/实例身份改变，同note ID和内容由API与SQL交叉核对 |
| D-A09 | 整套重启持久化 | down无-v，up后等待ready；容器/项目/卷身份关联、同note读取和直接SQL；不能由新种子冒充保留 |
| D-A10 | 运行中断线恢复 | 停db时live200、ready和数据503；恢复后有限等待，再读同note；健康启动依赖不冒充运行期重连 |
| D-A11 | 完整证据链与状态 | verify只核对已做活动，不替用户全自动通关；只有ready、截图、布尔函数或拼接不同项目证据不得通过 |
| D-A12 | 重开与并发 | 状态重开后重新探测；历史与当前环境分离；执行时编辑/双击/不同版本保存不覆盖运行快照 |
| D-A13 | 新store任务 | 独立项目、18081、store服务、错误旧名db；草稿推断为空；帮助与主任务分开 |
| D-A14 | 输出与执行边界 | 参数固定argv、无任意shell；日志有上限且脱敏；密码不入返回、导出或公开证据；暂停退出不清卷 |
| D-A15 | PowerShell工具 | Get上下文随端口改变；New/Get同轮ID；真实轮询期限/次数限制，异常停止而非继续数据步骤 |
| D-A16 | 不夸大验证 | 开发机Docker验收、用户Windows验收、教学效果分别记录；替身和静态解析不能认定真实容器通过 |

可选D02（启动未就绪故障）单独保留，不得由D01通过自动带过。

## 开发环境事实

原环境没有Docker/Compose/Podman/containerd，也没有可用daemon socket。为真实配置解析准备了官方Docker CLI 29.9.3和Compose v5.7.1；Compose发布资产SHA-256已按官方元数据核对，未将这些工具打入学习包。

`docker version`返回客户端信息，但连接 `unix:///var/run/docker.sock` 失败；没有取得服务端版本。外层UID映射只有一个UID，NoNewPrivs启用，缺少newuidmap/newgidmap，标准rootless条件不满足。没有通过权限绕过、模拟日志或假容器补造实测结果。

## 独立检查结果

`python -m unittest discover -s tests -p test_docker_acceptance.py -v` 最终运行 **28项，全部通过**，无跳过。组成是2项真实环回HTTP测试与26项文件/状态/显式协议替身测试。它们不构成真实Docker容器端到端通过。

协议替身仅位于测试文件，类名为 `ProtocolDouble`，输出命令标有 `TEST_ONLY_DOCKER`。为攻击验证器成功分支，该测试夹具明确设置 `real_docker=True`；产品HTTP API没有注入此夹具的入口。另有反例确认声明 `real_docker=False` 的传输不能写入通过证据。测试内出现的成功链只证明验证器接受/拒绝条件，不证明容器、网络或卷实际工作。

| 义务 | 此次实际核对与结果 | 证据范围 |
|---|---|---|
| D-A01 | 实际官方CLI探测得到installed=true、compose=true、daemon=false、status=blocked；无daemon反例在任何实验命令或HTTP前中止 | 真实环境探测＋状态测试；未取得服务端OSType |
| D-A02 | 非空陌生目录保留原文件；db/store项目目录、名字、端口、帮助独立；官方Compose解析确认只API映射127.0.0.1 | 真实文件与真实Compose解析；端口占用/隔离运行仍待Docker |
| D-A03 | 不可变app.py变更、privileged等未知Compose草稿均保留且拒绝执行；已登记目录的manifest身份变化拒绝恢复；镜像与依赖锁源码核对 | 文件与协议测试；未拉取或运行镜像 |
| D-A04 | 替身链必须同时有live200、ready503、日志目标及直接SQL；初始观察不是等待ready200 | 验证器逻辑；完整Docker故障初态未实跑 |
| D-A05 | 不存在/其他项目记录不能选；帮助只能增加且保存不能清除；作业期间看三级帮助会写入该attempt帮助状态 | 文件/状态与并发测试；解释语义需人工评阅 |
| D-A06 | 保存后validation变stale；restart保持旧运行DB_HOST不能通过check_ready；apply后需当前环境检查 | 协议测试；真实Compose重建更新待实跑 |
| D-A07 | 丢失attempt文件不会再生成；重复写同轮保留原note但使后续持久化证据失效；verify每次另生成不同探针，不替换主note | 文件/协议测试；真实事务见下方组件证据 |
| D-A08 | 源码核对要求容器ID与API实例改变，并且API、直接SQL读回同值；完整测试链执行相应分支 | 协议测试；真实API容器重建未验证 |
| D-A09 | 只执行down无-v；卷名/创建身份/驱动/标签与写入及重启链关联；替换卷保留旧值、替换后重插均被拒绝；首次孤立卷/网络拒绝复用 | 协议与源码核对；真实Docker命名卷未验证 |
| D-A10 | 源码要求db确实exited、live200、ready及数据503；恢复要求同一API实例，原note与SQL一致 | 协议测试；宿主机真实PG进程恢复有组件证据，容器网络恢复未验证 |
| D-A11 | 仅ready+note不能满足完整链；直接SQL错值不能用HTTP成功代替；最终随机探针要求POST/GET/SQL；当前卷与恢复时容器需一致 | 反例测试；不据此声称学员理解或真实容器通过 |
| D-A12 | 重开保留历史validation但当前environment为unknown；运行中保存和第二作业被拒绝；旧revision、非法端口保存不覆盖原稿 | 真实文件/状态/线程测试；浏览器走查见主验证记录 |
| D-A13 | 独立store变式在测试中重新完成全链，初始DB_HOST为错误旧名db；18081、空帮助、新note，主任务状态完整保留 | 协议测试；store真实Docker完整链待执行 |
| D-A14 | 实际返回/导出没有生成数据库密码或原始inspect环境中的秘密；固定argv与字段允许列表源码核对；陌生项目容器/卷在HTTP前拒绝 | 文件/协议测试＋源码审阅 |
| D-A15 | 两个真实HTTP反例证实Python执行器按总预算中止、仅响应头不算成功；课程首次New与续做Get-Required分开，UI已按attempt_note选择；PS7组件记录已核对 | 本审计执行Python HTTP测试；PS7由集成验证执行；Windows5.1未验证 |
| D-A16 | 环境阻塞、真实Compose解析、组件集成、协议替身与未执行Docker均分开记录；D02和原Q053剩余目标未被自动勾为完成 | 文档/代码/范围审查 |

对最终交付源码另通过真正的 `DockerEngine` 和官方CLI/Compose执行两套 `validate_config`：主任务db/localhost/18080与新任务store/db/18081均返回 `observed`，明确“这不证明服务已经启动”，不是 `passed`。同时environment仍为blocked。独立解析还核对了PG17挂载目标、没有数据库宿主机端口、健康检查访问notes、service_healthy和固定digest。临时工具与原始探测记录只保留在开发scratch，不打包成产品依赖。

## 审计发现与修复回查

| 发现 | 修复与复测 |
|---|---|
| HTTP响应头200后正文超时可能被当成成功；持续滴流可能绕过每次read超时 | 用真实本机HTTP服务器先复现两种失败，再复测总deadline和不完整body拒绝成功；两项已通过 |
| 旧持久化链可能被删除卷后重建/重插旧值继续使用 | 重写会清除后续proof；verify比较当前卷与已验证容器/实例，且核对顺序；两种卷替换攻击及重复写反例通过 |
| 首次无容器时仍可能存在同名孤立卷或网络 | 首次启动显式检查两类资源并阻断冲突；两个反例通过 |
| 已登记目录的恢复缺少manifest身份核对 | 恢复前核对manifest；改成foreign-project后拒绝且保留原文件 |
| 作业运行中看答案可能让attempt仍记录旧帮助级别 | 完成记录合并当前最高帮助状态；并发反例确认help_level=3、answer_viewed=true |
| 课程写入命令可能在原attempt丢失后新建记录 | 首次New与续做Get-Required分离；helper与引擎检查已开始标记/已知原记录；丢失文件反例不生成新ID |

以上修复由对应作者实现，本审计独立读取最终源码并执行回归。未发现新的代码阻断缺陷；这不是无缺陷保证，且环境阻塞仍使真实容器验收门槛未满足。

## 其他真实组件证据的交叉核对

审计读取了 `docker_lab/COMPONENT_VALIDATION.md` 以及开发临时目录的原始PG结果JSON。实验包作者实际使用PostgreSQL17.12、锁定psycopg3.3.9和交付API源码，取得7项本地进程组件结果：真实ready、随机事务201/200/409及独立SQL、API进程重启、PG进程停止时live200/ready与数据503、PG重启恢复、真实错误密码分类、缺表时ready503。原始JSON记录了随机ID、实例改变、HTTP状态与耗时。本审计未重复执行该PG集成，因而只将其记为作者实测并经原始结果交叉核对，不冒称独立重跑。

主集成验证者另实际执行PowerShell7.7 Linux helper的6项测试，包含正文滴流超时；并核对已开始但attempt丢失时阻止新建。这是PS7 Linux结果，不能替代WindowsPowerShell5.1。两个执行器的限时组件结果也不能替代真实容器网络中的所有失败时序。

## 原120项范围完整性回查

将B3的 `docs/full_plan/` 与B2基线直接逐文件、逐字节比较：**7份文件全部相同**。`scope_plan.md` 也逐字节相同。它们未因实现Docker样例而删除或弱化：

- `coverage_120_detail.md` 恰有Q001–Q120，编号连续且不重复；120份原技能、原任务、原交付物、原验收、原迁移变式、原新增条件、原先修字段全部存在，题名也随完整文件保留。
- `capability_map.json` 保留120个coverage_rows、24个domains、47个capability_stage_nodes、5条routes；所有行及字段与B2完全相同。
- 完整覆盖明细SHA-256为 `700d0b604325684c11cce864552ff158381bf182fd4527b6dc285ae1a0de17db`；能力映射为 `9fdbaceb0eb379b3257b066b9376bcb1fffbbf7f6fe9dcf2929fcf2f4c991bd1`；Docker原规格为 `1cf572be1e8aed90ca5a768fe8af4b1eb2e0ade8862cd7c897263052392a4f45`，均与B2一致。
- 原规格草稿中的旧状态作为来源快照保留，当前实现状态由本文件、`docker_requirements.md` 和 `docker_validation.md` 另记，不能把来源快照的规划通过当实施通过。
- 原Q053还包含assignment/事件一致、慢启动、只读报表服务及受限权限等更广目标；它们继续登记为后续建设。可选D02也仍单列未实现/未验证，D01不会将整张原卡或整个领域认证为完成。

这证明此次B2→B3没有削减登记的120项范围，不证明120项已经实现，也不把旧学习进度当作本轮学习证据。

## 仍需取得的证据

真实Docker验收尚未完成：需要在有可用daemon的隔离环境中依次执行主任务和store变式的build/up、初始故障、应用修复、随机HTTP与SQL写读、API重建、down/up原卷保留、停db与恢复，并保留实际项目/容器/卷身份。镜像能否在目标机器实际拉取、构建和运行也包含在此门槛。

Windows目标机（Docker Desktop Linux模式与WindowsPowerShell5.1/7）操作、端口冲突与实际路径体验，以及新手走查、解释人工评阅和延迟迁移仍未完成。当前结论是实现与组件层可继续交付验证，**不能宣布原规格要求的开发方真实Docker端到端验收通过**。
