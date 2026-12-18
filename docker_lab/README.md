# Docker实验包：API活着，为什么数据库连不上？

这个包提供API和数据库骨架。你要观察真实服务、解释证据、修改Compose配置，再验证重建后同一条数据仍在。API编写、数据库建模和连接恢复代码是已提供的能力，不算你的独立实现。

先在CareerGym中进入Docker工作台并准备实验，程序会创建独立目录、随机项目名和仅用于本实验的密码。默认Windows目录为 `D:\CareerGymLabs\docker-pilot`；如果准备时选了别处，后面的命令都在那个实际目录执行。**不要直接在本模板目录启动**：这里的 `compose.template.yaml` 仍有准备器占位符。

本包默认PostgreSQL 17，不连接你已有的数据库，不映射数据库端口。API映射只监听宿主机127.0.0.1。不要公开这个教学接口，也不要把真实资料放入其中。

## 先认识你会操作的东西

| 名称 | 在本实验里是什么 |
|---|---|
| 镜像 image | 用来创建程序运行环境的固定材料包；本包固定版本和digest |
| 容器 container | 从镜像启动出来的一次程序实例；重建会换实例 |
| 服务名 service | Compose配置中的名字；同一项目网络内可以用它找到另一个服务 |
| 宿主机 host | 你运行Docker Desktop和PowerShell的电脑 |
| 卷 volume | 给数据库保存文件的独立存储；它的寿命可以长于容器 |
| localhost | 当前发请求的那个环境自己；API容器里的localhost不是数据库容器 |

先完成三个小动作：运行 `Get-Location`，在文件中找到 `services` 和 `environment`，然后解释“API容器里的localhost指向谁”。不会时用工作台的预备讲解；这不产生Docker实作通过记录。

## 1. 检查环境，保存起点

在PowerShell逐条运行；每条命令结束、检查结果后再做下一条。Docker原生命令的非零退出码不一定让PowerShell自动停下，失败时检查 `$LASTEXITCODE`，先解决问题，不要把整页命令一起粘贴执行。

```powershell
Set-Location D:\CareerGymLabs\docker-pilot
Get-Location
docker version
docker compose version
docker info --format '{{.OSType}}'
docker compose config --services
. .\tools\LabTools.ps1
$lab = Get-LabContext
```

要看到Docker服务端可连接、Compose插件可用、Linux容器模式，服务名为 `api`、`db`。只有客户端版本不够。工作台也可发起同样的真实检查并记录返回码。环境故障单列为未就绪，不算学习错误。

准备产生的 `.env` 要保留；里面的项目名、端口和密码不能每次重生成。可读配置报告会脱敏，不要复制整份含密码的 `docker compose config` 输出去分享。命令只针对当前隔离项目；没有停止你其他服务或清理其他卷的步骤。

## 2. 启动后，分别观察“活着”和“能访问数据库”

```powershell
docker compose up -d --build
docker compose ps
Wait-LabHttp -Uri "$($lab.BaseUri)/health/live" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
docker compose logs --tail 60 api
docker compose exec -T db psql -U learner -d lab -c "SELECT 1;"
```

首次需要下载镜像和锁定的依赖，耗时不作为学习速度。正常初始故障表现为：db健康、API存活200、API就绪503、日志指向localhost:5432连接失败、直接SQL成功。这些是要观察的条件，**不是预先生成的验收日志**。如果API尚未存活或db不健康，先处理真实环境/构建错误。

选择支持你推断的两条实际证据，写一句“请求从哪里发出、目标为什么不对”。不要仅凭看到503就猜密码错。初始阶段等待live=200，不要把故意设计的ready=503当成启动失败。

## 3. 自己改配置，再让新配置生效

先预测 `compose.yaml → services → api → environment → DB_HOST` 应该是什么及理由，再编辑。工作台可显示完整文件，保存的配置与容器当前配置会分开标记。只改 `DB_HOST`，数据库端口5432、用户名、数据库名和原密码保留。完整端点“服务名:端口”和DB_HOST字段值不是同一回事。

```powershell
docker compose config --quiet
docker compose up -d --no-deps api
$lab = Get-LabContext
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
docker compose exec -T api printenv DB_HOST
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
```

核对实际环境值和ready，不以文件已保存代替配置生效。`docker compose restart api`不会加载刚改的环境变量；若用过它，保留这次尝试，再用up应用配置。这里不需要重新构建API镜像。

逐步提示在工作台中展开，最后一级才给本题的值和命令。它们不会替你执行后续步骤，也不会清除使用帮助的记录。主课要求解释服务发现；其他可行方案可单列审查，不仅按一个字符串判定所有方案对错。

## 4. 写入本轮新记录，交叉核对HTTP和SQL

这一轮只创建一次随机记录。重试或中断恢复使用 `Get-LabAttempt -Required`，不要换ID冒充同一轮。

```powershell
$attempt = New-LabAttempt
$noteId = $attempt.NoteId
$payload = @{id=$noteId; text=$attempt.NoteText} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$($lab.BaseUri)/api/notes" -ContentType 'application/json' -Body $payload
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose exec -T db psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id='$noteId';"
```

核对返回的ID和内容与本轮记录完全一致。首次写入201；同ID同内容重试200；同ID不同内容409。SQL中的ID由工具生成并先验证受限格式，不要把任意文本直接拼进SQL。API数据库操作是真实事务，返回成功前完成提交；没有固定JSON或内存替身数据库。

