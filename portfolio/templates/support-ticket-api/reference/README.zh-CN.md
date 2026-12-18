# 支持工单 API：从文件夹构建到交付

这个项目模拟后端开发/测试自动化常见工作：把业务需求写成接口合同，保存真实数据，处理重试和冲突，留下测试与交接材料。你会实际启动HTTP服务、发送请求、观察数据库与审计，而不只背接口概念。

完整程序是课程提供的参考材料。先保留提供者基线，再完成独立变更并写清你做的部分。复制代码或自动通过测试都不能证明你已经独立掌握。

## 0. 先看清两个目录

如果你已经克隆或导出了这份完整独立仓库，全部源文件已包含，直接从第1节开始。下面的create仅用于CareerGym课程的starter构建路径，不要在独立仓库里执行。

- starter是待构建的起始项目，核心功能没有实现，初始不能验收通过。
- reference是可对照的完整实现。课程的apply命令按阶段复制文件；同名文件不同会保护当前稿，需要明确备份替换。
- 完成构建或导出后，当前项目本身即可运行，无需CareerGym。不要把.venv、runtime数据库或个人.env上传GitHub。

从CareerGym解压目录创建自己的文件夹（不是在压缩包中执行）：

```powershell
py -3 tools\portfolio.py create support-ticket-api --dest my_projects/support-ticket-api
Set-Location .\my_projects\support-ticket-api
```

现在你的命令位置是my_projects/support-ticket-api。starter尚未包含requirements.txt：先按浏览器手册执行01-intake、02-environment的apply，再运行第1节安装命令；继续按03–14阶段领取和构建剩余文件。浏览器手册每一步列出完整apply命令；复制是领取提供者材料。替换前先查看自己改动；带--replace-with-backup时，工具保存备份再替换。不要删除备份来解决冲突。

## 1. 环境：不用激活虚拟环境

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

应看到Python3.11或更新版本，pip安装成功，pip check无依赖冲突。这个虚拟环境属于当前项目。若系统有多个Python，每次都用当前项目的完整解释器路径，别在另一个Anaconda环境里安装后混着运行。下载失败时检查网络和错误文本，不要直接去掉版本约束。

## 2. 按依赖构建，而不是一次粘完整仓库

| 顺序 | 新文件/工作 | 立刻执行的检查 | 要解释的问题 |
|---|---|---|---|
| 合同 | ticket_api/models.py、tests/test_models.py | python -m unittest discover -s tests -p test_models.py -v | true为什么不是人数1？未知字段怎样处理？ |
| 规则 | ticket_api/rules.py、tests/test_rules.py | python -m unittest discover -s tests -p test_rules.py -v | 维护为什么不能覆盖停机？ |
| 持久化 | ticket_api/repository.py、tests/test_repository.py | python -m unittest discover -s tests -p test_repository.py -v | 哪三份记录必须同一事务提交？ |
| HTTP | ticket_api/app.py、ticket_api/__main__.py、tests/test_api.py | python -m unittest discover -s tests -v | 422/404/409各表示什么？ |
| 实际请求 | examples/、tools/demo_client.py | 启动服务，再用第二终端调用 | 重复创建和重新读取当前版本有何区别？ |
| 独立进程 | tools/smoke.py | python tools/smoke.py --output evidence/http-smoke.json | 重启后检查的是旧响应还是当前记录？ |
| 交付 | docs/acceptance.md、AUTHORSHIP.md、docs/contribution.md | 重跑检查并记录实际commit | 哪些部分是自己做的？哪些仍未实现？ |

表中的python均替换为当前项目的.\.venv\Scripts\python.exe。浏览器流程手册提供每一步完整命令和源文件内容；不用自己猜文件该放哪里。

## 3. 终端一启动服务

```powershell
.\.venv\Scripts\python.exe -m ticket_api --db runtime\tickets.sqlite3 --port 8000
```

保持此终端打开。浏览器访问http://127.0.0.1:8000/docs。若8000被占用，Ctrl+C停止这次启动，改--port 8001；后续请求地址也改8001，不要结束不认识的占用进程。

