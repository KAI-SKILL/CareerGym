状态：B3实验包、真实执行连接与专用工作台已实现；程序、真实PostgreSQL/API组件、官方Compose解析和浏览器检查已有记录。开发环境没有可用Docker服务端，真实容器全链与目标Windows实测仍未完成。下列流程保留完整验收要求，不代表每项已实跑；实际证据见docker_validation.md。旧课程题号、题量、进度与判题合同不构成约束。

## 1. 学习目标、边界与前置诊断

学习者在 Windows PowerShell 中启动一个隔离的双服务实验，通过状态、HTTP 响应和日志定位 API 的数据库地址错误，修改配置并让新配置生效，最后证明重建后数据仍在。成功必须包含实际操作、故障解释与持久化核对，不能只完成选择题。

提供者预先完成 API、数据库表、Dockerfile、依赖锁定、请求级连接超时与恢复机制；这些不计入学习者的 API 编写、数据库建模或容错实现能力。学习者主要修改 Compose 配置，并完成诊断与验证。镜像使用明确版本，制作包时记录实际 digest，不使用漂移的 latest。默认 PostgreSQL 17；数据库只含本实验合成数据。

开始前先让学习者完成三个小动作：在指定目录运行 `Get-Location`；找到 YAML 中的 `services` 和 `environment`；解释“请求发出的位置不同，localhost 指向可能不同”。前两项不会则提供终端/文件操作预备页；第三项不会则先用宿主机、api、db 三个位置的图解讲清，再用一个新地址例子确认理解。预备页完成不增加 Docker 实作通过数。

环境检查与课程作答分开。工作目录统一为 `D:\CareerGymLabs\docker-pilot`；路径可在准备阶段选择一次，后续页面显示真实目录。以下所有 Compose 命令均在该目录执行：

```powershell
Set-Location D:\CareerGymLabs\docker-pilot
docker version
docker compose version
docker info --format '{{.OSType}}'
docker compose config --services
```

预期有可连接的 Docker 服务端、Compose 插件、Linux 容器模式，服务列表为 `api`、`db`。仅显示客户端版本不算引擎可用。环境不满足显示“环境尚未就绪”，保留进度，提供针对性修复入口，不把它计成学习错误。

## 2. 实验包与接口合同

| 文件/资源 | 明确职责 |
|---|---|
| `compose.yaml` | 两个服务、默认项目网络、API 端口、数据库命名卷；唯一故意错误为 api 的 `DB_HOST: localhost` |
| `.env` | 首次准备生成并保留 `COMPOSE_PROJECT_NAME=cg-d01-<随机8位>`、`APP_PORT=18080` 和仅用于本实验的密码；学习中不重生成项目名或凭据 |
| `api/` | 已提供的源代码、Dockerfile、锁定依赖；API 在数据库不可用时仍能响应存活请求 |
| `db/init.sql` | 创建 `notes(id TEXT PRIMARY KEY, text TEXT NOT NULL)`；不插入持久化验收答案 |
| `lab-manifest.json` | 实验包版本、文件摘要、项目标识、预期服务/卷、允许修改位置 |
| `tools/LabTools.ps1` | 预置会话读取、有限 HTTP 轮询与本轮记录生成辅助函数；本课不考编写 PowerShell 工具 |
| `.lab/attempt.json` | 当前持久化验证的唯一 ID、内容及尝试标识；中断后读取原值，不重新生成 |
| `evidence/` | 每次真实尝试的命令、返回码、日志、HTTP 状态/正文、配置摘要、容器 ID 和时间 |

API 只绑定 `127.0.0.1:${APP_PORT}:8000`。db 不映射宿主机端口，不接用户已有 PostgreSQL。`pgdata` 为本项目命名卷，挂到 PostgreSQL 17 的 `/var/lib/postgresql/data`；不使用固定全局卷名、宿主机数据库目录、外部卷或 `container_name`。准备器检查项目标识冲突，不覆盖已有实验。此挂载路径针对 17，不直接套用于 18 的新默认布局。[S7]

固定数据库用户名为 `learner`、数据库名为 `lab`，API 的 `DB_PORT=5432` 预置保留；api 的 DB_USER、DB_NAME、DB_PASSWORD 与 db 的对应设置来自同一份准备结果。凭据不由本课学习者猜测或临时替换。证据采集仅保留允许公开的连接目标，配置报告先去掉密码等值，再计算所需比较摘要；不要求上传整份环境变量。

