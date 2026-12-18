# 完整环境、构建和本机运行 / Setup

所有项目命令的工作目录是 `my_projects/shift-allocation-pg`（或单独导出的项目根）。初始创建与进入目录见 README.zh-CN 和手册01。先按阶段 apply 所需文件；完整参考仓库可以直接运行。

## 1. Python 环境

PowerShell：

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Bash：

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

使用 Python3.11+；不要混用系统 Python、Anaconda 和项目解释器。无需激活环境，也无需修改 PowerShell 执行策略。安装失败记录错误和版本，不随意删除依赖约束。

## 2. PostgreSQL17 与独立合成数据库

从 PostgreSQL 官方平台安装页安装/使用现有 **17** 系列。不要重装覆盖已有数据目录。本项目不会自动安装或启动系统服务，也不会拿生产库当练习库。确认服务在本机运行，记下端口（默认5432）。检查 `psql --version`；Windows 如果 psql 不在 PATH，用你实际安装目录中的 `psql.exe` 完整路径，例如 `& "C:\Program Files\PostgreSQL\17\bin\psql.exe" --version`，路径不对就按实际目录改。

以自己的本机数据库管理员连接：

```text
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

在 **psql 提示符**逐行运行，下列不是 Python 或 PowerShell 命令：

```sql
CREATE ROLE careergym_shift LOGIN;
\password careergym_shift
CREATE DATABASE careergym_shift OWNER careergym_shift;
\q
```

`\password` 提示时输入自行设置的随机密码；不要写入 SQL 文件、终端历史、截图或 README。若 role/database 已存在，不要 DROP；检查是否是你专用的练习库，或使用新的名称。不要授予 SUPERUSER。项目需要在这个专用库中 CREATE SCHEMA 与管理自己的表。

## 3. 私密连接配置

推荐使用 PostgreSQL 密码文件：Windows 为 `%APPDATA%\postgresql\pgpass.conf`，POSIX 为 `~/.pgpass`（Unix 权限0600）。按官方格式填 `127.0.0.1:5432:careergym_shift:careergym_shift:自己的密码`；文件在项目外且不能提交。冒号和反斜杠按官方规则转义。也可用自定义 `PGPASSFILE` 指向项目外私密文件。

如果只做一次会话，也可安全输入到当前进程环境，别把密码明文拼进命令。PowerShell：

```powershell
$credential = Get-Credential -UserName "careergym_shift" -Message "Local synthetic PostgreSQL password"
$env:PGPASSWORD = $credential.GetNetworkCredential().Password
$env:B8_PG_DSN = "host=127.0.0.1 port=5432 dbname=careergym_shift user=careergym_shift"
$env:B8_PG_SCHEMA = "careergym_shift_demo"
.\.venv\Scripts\python.exe tools\check_environment.py
```

Bash（`read -s` 使用 Bash）：

```bash
read -r -s -p 'Local synthetic PostgreSQL password: ' PGPASSWORD
export PGPASSWORD
export B8_PG_DSN='host=127.0.0.1 port=5432 dbname=careergym_shift user=careergym_shift'
export B8_PG_SCHEMA='careergym_shift_demo'
.venv/bin/python tools/check_environment.py
```

采用密码文件时跳过输入密码两行，直接设置 B8_PG_DSN/B8_PG_SCHEMA。检查成功只输出 Python/服务器版本，不输出连接口令。连接不上为 `environment_blocked` 退出2；这时继续修环境，不能说数据库测试通过。新终端需要重新配置连接环境；密码文件无需再次输入。

## 4. 建一个新的 schema 和本地身份

PowerShell `.\.venv\Scripts\python.exe tools\init_demo.py`；Bash `.venv/bin/python tools/init_demo.py`。

初始化只接受 `careergym_shift_` 前缀的新 schema，已有同名 schema 会失败而不覆盖。成功写入两组织/三门店的合成数据以及七个主体；token 随机生成，服务器只保存 SHA256 散列。客户端私密 token 文件在 `runtime/demo_tokens.json`，POSIX 创建权限0600。Windows 检查文件所在用户目录 ACL，不要放共享目录。token 八小时过期，过期后应建新的练习 schema/私密身份，或由你明确的本机管理员操作更新演示身份；API 不提供“延长所有令牌”后门。

不要把“重复初始化失败”处理成清空整个数据库。保留旧练习时新建独立项目目录并用新的 schema 名；自动测试自行创建随机测试 schema，不依赖 demo 初始化。

## 5. 启动、请求、重启

终端A项目根：PowerShell `.\.venv\Scripts\python.exe tools\serve.py --port 8767`；Bash `.venv/bin/python tools/serve.py --port 8767`。此命令持续运行，按 Ctrl+C 停止自己的进程。监听地址固定127.0.0.1，访问 `http://127.0.0.1:8767/docs` 阅读合同。

终端B同一项目根：

```powershell
.\.venv\Scripts\python.exe tools\demo_request.py create --event-id manual-1
.\.venv\Scripts\python.exe tools\demo_request.py create --event-id manual-1
```

Bash 将前缀替换成 `.venv/bin/python tools/demo_request.py`。两次应得到相同 assignment_id。复制响应中真实ID替换下列 `YOUR_ASSIGNMENT_ID`：

```text
python tools/demo_request.py read --assignment-id YOUR_ASSIGNMENT_ID
python tools/demo_request.py cancel --assignment-id YOUR_ASSIGNMENT_ID --event-id manual-cancel-1 --version 1
python tools/demo_request.py restore --assignment-id YOUR_ASSIGNMENT_ID --event-id manual-restore-1 --version 2
```

这里 `python` 是项目解释器的简写，实际操作继续使用完整 `.venv` 路径。停止终端A自己的API，再启动并 read，ID/状态/版本应不变；不要把数据库进程重建或清空当成API重启。

## 6. 自动验证与结束

项目解释器执行 `tools/verify.py`，它会自动启动/停止自己的 HTTP 子进程，无需手动启动 API。所有子进程继承 B8_PG_DSN 和私密 PG 环境。结束后移除当前会话口令：PowerShell `Remove-Item Env:PGPASSWORD`；Bash `unset PGPASSWORD`。不要显示它的值。保留自己的业务 demo schema 以便复查；自动测试只删它自己新建的 `careergym_shift_test_*`。

若错误为模块缺失，用项目解释器重装 requirements；连接拒绝则检查服务/端口；认证失败检查用户/私密密码；17主版本不符则配置正确服务；schema已存在则不要覆盖；503锁等待则用原事件键按合同重试，不能换键重复创建。
