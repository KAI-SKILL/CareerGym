# 数据合同 v1：实际班次与规划严格分开

所有数据均为固定合成数据，无真实员工、雇主、薪资或客户。此项目是软件质量练习，不是实际劳动合规或薪酬系统。

## 实际记录

CSV 必需且不重复的列：`shift_id,employee_id,site_id,minutes,status`；允许可选 `notes`。UTF-8 与 UTF-8 BOM 均可，使用标准 CSV 解析器，支持引号内逗号与换行。未知新列先报文件错误，不能默默丢弃；增加 notes 不改变业务清洗函数。文件空是 EMPTY_FILE；只有表头是合法空批次。缺文件/无效编码/损坏引号是 READ_ERROR，缺列是 MISSING_COLUMNS。失败不产生业务报告。

内存函数 `build_report(rows)` 的每行是字典。标识符必须是非空字符串，空白标识符拒绝；不偷偷修剪或改变标识符。`minutes` 必须是 **type(value) is int** 且 0..1440；bool、float、字符串都拒绝。CSV 适配层只把十进制数字字符串变成整数，`60.0/-1/ 60` 不做容错。一天上限是本合成合同，不推断实际劳动限制。`status` 仅 `completed/cancelled`，严格区分大小写，空/未知/前后空格拒绝。取消记录仍须合法，保留原分钟做审计，但计入已发生工时的只有 completed。没有薪资或成本推断。

处置顺序：标识符 → 分钟 → 状态 → notes 类型 → 有效记录去重。一条记录只报第一个代码。`shift_id` 是记录唯一键；同员工不同班次可重复。同号先非法后合法，后者必须接受；两个合法同号，第一条有效记录获胜。accepted 按输入中首次有效出现排序；rejected 的顺序不是合同，验收比内容多重集和数量，不丢重复拒绝。取消合法记录也占同号唯一键。

空物理行作为一条逻辑记录进入校验并拒绝；不能悄悄从计数中消失。逻辑 record 从表头后第一个CSV记录开始为1，含空记录。`source.physical_start/end` 是1起始的物理文本行，含表头：示例第2条逻辑记录占第3–4物理行。CSV换行字段不应把业务记录编号拆成两条。内存入口不伪造文件行号；source是CSV来源元数据，业务汇总相同。

报告只有三大部分 accepted/rejected/summary。summary 字段：accepted_count, rejected_count, completed_count, cancelled_count, worked_minutes。accepted_count+rejected_count=逻辑输入记录数；completed_count+cancelled_count=accepted_count。核心不读文件/数据库/键盘、不改输入、不跨调用保留可变状态。中文界面文字由 presentation 生成，机器错误代码留在 domain；CSV和内存调用同一核心。

## CLI 与文件安全

`python -m shift_quality --input <csv> --output <json> [--overwrite]`。成功0，参数/文件/输出错误2；行拒绝仍是成功生成质量报告0。stdout仅完整业务JSON，stderr是诊断。输入输出相同、符号链接解析为相同或已有硬链接同文件均拒绝，即使显式覆盖也不破坏输入。

先写同目录临时文件并 flush/fsync，再发布完整JSON。默认使用硬链接 create-if-absent 防止覆盖竞态；显式 --overwrite 使用 os.replace。没有支持硬链接的文件系统会安全失败，不能降级成先检查再覆盖。不保证所有网络文件系统语义或断电后的目录持久性；本机Windows/Linux矩阵须实际运行后才能宣称通过。失败清理自身临时文件，不删除别人的输出。

## 独立规划合同

`requirements` 为 shift_id→{required_headcount,capacity}；二者为真正非负整数且需求<=容量。`assignments` 含稳定 assignment_id、shift_id、employee_id、status active/cancelled。assignment_id唯一；同员工同班次唯一（包括取消状态），恢复修改原记录而非新建ID。

`summarize_plan` 对合法结构快照计有效active人数，取消单列审计；缺岗=max(需求-active,0)，超需求=max(active-需求,0)，超容量=max(active-capacity,0)。超需求可行；超容量快照标记feasible=false，仍展示真实错误，不能隐藏超额记录。`change_status` 是写入门：返回新快照、保留原身份、不改变输入，禁止任何产生超容量的变更。没有跨次隐含状态。

规划分配既不是已完成班次，也不自动写入已发生工时/成本。每天最大工时、时间区间重叠/跨日、时区/DST不在现有minutes模型内，必须先扩展日期与时间合同再做独立转移练习。
