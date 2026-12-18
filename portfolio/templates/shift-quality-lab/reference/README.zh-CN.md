# 排班数据质量、测试与调试实操项目

面向初级QA/测试自动化、Python开发、数据质量岗位。材料包括能运行的CLI、纯核心、真实pytest、4种可控错误、夹具隔离、旧CSV/SQLite长脚本与重构后合同对照、本地Git内容检查。所有记录合成，不是雇主项目。先读[署名](AUTHORSHIP.md)与[数据合同](docs/contract.md)，独立贡献请自己填写。

## 从完整导出的项目运行

PowerShell：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/basic_assertions.py
.\.venv\Scripts\python.exe -m shift_quality --input fixtures/shifts.csv --output artifacts/report.json
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/verify_project.py
```

Linux/macOS：

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python tools/basic_assertions.py
./.venv/bin/python -m shift_quality --input fixtures/shifts.csv --output artifacts/report.json
./.venv/bin/python -m pytest -q
./.venv/bin/python tools/verify_project.py
```

需要Python3.11+、本地Git；pytest固定9.2.0。第二次生成同名报告默认报错且保留旧字节，明确加`--overwrite`或换输出路径才可继续。输入不可被覆盖。stdout只有业务JSON，stderr是诊断；行拒绝属于成功生成报告0，文件/参数失败2。

样例手算9条逻辑记录=5接受+4拒绝；4完成、1取消，60+30+45+0=135完成分钟。CSV引号内换行不拆记录，空行仍入拒绝数。先校验再去重，非法同号不会占坑；同员工跨班次允许。取消记录保留而不计工时。规划required_headcount与capacity不同，active/cancelled不同，超需求允许而写入超容量拒绝；规划不计已发生工时或成本。

## 学习路径与证据

CareerGym的16阶段手册从解压根创建项目+cd开始。starter主程序真实抛TODO；阶段复制的是提供者参考代码。替换起始TODO需`--replace-with-backup`，不要覆盖自己的独立修改。先手算/基本assert，再pytest、故障复现、最小修复、第二次调用状态、规划边界、deepcopy/tmp_path、整套/单独/反序、逐步重构、Git边界、独立粒度变更、交接与验收。

故意错误命令见[缺陷工作单](docs/defect-workbook.md)：返回1才是真实红灯，不能把打印“失败”当验收。副本放runtime/mutants，主reference不改变；请自己修复副本、保留真实diff与红绿日志。完整verify实际运行每个用例单独、全套、反序和4个pytest错误版本；无测试、跳过、环境错误都不算通过。证据在artifacts/evidence，汇总在artifacts/verification。通过证明提供者实现的当前测试结果，不证明你已学会。

[独立任务](docs/independent-change.md)要求公司唯一完成员工与各站点指标，跨站点同人不能重复算公司人数；未提供答案。必须自己写先失败后成功的测试、实现、解释及review。简历只写你真实完成且能解释的部分，不写生产部署、商业收益、远端CI或独立全栈作者，除非有对应真实证据。

GitHub交付过程见英文README完整命令；在自己的账号先创建空仓库，把YOUR_ACCOUNT替换成实际账号，再review、commit、remote、push。没有账号授权/仓库URL时不能声称已经上传。当前CI仅配置Windows/Linux×3.11/3.12，远端运行后再把URL填进贡献记录。[一页交接与一分钟英文提纲](docs/handoff.md)要求引用真实结果，不能照念虚构完成情况。

## 换目录复跑的确切命令

[英文README的跨目录段](README.md#rerun-with-a-different-working-directory)给出两个平台可直接复制的完整命令。从项目根运行，子进程实际cwd为artifacts/another-cwd，输入用绝对路径，输出report.json在该目录。PYTHONPATH仅传给子进程，不污染当前终端环境。独立读取输出应仍为5接受/4拒绝/135分钟；该行为已被真实CLI测试覆盖。
