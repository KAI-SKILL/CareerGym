# Docker学习指南：API还活着，为什么连不上数据库？

这次你会亲自启动一个API和一个PostgreSQL数据库，从HTTP、日志和SQL判断地址错误，让修改真正进入容器，然后检查重新创建容器之后数据是否还在。小程序、数据库表、健康检查和重连代码已由实验包提供；本课不把这些算成你独立编写的能力。

这里写出的200、503和查询结果都是**验收期望**。只有你电脑上实际运行得到的记录才是本次证据。开发端源码测试、配置解析或浏览器检查不能代替真实Docker实跑。当前发布已验证与未验证的范围见 `docker_validation.md`。

## 先知道自己在哪里

准备阶段选一次实验目录。Windows可以用 `D:\CareerGymLabs\docker-pilot`，后面始终以页面显示的真实目录为准。打开Windows PowerShell，先运行：

```powershell
Set-Location "D:\CareerGymLabs\docker-pilot"
Get-Location
Get-ChildItem
```

如果用了另一个目录，就替换第一行；不要把本说明中的路径原样当成所有电脑的位置。`Get-Location`告诉你终端站在哪里，`Get-ChildItem`列出这个位置的文件。接着打开 `compose.yaml`，沿缩进找到 `services → api → environment`。找不到时先做页面的终端与文件预备练习，再继续。

| 请求从哪里发出 | 这里的localhost指向谁 | 本实验怎样去下一处 |
|---|---|---|
| Windows浏览器或PowerShell | 你的电脑 | 通过本机API端口进入API容器 |
| API容器中的程序 | API容器自己 | 通过当前Compose项目的数据库服务名与容器端口连接数据库 |
| 数据库容器中的psql | 数据库容器自己 | 直接访问该容器中的PostgreSQL |

同一个词随请求起点指向不同位置。不能因为都写5432，就认为API已经在请求数据库容器。

## 实验里已经有什么

| 名称 | 用途 | 你在本课负责什么 |
|---|---|---|
| 镜像 | 用来启动容器的程序材料 | 识别当前版本及下载/构建错误 |
| api容器 | 接收HTTP并查询数据库 | 读它的状态、连接目标、日志与实际环境 |
| 数据库服务 | 主样例叫db，新条件中名字不同 | 从当前配置查找，不能死记上次答案 |
| compose.yaml | 规定本项目服务、网络、卷和配置 | 主要修改API的DB_HOST，再实际应用 |
| .env | 保存随机项目名、宿主机端口、实验凭据 | 保留同一项目身份；只按页面改端口，不公开密码 |
| pgdata命名卷 | 在容器之外保存本实验数据库 | 核对卷身份在整套重建后仍连续 |
| .lab/attempt.json | 保存这一轮随机记录ID与内容 | 中断后继续用原ID，不重新生成冒充连续验证 |

API只映射到电脑的回环地址，数据库不映射宿主机端口，也不连接你已有的PostgreSQL。主样例默认API端口18080，数据库容器端口始终5432。PostgreSQL版本17使用本包规定的数据路径；不要直接套用18的不同默认布局。

## 先检查环境，不把环境问题算成答题错

在实验目录分别执行：

```powershell
docker version
docker compose version
docker info --format '{{.OSType}}'
docker compose config --services
```

需要服务端能连接、Compose能工作、模式为linux，而且当前配置列出api和数据库服务。只有Docker客户端版本不够。引擎没启动时，先处理Docker Desktop与当前context；课程稿可以保留，实作仍未完成。

网页中复制命令只说明复制了文本。点击明确的执行动作才会请求本机运行该命令；你也可以在PowerShell按步骤操作。每次先看目录和命令影响，不一次性粘贴跨越多个检查点的整套流程。缺少真实记录时不会靠自填结果补成通过。

## 第一段：启动，收集故障证据

先启动，再看状态：

```powershell
docker compose up -d --build
docker compose ps
```

镜像下载或构建失败就停在这里处理原始错误。数据库应达到健康，API进程应运行。本实验已经提供 `service_healthy` 启动依赖；数据库长期不健康时应先处理环境或实验包问题，不把另一个未知故障混入这堂课。

加载已提供的PowerShell工具。它兼容的目标是Windows PowerShell 5.1和PowerShell 7；目标机实测仍须与开发端测试分开报告。