## 4. 终端二自己发送一次请求

在同一项目目录打开第二个PowerShell：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
$ticket = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/tickets -ContentType 'application/json' -Headers @{'Idempotency-Key'='manual-create-001'} -Body (Get-Content -Raw examples\create.json)
$ticket | ConvertTo-Json -Depth 6
```

应得到priority=high、priority_reason=affected_threshold、version=1和真实id。相同key和相同请求再POST会重放创建时响应，不增加工单。只改affected后复用相同key应为409，不能把这个错误当作服务坏了。

读取最新版本后再改状态：

```powershell
$current = Invoke-RestMethod ('http://127.0.0.1:8000/tickets/' + $ticket.id)
$change = @{expected_version=$current.version; changes=@{status='in_progress'}} | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Patch -Uri ('http://127.0.0.1:8000/tickets/' + $ticket.id) -ContentType 'application/json' -Body $change
Invoke-RestMethod ('http://127.0.0.1:8000/tickets/' + $ticket.id + '/audit') | ConvertTo-Json -Depth 8
```

重复原PATCH会因旧expected_version返回409；先GET比较差异再决定修改，不要盲目加版本。已是in_progress再改成同值也会no_change，而不是产生无意义版本。

还可以用提供的合成演示客户端，它会先读取当前版本，允许重复运行：

```powershell
.\.venv\Scripts\python.exe tools\demo_client.py --base-url http://127.0.0.1:8000 --output evidence\manual-demo.json
```

## 5. 主动看失败，并核对没有半条记录

把examples/invalid.json发给POST，它用true冒充人数。应返回422；工单列表不应多一条。用两个终端读取同一个version，再先后提交不同修改：第一条成功，第二条409。审计只应增加成功修改的事件。自动测试还会故意让审计写入失败，确认工单和重放回执一同回滚。

## 6. 运行真实HTTP与重启检查

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tools\smoke.py --output evidence\http-smoke.json
```

smoke会另启临时端口和临时数据库，不碰你的runtime/tickets.sqlite3；做10个检查，停止服务后用同一临时数据库重新启动，再核对当前记录和原始重放回执。通过后报告status=passed、actual_http=true。失败返回非零，并将同一路径报告改为status=failed，避免把旧通过结果误认成本次结果；启动失败会显示进程日志。它证明本次工程行为，不证明你理解了事务；读每个observed字段并解释。

## 7. 交付前做独立变更

按docs/independent-change.md增加“重复工单合并”，答案未提供。先写会失败的测试，再实现一次事务同时校验两个版本、修改两条记录并写两边审计。保留旧行为。完成后填写docs/contribution.md，记录自己实际做过的文件和决定。

把交付标准逐项走完：从新目录安装、测试、HTTP、重启、检查Git差异和敏感文件、标明依赖/数据来源/提供者代码、用英文README交接，再上传GitHub。GitHub仓库链接和CI状态应从实际运行结果填写，不预先承诺绿色通过。

## 常见恢复

- ModuleNotFoundError：确认当前目录、.venv解释器和requirements安装结果，别直接复制系统site-packages。
- 422：对照合同检查字段、类型和未知键；不是所有非200都是故障。
- 409：区分idempotency_conflict、version_conflict、no_change或transition_conflict；先读当前数据。
- 503：保留数据库，检查本机文件权限/锁与服务状态；不要自动重试写入直到猜中结果。
- 中断：重新启动同一个数据库，先GET与audit核对，再决定是否重复请求；创建重试要保持原key和原请求。
- TestClient弃用提醒：锁定环境仍使用httpx0.28.1；提醒不等于测试失败。升级客户端和依赖时单独改锁文件并重跑，不能隐藏失败。实际TCP smoke独立于TestClient。

## 平台与范围

本轮开发检查是在Linux/Python3.12完成。Windows命令按PowerShell写出，尚不冒称Windows实机跑过。这个本地项目不包含身份认证、对象授权、真实PostgreSQL、分布式容量争抢、云部署或生产性能保证。
