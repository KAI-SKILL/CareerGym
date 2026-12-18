# 技能训练指南

先想清楚你想完成什么，再选一个项目。运行前写下预期结果，完成后用新的输入验证自己的判断。

从零开始时，可以先在工作台练习 Python、SQL 和 Git。已经能独立运行脚本时，可以直接挑一个项目。

## 用测试定位错误

**准备**　Python 基础

**练习**　手算一组排班记录的有效工时，写出断言，再用故意出错的版本检查测试能否发现问题。

**验收**　保留一条先失败、修复后通过的测试，解释重复记录为什么只计一次。

[查看 16 个步骤](../portfolio/templates/shift-quality-lab/handbook.json) · [阅读参考实现](../github_ready/shift-quality-lab/README.md)

## 从原始订单生成报表

**准备**　Python 与基础 SQL

**练习**　把客户和订单 CSV 导入 SQLite，隔离无效行，按订单的最新状态汇总已付款金额。

**验收**　首次导入应得到 23,500 分。重复导入同一批次，核对金额没有翻倍，再用修正数据核对 21,400 分。

[查看 12 个步骤](../portfolio/templates/ops-data-pipeline/handbook.json) · [阅读参考实现](../github_ready/ops-data-pipeline/README.md)

## 开发能保存工单的接口

**准备**　Python、SQL 与 HTTP

**练习**　创建工单，记录编号，重启服务后按编号读取，再尝试查询一个不存在的编号。

**验收**　对照两次成功响应中的工单字段，记录找不到工单时的 HTTP 状态码。

[查看 14 个步骤](../portfolio/templates/support-ticket-api/handbook.json) · [阅读参考实现](../github_ready/support-ticket-api/README.md)

## 让并发操作保持一致

**准备**　熟悉接口与事务，准备独立的测试数据库

**练习**　模拟两个请求同时争抢最后一个名额，检查分配记录与事件是否一起写入。

**验收**　核对只有一个请求成功，失败请求没有留下多余记录。

[查看 16 个步骤](../portfolio/templates/shift-allocation-pg/handbook.json) · [阅读参考实现](../github_ready/shift-allocation-pg/README.md)

## 评估一个预测模型

**准备**　Python 表格处理与分类基础

**练习**　按时间切分配送数据，只使用下单时可见的特征。用验证集选择阈值，再与基线模型比较。

**验收**　解释一个漏判样本，检查重载后的预测是否一致，并说明为什么不能用测试集调阈值。

[查看 12 个步骤](../portfolio/templates/delivery-risk-ml/handbook.json) · [阅读参考实现](../github_ready/delivery-risk-ml/README.md)

## 把排班规则写成约束

**准备**　Python、规则表达与测试

**练习**　把人员可用时间和覆盖要求写成约束，在小样本上比较贪心、枚举和求解器给出的方案。

**验收**　独立检查每条硬约束，比较可行方案的成本，并解释一组无法完成排班的输入。

[查看 15 个步骤](../portfolio/templates/roster-optimizer/handbook.json) · [阅读参考实现](../github_ready/roster-optimizer/README.md)