```powershell
. .\tools\LabTools.ps1
$lab = Get-LabContext
Wait-LabHttp -Uri "$($lab.BaseUri)/health/live" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
```

只有上一步成功后再观察：

```powershell
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
docker compose logs --tail 60 api
docker compose exec -T db psql -U learner -d lab -c "SELECT 1;"
```

主样例的故障期望是：live=200，ready=503，API日志显示它在连接localhost:5432，而数据库内SQL成功。先等待live是因为这一步要看故障；一开始就等ready=200会把故意设置的错误误读成启动超时。

从实际记录选择两条证据，写下请求由谁发出、当前地址指向谁，以及你打算改哪个配置。可以用“API连接失败目标”和“数据库直接SQL成功”相互核对。只看到API活着不能证明数据库连接正确；只填写一句话也不能代替观察。

## 第二段：先改文件，再让容器采用它

在 `compose.yaml → services → api → environment → DB_HOST` 中按自己的推断修改主机名。数据库服务名要从当前配置读取。`DB_PORT`已经单独保存5432，因此不要把“主机:端口”整串写入DB_HOST。用户名、数据库名、密码和隔离设置由准备器提供，本课不要求你猜这些值。

保存后先检查：

```powershell
docker compose config --quiet
```

缩进错误就根据实际行号修复。配置能解析并不表示API已经使用新值。再更新API：

```powershell
docker compose up -d --no-deps api
```

这里只改环境配置，不需要重新构建镜像。若误用了 `docker compose restart api`，保留这次尝试：restart不会装入修改后的环境变量。继续核对当前容器实际值，不能凭文件内容猜它已经改变。

```powershell
$lab = Get-LabContext
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
docker compose exec -T api printenv DB_HOST
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
```

期望容器采用当前项目的数据库服务名，并得到ready=200。仍是旧值时查配置应用；未知主机时查服务名；认证失败时恢复实验提供的凭据关联；超时时查服务状态和网络。不要用一句“再试一次”替代这些差别。

## 第三段：保存一条新的记录

第一次进入本轮持久化检查才生成ID。已经有记录时，用原值继续。以下操作由网页动作或工具管理，别在重建后另起一轮：

```powershell
$attempt = New-LabAttempt
$noteId = $attempt.NoteId
$payload = @{id=$noteId; text=$attempt.NoteText} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$($lab.BaseUri)/api/notes" -ContentType 'application/json' -Body $payload
docker compose exec -T db psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id='$noteId';"
```

上面第一行只用于明确开始新一轮。若本轮已生成过记录，改用 `$attempt = Get-LabAttempt -Required`，然后继续下面的赋值、POST和SQL核对；找不到原记录会停止，不自动新建。

新写入应为201；同ID同内容重试可为200；同ID不同内容应409。直接SQL必须读到同一ID与内容。ID由工具生成并限制为小写字母、数字和连字符；不要把任意外部文字拼到这条SQL里。

若之前已进入数据步骤而原attempt文件不见了，要停下来核对。不能新建一个ID、重新插入，然后称原来的数据一直保留着。

## 第四段：分别验证两种重新创建

先记录当前API容器与instance身份，然后只重新创建API：

```powershell
docker compose up -d --no-deps --force-recreate api
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
```

需要看到API实例真的变了，但读取的ID和内容没变。本段不能重新POST记录来补结果。

接着移除本项目容器和网络，保留命名卷：

```powershell
docker compose down
```

本课命令不加 `-v`，不清卷，不执行prune。然后在**原目录、原项目名**下重新创建：

```powershell
docker compose up -d
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
docker compose exec -T db psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id='$noteId';"
```

核对HTTP、直接SQL、原记录内容、原卷身份和新容器身份。只有一张API截图不够；固定返回值、删除卷后重插同样种子、换到另一数据库，都不能证明这条链。

## 第五段：运行期间断线，再恢复

暂停本实验数据库：

```powershell
docker compose stop db
```

再分别观察：

```powershell
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/live"
curl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
```

期望live仍为200，需要数据库的ready与数据接口为503。失败响应需要在有限时间内返回；短暂不可访问不等于数据删除。API的请求超时和后续重连由实验包提供，不能因此声称你已实现容错。

