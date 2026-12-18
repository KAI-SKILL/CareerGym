# 交付标准与验收过程 / Delivery standard

先解释业务合同，再跑命令，再核对持久化和失败证据，最后准备仓库。不能用文件存在代替功能通过，也不能把“课程提供实现”改写成“我独立完成”。

| 交付关口 | 必须看见 | 失败时处理 |
|---|---|---|
| 项目构建 | 解压→create→逐阶段apply→独立venv→PG17连接 | 缺文件补阶段；缺PG记环境阻塞 |
| 模型与身份 | 需求/容量分开，稳定assignment和复合事件键，当前server principal | 客户端身份字段不能继续信任 |
| 原子提交 | 两表SQL成功快照、真实故障前后完全一致 | 缩小事务定位，不清库掩盖 |
| 重试与权限 | 同键相同重放、异内容409、外对象404、撤权先拒绝 | 任何缓存路径也必须授权 |
| 并发 | 真实两请求同步证据、不同event只一成功、same-event单收据、restore不超容 | 不用顺序请求替代；记录锁等待 |
| 持久化 | owned API stop/start后同ID可读，连接释放 | 不把重建数据库当重启API |
| 个人贡献 | 独立调岗的实际diff、失败→修复、迁移/并发证据 | 未做就保持NOT STARTED |
| 发布准备 | 无秘密/环境/运行目录，README能从新目录运行 | 用publish-check并检查实际git diff |
| GitHub | 实际远端URL、实际commit、实际CI页面 | 未上传或CI失败如实记录 |

## 本机验收命令

工作目录仍是`my_projects/shift-allocation-pg`。PowerShell：

```powershell
.\.venv\Scripts\python.exe tools\verify.py
py -3 ..\..\tools\portfolio.py verify --project . --python .\.venv\Scripts\python.exe
py -3 ..\..\tools\portfolio.py publish-check --project .
py -3 ..\..\tools\portfolio.py export --project . --dest ..\..\github_projects\shift-allocation-pg
```

Bash：

```bash
.venv/bin/python tools/verify.py
python3 ../../tools/portfolio.py verify --project . --python .venv/bin/python
python3 ../../tools/portfolio.py publish-check --project .
python3 ../../tools/portfolio.py export --project . --dest ../../github_projects/shift-allocation-pg
```

首次验证后如果修改源代码，旧源摘要证据失效；修改完成再验证，不仅重复打开旧报告。共享工具的发布检查与真正GitHub上传是不同动作。导出保留schema.sql、源码、测试、文档、CI；不导出runtime/token、数据库、.venv、.env、日志、内部学习状态。包含一份安全验证摘要并不把运行过程变成独立贡献。

不要在证据中包含真实组织、员工、客户或公司数据库。所有快照均为合成样例。人工演示时只展示响应业务字段，别打开token文件或显示PGPASSWORD。

## 接手者应能回答

为什么需要锁一个存在的shift父行？为什么SQL唯一键不能单独保护总人数？为什么第二写失败能回滚第一写？为什么重放要再次授权？为什么request_id与event_id不同？为什么取消恢复不能换assignment_id？为什么需求0并不等于容量0？对每个问题指向本项目具体代码和实际证据，不只背定义。
