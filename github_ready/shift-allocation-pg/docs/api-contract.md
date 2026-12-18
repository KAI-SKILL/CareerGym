# HTTP、身份与状态合同 / API contract

服务 `http://127.0.0.1:8767`。所有业务请求使用 `Authorization: Bearer <local-random-token>`。不要把示例占位符当真实token。`X-Owner-ID`、`X-Tenant-ID`、`X-Request-ID` 不建立身份、权限或业务幂等键；当前API不把请求ID实现为审计日志系统。

## 路由与字段

| Method / path | Body | 成功 | 关键拒绝 |
|---|---|---|---|
| GET /health | 无 | 200，PG连接正常 | PG不可用503/启动失败 |
| POST /assignments | shift_id, employee_id, event_id; 可选site_id | 201，首次或同事件原响应 | 已存在分配/容量/事件冲突409 |
| GET /assignments/{id} | 无 | 200当前状态 | 无权或不存在404 |
| POST /assignments/{id}/cancel | event_id, expected_version | 200，取消或同状态no-op | 过期版本/事件冲突409 |
| POST /assignments/{id}/restore | event_id, expected_version | 200，恢复或同状态no-op | 版本/容量/事件冲突409 |

ID字段是1–80字符的ASCII字母、数字、下划线或连字符；额外body字段拒绝422。`expected_version`严格正整数，不接受true、1.0、"1"。缺少/失效/过期身份401；已有合法员工身份尝试写入本门店403；外组织或无门店权限对象404。422响应只给字段位置，不反射整个输入。

创建成功响应为 `assignment_id, shift_id, employee_id, site_id, state, version`。site_id始终来自已存储shift。客户端传site_id仅为兼容性断言：若与shift真实归属不符，409，即使两个site都真实存在。员工也必须属于该site。数据库组合外键提供第二层校验。

## 权限矩阵

| 主体 | 组织/门店 | 权限 | 来源由服务器绑定 |
|---|---|---|---|
| manager_a | org-a/site-a1 | 管理本店 | a-console |
| manager_a2 | org-a/site-a1 | 管理本店；不能重放另一主体事件结果 | a-console |
| importer_a | org-a/site-a1 | 管理本店 | a-import |
| manager_other_site | org-a/site-a2 | 仅另一门店 | a-other |
| manager_b | org-b/site-b1 | 仅组织B门店 | b-console |
| employee_a | org-a/site-a1 / employee-a1 | 只读自己的分配 | a-employee |
| employee_a2 | org-a/site-a1 / employee-a2 | 只读自己的分配 | a-employee-2 |

每次请求读取当前principals/有效期及principal_sites，不缓存永久授权。创建/变更先授权，再在shift锁内重新认证/授权，随后才查事件收据。读接口先从assignment关联数据库shift，再解析site。撤权后旧token和旧成功事件都不能继续绕过权限。并发中的撤权遵循数据库语句看到的当前提交状态；本例不声称撤权事务提交与所有已开始请求形成全局线性化屏障。

## 事件键与重放

底层唯一键是 `(source_system,event_id)`，其中source只能从服务端principal取得，客户端不能任选。事件收据还记录principal_id、operation和规范化载荷摘要。同授权主体、同operation、同键、相同规范化载荷才重放原JSON。另一主体即使同source、猜到键，也只得到409冲突，不返回缓存内容。另一组织无对象权限则更早404。不同source可用相同event_id而不合并；同source不同主体不能重复写同一事件。

载荷摘要包含可选site_id（省略等价于null）；显式正确site_id与省略仍视为不同请求载荷。同事件重放先做当前对象授权，**再**返回原响应。重放可能返回历史version/state，例如创建事件重放仍为active/version1，而当前分配已cancelled/version2；当前状态用GET读取。不同操作不能复用同一个事件键。request_id变化不改变幂等。

失败操作不保存收据：数据库错误、容量不足、版本冲突或未授权没有部分业务变化；修复条件后使用同一个事件可再次尝试。自动重试的调用方必须理解此规则，并使用有限退避；本例没有实现全自动重试队列。

## 状态与容量

业务唯一身份 `(shift_id,employee_id)` 和稳定assignment_id。取消只把active→cancelled、version+1；重送原取消事件返回原结果，不再释放名额。不同事件请求同状态且expected_version正确，记录一条no-op收据，version不增加。恢复cancelled→active先检查capacity，成功version+1且ID不变。

所有写入先锁shift再检查当前active数。要求 `0 <= required_headcount <= capacity`；active可超过需求量但不能超过capacity。取消也遵守相同锁序，以免与恢复/创建计数脱节。没有删除分配接口，不能删除旧记录后重新创建来“实现恢复”。