恢复数据库后，先检查ready，再读原ID：

```powershell
docker compose start db
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
curl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"
```

`service_healthy`处理的是启动依赖时机；运行后数据库断线需要应用处理连接失败。`depends_on.restart: true`也不是“任何崩溃或健康变化都自动重启全部依赖”的承诺，更不是服务级restart策略。本课不用增加这一选项。

## 把证据与自己的解释留下

最后用几句话回答：最初连接由谁发出，哪两条真实证据支持你的判断；文件修改如何进入容器；两种重建各改变了什么，保留了什么；数据库暂停时live和ready为什么不同。

完整检查会核对已有证据与当前事实，**并向本实验数据库新增一条新的随机验收记录**。程序用POST、GET和直接SQL核对这个不可预知的新ID与内容，检查接口是否真的读写数据库，而不是固定返回旧答案。页面会在执行前说明这项写入影响，并保留实际结果。

这条额外记录不会更换你的主记录或 `.lab/attempt.json` 中的本轮身份，也不会替你补做API重建、整套重启、停库和恢复。缺少主流程证据就指向缺少的步骤，不能因为新记录读写成功而补成整课通过；配置改了仍需要重查。环境、步骤、帮助与验证分开：你可以同时是“过去这一轮通过”“看过参考”“当前已暂停”。解释文本被保存不等于理解已通过人工评阅。

提示可以随时看。第一级提醒请求起点，第二级指出配置与证据位置，第三级才给本项目的参考修复。看过答案不会被惩罚，也不会因刷新洗成未求助。帮助不会覆盖自己的配置草稿。

## 新条件还要从真实配置判断

另开任务会生成另一独立项目：数据库服务名变为store，默认API端口18081，DB_HOST保留错误旧名。主样例草稿、帮助与记录继续保留；新项目的预测从空白开始。

此时把上文终端命令中的db换成**新项目的实际数据库服务名**，并重新读取Get-LabContext获取BaseUri。先看配置与日志，再修复和完成真实读写、重建验证；不能直接填上次答案。新条件通过也不等于延迟再测或长期掌握。

## 暂停和下次继续

正常暂停使用：

```powershell
docker compose stop
```

下次先回到原目录，恢复变量：

```powershell
Set-Location "D:\CareerGymLabs\docker-pilot"
. .\tools\LabTools.ps1
$lab = Get-LabContext
$attempt = Get-LabAttempt
if ($null -ne $attempt) { $noteId = $attempt.NoteId }
docker compose ps
```

未修改配置时可 `docker compose start`；改过配置应使用up应用。仍处于初始故障阶段就有限等待live=200，已经修复则有限等待ready=200。页面会重新探测外部环境，不把历史绿勾当作服务仍在运行。

18080被占用时不要杀未知进程；只改本实验端口，再应用并重读BaseUri。镜像下载失败保留registry/DNS/proxy错误，不要改DB_HOST掩盖网络问题。轮询会在总时限或轮数耗尽时停止，并保留最后状态与耗时；固定sleep不能代替这个检查。

## 保留的后续范围

可选D02专门训练“running不等于ready”：在另一项目中注入可审查的数据库启动延迟，从service_started改为真实健康检查与service_healthy，并换延迟复测。它不与本课地址故障随机叠加，未实现或未实测时保留待建设，不随D01自动通过。Windows目标机、真实Docker故障恢复、教学清晰度与学习效果也各自需要相应证据。

完整课程范围仍见 `scope_plan.md` 和 `full_plan/`。本Docker样例不替代后续真实服务开发、数据库迁移、其他工具或高阶能力。

## 官方参考

- [Compose网络、服务发现与端口](https://docs.docker.com/compose/how-tos/networking/)
- [up配置更新](https://docs.docker.com/reference/cli/docker/compose/up/)
- [restart与环境变量变更](https://docs.docker.com/reference/cli/docker/compose/restart/)
- [down与命名卷选项](https://docs.docker.com/reference/cli/docker/compose/down/)
- [启动顺序与service_healthy](https://docs.docker.com/compose/how-tos/startup-order/)
- [depends_on的具体含义](https://docs.docker.com/reference/compose-file/services/#depends_on)
- [PostgreSQL官方镜像与数据目录](https://github.com/docker-library/docs/blob/master/postgres/README.md)
