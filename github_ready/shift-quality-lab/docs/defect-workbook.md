# 缺陷工作单：在最小层修复

你得到的是故意错误的临时副本与真实失败日志。主reference不会被mutation工具改写。运行失败是本步骤的预期；它仍须是进程退出1的实际断言失败，不可打印“失败”后返回0。

1. 先运行 `tools/basic_assertions.py`，记录0。再运行 `tools/run_mutant.py early-dedup --basic`，记录1、assert失败行和runtime副本路径。反例只有两行：先MINUTES非法、后同ID合法。画出seen何时增加，解释为什么验证必须先于去重。读取 `tools/run_mutant.py` 的明确替换片段，把临时副本中新增的提前seen代码改回；重跑副本的basic脚本直到0。保留自己修改前后diff，而非改断言去适应坏结果。
2. `tools/run_mutant.py empty-status` 实际运行 `tests/test_domain.py::test_empty_status_is_rejected`。观察坏结果accepted非空，预期是STATUS。调用关系：CLI → parser → report.build_report → domain.clean_records → validation_code。根因在domain把空串改成completed；删除该默认值逻辑即为最小修复，不改CSV/JSON/界面。修好临时副本后重跑该节点和全部Q009反例；把补丁、红绿退出码、受影响边界写进自己的记录。
3. `tools/run_mutant.py cross-call`：第一次S1正常，第二次同输入被DUPLICATE_SHIFT拒绝。定位模块级 `_SHARED_SEEN` 的对象生命周期；应每次调用创建新的set。不是笼统“缓存问题”。比较单调用测试为何漏检；证明修复也不改输入。逐步把20行→10行→2次单行调用缩小，不靠换ID掩盖状态污染。
4. `tools/run_mutant.py shortage-boundary`：需求=1、active=1应缺岗0，坏公式多加1。先手算，再看失败，修公式一处，保留六类规划测试和旧实际工时测试。

修改工具生成的副本可以安全实验；下一次mutant命令会创建新uuid目录，不复用失败产物。把要交付的最小补丁说明写进 `docs/MY_CONTRIBUTIONS.md`，参考代码恢复后仍不等于你已独立完成。学习者缺陷工单至少有：触发输入、固定命令、真实stdout/stderr/退出码、独立预期、调用定位、根因、最小diff、回归范围、仍未覆盖的情形。