| 接口 | 合同 |
|---|---|
| `GET /health/live` | 200；返回 `status=live`、本进程 `instance_id`，不依赖数据库 |
| `GET /health/ready` | 实际连接数据库并查询；成功 200，失败 503；返回安全错误类别，不回显密码 |
| `POST /api/notes` | 接收 `{id,text}`，实际提交事务；新记录 201；同 ID 同内容可重复调用并返回 200；不同内容冲突返回 409 |
| `GET /api/notes/{id}` | 实际数据库读取；存在 200，不存在 404，不可访问数据库 503 |

数据库健康检查通过 TCP 连接本容器数据库，执行真实查询并确认 notes 表可访问，避免只凭进程存在或初始化中的临时状态放行；它不证明 API 的地址、密码或网络必然正确。主样例已提供 `depends_on.db.condition: service_healthy`，排除启动竞态，集中诊断地址。API 每次请求建立连接、设置有限超时，失败后关闭连接并返回；数据库恢复后新请求可重连。接口失败应在五秒内清楚返回；此预算只针对容器内查询，不包含镜像下载。这些是已提供能力，不要求初学者现场编写。

**预置等待工具合同。** 制作实验包时提供 `Wait-LabHttp -Uri <地址> -ExpectedStatus <状态码> -TimeoutSeconds 60 -MaxAttempts 30`，兼容 Windows PowerShell 5.1 及 PowerShell 7：真实发送 GET，每次请求超时不超过五秒且受剩余总时限约束；非预期响应与网络异常都记录，间隔至多一秒后再查，达到总时限或轮数即停止。收到指定 HTTP 状态且在总期限内完整读取响应才成功；失败记录最后状态码或连接错误、脱敏正文、轮数、耗时和地址，抛出当前步骤的终止错误，页面保持“待诊断”，不会继续数据验证。它不启动服务、不改配置、不固定睡眠后假定成功。下列步骤按次序执行，前一步失败先处理，不能整块无条件跳过错误。`Get-LabContext` 从当前配置读取 BaseUri，端口变动后重新读取；这些辅助能力预置，学习者无需自己实现。工具已制作，PowerShell 7.7 Linux下真实组件检查通过；Windows PowerShell 5.1/7目标机实测仍待完成。

## 3. 主流程：观察、推断、改动、验证

**启动与观察。** 执行 `docker compose up -d --build`，再执行 `docker compose ps`。预期 db 达到 healthy、api 为 running；首次下载/构建时间不作为学习速度指标。若 db 长期 unhealthy，先进入环境/实验包排查，不能把第二个未设计故障混入主题。

```powershell
. .\tools\LabTools.ps1
$lab = Get-LabContext
Wait-LabHttp -Uri "$($lab.BaseUri)/health/live" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
docker compose logs --tail 60 api
docker compose exec -T db psql -U learner -d lab -c "SELECT 1;"
```

先有限等待 live=200，确认 API 已经能接收请求，再观察预期的 ready=503、日志中的连接失败目标 localhost:5432、数据库直接查询成功。初始不能等待 ready=200，否则会把故意设置的故障当启动失败。程序显示“进程已启动，但数据库访问失败”，要求学习者选出支持自己推断的两条实际证据，并用一句话说明请求从哪个容器发出。日志固定保留错误类别与主机，不依赖某版驱动的完整英文错误串。

**定位与修改。** 页面指向 `compose.yaml → services → api → environment → DB_HOST`，让学习者先预测应填哪个名字及理由，再自行改动。正确填写为 `DB_HOST: db`；已有 `DB_PORT: 5432` 保留。`db:5432` 只表示完整连接端点，不是 DB_HOST 字段的值。同一 Compose 网络中用服务名连接，不用宿主机 localhost、外部数据库或临时容器 IP。[S1]

```powershell
docker compose config --quiet
docker compose up -d --no-deps api
$lab = Get-LabContext
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
docker compose exec -T api printenv DB_HOST
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
```

预期 YAML 可解析，新容器环境为 db，ready=200。这里只改环境配置，不需要重建镜像；`up` 会根据配置变化重建相应容器并保留挂载卷。[S2] 如果学习者用了 `docker compose restart api`，页面解释它不会载入修改后的环境变量，保留其尝试记录，再引导运行正确更新命令。[S3]

