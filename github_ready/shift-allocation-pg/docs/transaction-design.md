# 事务与并发设计记录 / Transaction design

一个HTTP业务操作使用一条独立psycopg连接，在连接context内结束事务并关闭连接。异常向context外传播触发回滚；返回响应发生在成功退出context提交之后。直接返回一个Python字典并不自动证明数据库提交，因此smoke还用独立连接读表。

写入顺序：可信身份与对象授权 → 同步测试点（仅测试进程启用）→ `SELECT ... FOR UPDATE OF s`锁shift行 → 再次认证/授权 → 复合事件advisory事务锁 → 查已有收据/比较主体和载荷 → 检查分配、版本、容量 → 写assignment → 写event_receipt → commit。事件锁使用PostgreSQL hashtextextended；散列碰撞只会增加串行等待，不把不同事件数据合并，因为真实主键仍是完整复合键。

为什么不能只查count后插入？READ COMMITTED的两个连接可以都看到active0/capacity1，随后各自插入一个合法但不同employee，唯一键也不能阻止总人数超限。`tools/unsafe_race.py`用Barrier迫使两条独立连接都先读到余量1，证明最后active2。它只在新建临时schema中故意绕过service锁协议，不能作为可用业务实现。

为什么锁shift？即使当前没有任何assignment，也存在可锁的父行。所有会改变active人数的create/cancel/restore使用这把相同锁，后来的事务取得锁后重新count，看到前一事务的提交结果。只锁现有assignment行无法保护空集合；只修create会让restore超限。

需求量与容量分开：排班目标可能需要1人但允许2人。把required_headcount当容量会拒绝合法第二人；把容量当需求又会误算缺岗。本项目只提供分配合同，不提供完整优化求解或缺岗报表。

第二写故障注入不是mock返回值。测试子进程配置B8_TEST_FAULT_EVENT，对匹配事件真实执行 `response=NULL` 的event_receipts INSERT，触发PG NOT NULL约束。随后独立SQL对照assignment与receipt两表：创建故障没有新增；取消故障恢复原state/version。HTTP body/header没有开启故障开关的字段，默认服务不启用。独立审计也可在自有测试schema增加失败trigger证明同样边界。

锁等待上限3秒，单语句8秒，idle-in-transaction12秒，连接5秒，HTTP请求12秒；测试门闩最多5秒并在实际锁前等待。超时回滚后返回503，不把“没看到结果”猜成成功；客户端可用原event重试。事务里没有外部网络调用。多资源操作可能需要统一锁序，但本基线只有单shift写；独立原子调岗任务要求学习者解决多行锁和双资源授权。

数据库约束保证非空、复合外键、状态枚举、版本正值、assignment唯一和事件唯一；跨行active总数由应用锁协议保证。数据库owner直接SQL或新建绕过锁的写接口仍可破坏容量，这正是unsafe lab的边界。此材料没有声称以数据库CHECK就能保证所有任意SQL写入的跨行容量，也没有提供生产最小权限拆分。