如果一次写入超时，结果可能尚未确认，保留ID和内容重试。不要用新ID掩盖原操作的未知结果。API对整个数据库操作设4秒期限，连接、锁和查询还有更短的限制；数据库恢复后新请求重新建连接。

## 5. 分别验证API重建、整套重建、运行期间断线

先记录当前API容器ID、live的instance_id和实际卷标识；工作台会把它们放入本轮证据。

```powershell
docker compose ps -q api
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/live"
docker compose up -d --no-deps --force-recreate api
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose ps -q api
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/live"
```

API实例应变化，记录内容应相同。然后进行整套重建；下面的down不带删卷选项。

```powershell
docker compose down
docker compose up -d
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose exec -T db psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id='$noteId';"
```

同时核对新的容器、原卷身份、HTTP和直接SQL。不要只截一张API图。没有就绪时短暂503不等于数据丢失；等待工具失败会停止本步骤，先诊断，不能继续宣称持久化通过。实验没有 `down -v`、卷删除或prune步骤。

最后观察数据库运行期间暂时停止的情形：

```powershell
docker compose stop db
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/live"
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose start db
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
```

暂停期间live应200，ready和数据接口应503；恢复后同记录可读。请解释：启动时等待依赖健康，与运行期间请求失败后重新连接是两件事。`service_healthy`并不持续替API处理断线。

## 6. 新条件与恢复

另开隔离项目后，数据库服务名改成 `store`，默认API宿主机端口18081，DB_HOST留下错误旧名。重新从配置、日志和真实响应找到原因，再完成读写、API重建和整套重建验证。直接SQL及启停命令中的数据库服务名也改为当前配置里的服务名；不能机械复制主课的db。原任务的帮助与历史保留，新任务另记证据。

重开PowerShell后：

```powershell
Set-Location D:\CareerGymLabs\docker-pilot
. .\tools\LabTools.ps1
$lab = Get-LabContext
$attempt = Get-LabAttempt
```

尚未进入写入步骤时允许没有attempt。已经进入过持久化验证却丢失文件时，先找到原记录，不要生成替代ID。若存在原attempt，再赋值 `$noteId = $attempt.NoteId`。回到初始故障阶段等待live；回到修复后/数据阶段等待ready。

暂停用 `docker compose stop`，未改配置的恢复用 `docker compose start`；改过配置用up应用。再次进入工作台会重新检查当前环境，旧通过不是“服务现在仍正常”。明确开始全新验证轮才使用 `New-LabAttempt -NewRound`，旧轮会先归档。

## 失败分流

| 实际现象 | 下一步 |
|---|---|
| Docker服务端不可连接 | 检查Docker Desktop、当前context、Linux容器模式；保留草稿，不记知识错误 |
| 端口18080被占用 | 不杀未知进程；在准备结果中改APP_PORT，重读Get-LabContext并用up生效 |
| 拉取镜像/安装依赖失败 | 保留registry、DNS、proxy或hash错误；修复网络，不改DB_HOST掩盖构建问题 |
| YAML解析失败 | 看真实错误行，修缩进，只重做配置检查和启动 |
| 容器内DB_HOST仍localhost | 文件与实际环境没一致，检查应用配置的命令 |
| 目标名称不存在 | 读services里的当前名字，核对请求所属容器 |
| 认证错误 | 恢复本实验原有凭据，不尝试用户其他数据库 |
| 数据请求超时 | 保留未知结果和同一记录，查状态与网络，再幂等重试 |

## 验证边界与来源

镜像版本与index digest从Docker官方镜像公开元数据核对，具体来源和获取内容摘要在 `images.lock.json`；这不等于本机已经拉取或运行。实际使用时还要记录容器镜像ID、RepoDigests和Compose版本。API的全部Linux/Python3.12运行依赖都锁定版本及PyPI wheel hash；Docker构建使用 `--require-hashes --only-binary=:all:`。支持常见Linux amd64/arm64容器，其他架构缺wheel时应明确报构建阻塞，不偷偷放宽锁定。

本实验包源码、组件检查、开发方真实Docker验收、Windows实机和真人教学效果是不同证据。是否已完成以主程序 `docs/docker_validation.md` 为准；没有Docker引擎时不会生成容器通过记录。PowerShell helper专项说明在 `tools/README.md`。

D02“running不等于ready”的延迟注入属于原规划的独立可选变式。本包不把D01完成算作D02完成；未实现或未验证的项仍留在完整规划中。

官方依据：

- [Compose网络和服务名](https://docs.docker.com/compose/how-tos/networking/)
- [up更新容器](https://docs.docker.com/reference/cli/docker/compose/up/)
- [restart与环境变量](https://docs.docker.com/reference/cli/docker/compose/restart/)
- [down与卷](https://docs.docker.com/reference/cli/docker/compose/down/)
- [启动顺序与service_healthy](https://docs.docker.com/compose/how-tos/startup-order/)
- [PostgreSQL官方镜像与17/18数据目录](https://github.com/docker-library/docs/blob/master/postgres/README.md)
- [Psycopg事务提交](https://www.psycopg.org/psycopg3/docs/basic/transactions.html)