检查失败先显示当前证据差异：仍是 localhost→配置未生效；变为未知名称→核对服务名；密码错误→恢复实验包提供的凭据；连接超时→检查服务状态和网络。禁止用“再试一次”概括所有失败。未修改预期位置但提出另一可行方案时，单列人工审查，不能仅凭字符串不等于 db 就宣判所有方案错误；本课仍要求解释服务发现机制。

## 4. 数据保留与运行中故障

新一轮持久化验证开始时仅调用一次预置 `New-LabAttempt`。它产生新的随机记录 ID 和内容、保存到 `.lab/attempt.json` 并返回 NoteId/NoteText；ID 只含小写英文字母、数字和连字符，并在使用前校验，因此下方 SQL 引号内插入的是受限格式生成值。学习者确认显示的值，无需学习 UUID。中断或重试本轮使用 `Get-LabAttempt` 读取原值，不能重新调用生成器。全新一轮生成新 ID，不再复用 persist-001；同轮重复 POST 使用相同内容，不触发不同内容的 409。自动验收另生成不可预知的新值，防止固定返回。

```powershell
$attempt = New-LabAttempt
$noteId = $attempt.NoteId
$payload = @{id=$noteId; text=$attempt.NoteText} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$($lab.BaseUri)/api/notes" -ContentType 'application/json' -Body $payload
docker compose exec -T db psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id='$noteId';"
docker compose up -d --no-deps --force-recreate api
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose down
docker compose up -d
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose exec -T db psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id='$noteId';"
```

分别记录 API 重建前后实例/容器变化，以及两次读取的 ID、内容一致。整套重新启动后同时复查 SQL、卷标识；仅 API 截图不能替代数据库证据。普通 down 默认不删除命名卷，`down -v` 会删除；实验指令不含 `-v`、卷清理或 prune。[S4] 等待 ready 后再读，短暂 503 不等于数据丢失。

随后可执行 `docker compose stop db`：live 应仍为 200，ready 与数据接口应为 503。恢复时按下列步骤有限等待 ready，再读取同一个 ID：

```powershell
docker compose start db
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
```

必须说明“启动依赖检查”和“运行期间断线恢复”是两件事。`service_healthy` 不持续替 API 处理断线；`depends_on.restart: true` 只针对明确的 Compose 依赖更新/重启操作，不等于容器运行时崩溃重启或健康状态变化时自动重启依赖方；它也不是服务级 restart 策略。[S5][S6] 主课无需添加此选项。

## 5. 帮助、重试与中断恢复

帮助分三层，随时可用并记录来源，不因求助禁止继续：①提醒“localhost 是相对谁”；②指向 api 环境值、db 服务名及两项证据；③给出 `DB_HOST: db` 与更新命令，逐项解释。阅读答案后的主样例标为“有帮助完成”，不能通过刷新变成未求助。

学习界面每步只提供一个主动作，并在旁边保留“查看当前文件”“查看真实日志”“需要帮助”。展示命令时同时标明在哪个终端、哪个目录运行和它会改变什么。首次出现时用生活化短句解释镜像、容器、服务名、宿主机端口、卷；解释后仍展示真实术语，不能把所有内容改成抽象按钮。支持复制命令，但不自动替学习者执行再把结果算作其完成。

活动步骤、验证结果、环境和帮助标签分别记录，不能挤成互斥的一个状态。步骤可为“正在观察、已有推断、修改待验证”；验证可为“未完成、未通过、通过”；环境可以同时显示“目前已暂停”，帮助另标“看过提示／答案”或“本次未调用提示”。新变式通过也只记录该次证据，不自动认证独立掌握。首次失败保留原输出；再次尝试生成新记录，不能覆盖失败历史。返回上一页不丢失文件草稿；已修改但未应用的配置显式显示“文件已保存，容器尚未更新”。提示中不会提前把后续步骤全部执行完，也不会每次重新下载实验或重置数据库。

答案后提供独立新条件：在另一隔离项目中，数据库服务名为 `store`、API 宿主机端口为 18081，DB_HOST 保留错误旧名。学习者须从配置和日志找到 store，不能机械填写 db；仍需真实读写和重新创建验证。主样例记录保留，新样例单独记录帮助。延迟再测是后续安排，不在本次阅读答案后直接声称长期掌握。

