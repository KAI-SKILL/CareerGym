# 班次分配 PostgreSQL 实操项目

目标不是只背“事务、幂等、鉴权”这些词，而是亲自观察：HTTP 成功后 SQL 读到同一分配、API 重启后身份不变、第二张表写入失败时第一张表也回滚、两位经理同时抢最后一名额时只有一项成功。

项目使用真实 PostgreSQL 17、psycopg 3、FastAPI。样例全部是合成组织、门店、员工和班次。服务仅监听 127.0.0.1。没有 PostgreSQL 就明确阻塞；不会用 SQLite 或跳过测试代替完成。

## 从解压到自己的项目

在 CareerGym 解压根目录开始。PowerShell：

```powershell
py -3 tools\portfolio.py create shift-allocation-pg --dest my_projects/shift-allocation-pg
Set-Location .\my_projects\shift-allocation-pg
py -3 ..\..\tools\portfolio.py apply --project . --phase 01-intake --replace-with-backup
```

Bash：

```bash
python3 tools/portfolio.py create shift-allocation-pg --dest my_projects/shift-allocation-pg
cd my_projects/shift-allocation-pg
python3 ../../tools/portfolio.py apply --project . --phase 01-intake --replace-with-backup
```

create 给出的是会报 `NotImplementedError` 的未完成骨架。apply 复制的是提供者参考材料；若要覆盖自己改过的文件，先检查差异，再使用 `--replace-with-backup`，旧稿在 `.careergym/backups`。这不是学习通过按钮。按照 16 阶段手册逐步执行，不要一开始就把所有代码复制完并声称独立实现。

## 完整路径与交付

1. 理解需求、成功/失败对照，保留预测。
2. 建独立 Python 环境、安装固定依赖，配置自己的 PG17 合成库。
3. 建新 schema，核对需求量与硬容量区别、业务键与事件键区别。
4. 严格验证输入，生成本地随机身份，理解服务端归属解析。
5. 实现分配+收据的事务，暴露本机 HTTP。
6. 用独立 SQL、服务重启、第二写失败、越权与撤权重放取证。
7. 复现错误无锁并发，再测真实重叠的抢名额/同事件重试/恢复竞争。
8. 独立完成跨班次原子调岗，无完整答案；补自己的失败测试和设计记录。
9. 运行交付检查，导出纯源码，上传自己的 GitHub，实际检查 CI 和 README。

[环境逐步命令](docs/setup.md)含数据库角色、密码输入、Windows/Bash、初始化与启动；[API合同](docs/api-contract.md)含状态码和权限；[测试说明](docs/testing.md)解释为什么这些证据能证明事务和并发；[交付标准](docs/delivery.md)含验收矩阵。

## 必须保留的区别

- `required_headcount` 是需求，`capacity` 是最大有效人数，二者不能混为一谈。
- `assignment_id` 是稳定业务身份，取消再恢复不换 ID；`event_id` 是一次业务操作的重试键，来源由服务端身份绑定。
- 重放原响应是历史结果，不是当前分配状态；读取当前状态要 GET。
- 合同验证完成、课程代码由提供者完成、你独立贡献完成，是三件不同的事。`MY_CONTRIBUTIONS.md` 默认未开始。
- 本地随机 token 映射是教学认证。它不等于生产 OAuth/SSO，也没有公开部署或真实客户证明。

## 复现与证据

完整参考复制后执行项目解释器 `tools/verify.py`。它会检查 PG17、运行 25 个合同/PG 测试、复现错误竞争并运行真实 TCP 检查，报告在 `evidence/verification.json`、`evidence/http-smoke.json`、`evidence/unsafe-race.json`。不同竞争赢家可能不同；最终容量、唯一事件、身份和回滚不变量必须一致。

只把本次实际输出写入贡献记录，不能把随课程附带的作者开发证据记成自己的执行结果。Linux 开发检查不等于 Windows 实测；CI 文件存在不等于 GitHub CI 已通过。源码、文档、测试可上传，令牌、密码、虚拟环境、数据库和运行目录不可上传。
