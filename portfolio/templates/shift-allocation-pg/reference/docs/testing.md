# 验证方法和失败定位 / Verification

## 三层证据不要混用

1. Pydantic合同测试：严格输入、不接受客户端身份、非法键。它们不访问数据库，不能证明SQL事务。
2. PostgreSQL集成测试：真实schema、约束、连接、SQL状态和错误回滚，不mock数据库返回值。不论本机是否配置PG，都不会skip成通过。
3. 真TCP烟雾测试：启动自己的uvicorn子进程，真实httpx网络请求，独立SQL核验，再停止/重启自己的API。不用TestClient替代网络证据，也不杀其他服务。

项目解释器 `-m unittest discover -s tests -v` 运行25测试。数据库不可达是错误；`tools/check_environment.py`退出2标记环境阻塞。`tools/verify.py`先做环境检查，随后依次运行单测、错误竞争、完整smoke，每条命令最长150秒。有限超时非通过；不要把一次错误前留下的旧报告截图当这次结果。

## 按问题运行

| 想观察什么 | 项目解释器之后的命令 | 生成证据 |
|---|---|---|
| 严格版本/身份字段 | -m unittest tests.test_contract -v | 终端测试结果 |
| 持久化/重启 | tools/smoke.py --scenario persistence --output evidence/persistence.json | HTTP、SQL、重启 |
| 第二张表失败 | tools/smoke.py --scenario rollback --output evidence/rollback.json | 两表before/after |
| 当前权限/旧事件 | tools/smoke.py --scenario authorization --output evidence/authorization.json | token、对象、撤权拒绝 |
| 取消/恢复/版本 | tools/smoke.py --scenario lifecycle --output evidence/lifecycle.json | ID与版本变化 |
| 错误无锁竞争 | tools/unsafe_race.py | expected_failure_reproduced，active2/cap1 |
| 正确锁协议 | tools/smoke.py --scenario concurrency --output evidence/concurrency.json | 两请求真实进入门闩和最终SQL |
| 全部 | tools/verify.py | verification.json + http-smoke.json + unsafe-race.json |

smoke每次新建自己的随机测试schema，先做持久化基线，再做所选场景。终端命令中的项目解释器在PowerShell是`.\.venv\Scripts\python.exe`，Bash是`.venv/bin/python`。

## 并发证据如何读

`overlap`记录每个HTTP调用起止、服务器两次进入同步点的单调时间和“两个都进入后才释放”。服务器同步点在行锁前，并有最大等待；不能把两个顺序请求冒充竞争。每个请求使用独立psycopg连接。

不同事件/不同员工竞争最后容量，结果应201和409；同事件同载荷并发，两者201且响应完全一致，但SQL只有一分配一收据；恢复与新建竞争则可能200+409或409+201，赢家不确定而最终active必须恰好1。只要检查不变量，不把固定线程赢家写死。

`unsafe-race.json`的预期结果名称为`expected_failure_reproduced`，它证明错误算法确实会超限；不要写成业务API通过。正确API报告应`passed`。完整smoke检查数可随恢复赢家多一条稳定ID断言而为36或37；关注每条命名断言和最终容量，而不是把某个计数当性能指标。

## 丢响应模拟的边界

工具实际完成一次HTTP创建，但调用方主动丢弃收到的应用响应，随后用原event重试并变更X-Request-ID。它证明丢失应用确认后的恢复合同；没有搭建网络代理切断TCP，因此不声称已经验证操作系统级半包、连接重置或所有故障时序。

## 日志与清理

报告先写running，失败时改failed/environment_blocked并退出非零。SQL快照仅保存合成业务字段，不包含token_hash/令牌/DSN。runtime服务器日志只供本机排错。源码不输出私密连接信息。自动schema清理仅接受careergym_shift_test_前缀，测试名含随机UUID且只删自己刚建的schema；demo schema保留。

若进程被机器强杀，finally可能无法运行；从本次runtime目录名与日志确认残留测试schema归属，管理员只删除确认的那一个，绝不能DROP DATABASE或按通配符清空所有schema。连接泄漏检查查看同application_name的活动连接数量；在独立验证库运行，避免并行外部任务造成误判。
