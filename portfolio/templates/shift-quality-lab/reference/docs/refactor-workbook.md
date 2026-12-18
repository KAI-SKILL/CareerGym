# 保留行为的重构练习

`legacy/report_v0.py` 是冻结的before版本：一个长函数做CSV、校验、去重、SQLite内存SQL汇总；CLI紧接JSON发布。其存在是为了观察耦合，不是新增一套生产入口。`fixtures/expected_report.json` 的内容来自手算表，测试同时检查legacy和新实现，不能只比较两个可能一起出错的程序。

步骤：

1. 运行legacy输出并保存JSON、退出码和source哈希；分别记录空文件、缺列、输出冲突的失败语义。
2. 自己复制legacy到本地实验分支/目录，每次只移动一种职责。先抽CSV解析，跑 `tests/test_parser.py` 和 `tests/test_refactor.py`；再抽纯校验/去重，跑 `tests/test_domain.py`；最后抽汇总与发布，跑 `tests/test_cli.py`。每一步保留commit或diff及日志，不以一次最终大重写冒充逐步重构。
3. 新`parser.py`把CSV边界变成内存记录；`domain.py`无文件/SQL/UI；`report.py`纯汇总与发布；`presentation.py`同事实的中文展示；`cli.py`只处理参数和退出。函数有真实调用者，不为练习类语法创建多层空包装。
4. legacy的SQL只对已清洗记录做SUM/COUNT；新核心移除这个不必要的数据库依赖。`test_refactor`检查旧CLI参数、报告三部分、手算135分钟、已知错误码/退出码。此处**没有**交付生产数据库适配器、SQL事务迁移或完整Q020/Q037数据库工单；这些由其他数据库项目学习，不借用本测试通过认定掌握。
5. 用同一批内存记录调用build_report和中文presentation；把终端表格或中文展示改成JSON时，不能复制业务规则。CSV元数据与内存无文件行号差异属于来源信息，业务汇总必须相同。

阶段完成证据由你填写：每次拆分diff、跑过的合同测试、失败行为对照、为什么保留简单函数、哪个接口可替换。原要求的HTTP入口属于Q041之后的扩展：未来只在HTTP适配层映射状态码/展示语言，不能改离线核心；此材料不提供或宣称完成HTTP入口。
