# 一页交接与英文演示提纲

目的：对固定合成实际班次做质量报告，并独立测试规划缺岗/容量边界。需要Python3.11+、pytest9.2.0和本地Git；离线业务不需要真实数据库、API密钥或云服务。命令从项目根执行，见README的两个平台版本。输入fixtures/shifts.csv，输出artifacts/report.json，stdout业务JSON、stderr诊断、0成功/2文件或参数失败。已有输出须显式--overwrite，绝不覆盖输入。

提供者样例的可手算基准：9逻辑记录，接受5、拒绝4，完成4/取消1，135完成分钟。你自己的运行结果必须引用当前JSON、命令、退出码与时间；此段不是替你填写已经运行的事实。六类planning样例独立，超容量快照feasible=false；任何planning active不会自动形成已发生工时。

交付前检查：手算与JSON对账；固定CSV哈希不变；basic断言与完整pytest通过；四种已知错误真正退出1且每次一个目标断言失败；每个测试单独、整套、反序一致；控制失败后的tmp_path干净；本地Git假值红红绿；独立改动经人工评审；SOURCE/AUTHORSHIP/贡献记录清楚；禁止声称未执行的远端CI或生产效果。

一分钟英文提纲（由你用真实结果填空并演示，未提供虚构口述）：

- 0–10s: “This is a guided synthetic shift-quality project. I independently changed [exact files/behavior].”
- 10–25s: Run the CLI; explain your observed accepted/rejected counts and completed minutes.
- 25–40s: Show one real red/green failure log and explain its smallest root cause.
- 40–50s: Explain demand versus capacity and why planned assignments do not become worked hours.
- 50–60s: State one real limitation, one untested platform, and what you would test next.

未覆盖例：实际时区/DST、工资计算、真实数据库迁移、HTTP适配、网络文件系统保证、生产规模。截图/日志须是真实操作。README复跑指令可以在别的目录设置PYTHONPATH或使用项目绝对路径，不能靠修改源码硬编码个人路径。