退出前保存草稿、最近一步、帮助记录、项目名、配置摘要、证据时间和测试记录 ID。再次进入先显示这些信息，然后检查 Docker/目录/项目容器，执行 `ps` 与状态请求重建当前事实；不得凭旧绿勾假设服务还在。配置或实验包版本变化使相关验证转为“需重查”，不删历史证据。暂停可运行 `docker compose stop`，恢复用 `docker compose start`；若已改配置则用 `up -d`。正常退出不清卷。

重新打开 PowerShell 后，先回到工作目录，执行 `. .\tools\LabTools.ps1`、`$lab = Get-LabContext`、`$attempt = Get-LabAttempt`、`$noteId = $attempt.NoteId` 恢复会话变量。尚未进入数据步骤时允许没有 attempt，不替用户生成新记录；进入过该步骤却找不到记录则暂停核对，不能换 ID 假装连续验证。恢复到原始故障阶段等待 live=200；恢复到已修复或数据验证阶段等待 ready=200，调用上面同一有限轮询工具。超时保留最后真实观察，沿故障类别处理。

## 6. 环境分流与独立就绪变式

| 现象 | 处理与计分 |
|---|---|
| Docker daemon 不可用 | 检查 Docker Desktop 与当前 context；环境阻塞，不判本课失败 |
| 18080 被占用 | 不杀未知进程；改 `.env` 为可用端口，页面所有 URL 同步更新，用 up 应用配置 |
| 镜像拉取/依赖下载失败 | 保留 registry/DNS/proxy 错误；提供网络修复或经校验的预备镜像路径，不改 DB_HOST 掩盖问题 |
| 配置缩进错 | 指向解析错误行，保留草稿，修复后只重试配置检查与启动 |

可选 D02 单独训练“running 不等于 ready”：提供已修正地址的新项目，使用已提供、可审查的故障注入脚本延迟数据库启动，初始依赖为 service_started。学习者观察早期 503，再改为真实健康检查与 service_healthy，并用不同注入延迟复测。固定等待仅用于制造故障，不能作为修复。此变式不与 D01 同时随机出现；需另列行为与证据，未完成不会被 D01 自动带过。[S5]

## 7. 验收与防伪完成

验收链必须保留：真实启动→失败 HTTP/日志→直接 SQL 成功→配置差异→容器实际环境→ready 成功→真实新增/读取→重建与整套重启后同数据→解释因果→新条件任务。每次尝试记录执行环境、实验版本、配置摘要、项目/容器/卷标识和帮助状态。

反例必须被拒绝：只写布尔函数；只返回固定 JSON；只更改页面绿勾；只有截图；仅跑参考答案；只证明 API 进程存活；删除卷后重新插入相同种子冒充保留；更换到用户已有数据库；用固定 sleep 假装可靠就绪。验收器应以新随机记录、直接 SQL、配置/容器关联与重建后的读取交叉核对。自动证据只能证明覆盖的行为；因果说明与教学清晰度仍要独立审阅。

交付阶段先由开发方在真实 Docker 环境完成故障注入和恢复测试，再由用户目标环境试运行；两者分别标注。代理模拟、静态阅读、生成期望日志均不得标成用户实机成功。本版这两类真实Docker实测均未执行，不能由组件或协议替身测试替代；已完成的其他检查见docker_validation.md。

## 官方依据（2026-11-16 查阅）

- [S1：Compose 网络与服务发现](https://docs.docker.com/compose/how-tos/networking/)

- [S2：up 的配置更新与容器重建](https://docs.docker.com/reference/cli/docker/compose/up/)

- [S3：restart 不应用配置变更](https://docs.docker.com/reference/cli/docker/compose/restart/)

- [S4：down 与命名卷删除选项](https://docs.docker.com/reference/cli/docker/compose/down/)

- [S5：启动顺序、service_healthy 与依赖 restart](https://docs.docker.com/compose/how-tos/startup-order/)

- [S6：depends_on 长语法精确定义](https://docs.docker.com/reference/compose-file/services/#depends_on)

- [S7：PostgreSQL 官方镜像数据目录](https://github.com/docker-library/docs/blob/master/postgres/content.md)

