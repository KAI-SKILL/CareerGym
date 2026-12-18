# 开发者怎样复查这一版

这一页用于复查课程程序，日常学习不需要执行整包开发测试。主工作台只需Python标准库；六个参考项目的依赖和真实PostgreSQL服务属于整包验收环境。

## 先准备环境

在解压后的CareerGym根目录创建专用环境，PowerShell命令如下：

```powershell
py -3 -m venv .qa-venv
.\.qa-venv\Scripts\python.exe -m pip install -r requirements.qa.txt
.\.qa-venv\Scripts\python.exe -m pip check
git --version
node --version
```

macOS/Linux用`python3 -m venv .qa-venv`与`.qa-venv/bin/python`。`requirements.qa.txt`是本次Linux Python3.12的实际依赖快照，其他系统仍需实际安装核验。项目使用时优先使用各自requirements.txt；不要求把所有项目依赖装进主工作台环境。

按shift-allocation-pg手册建立独立PostgreSQL 17测试数据库，并在当前终端设置`B8_PG_DSN`。测试进程继承该变量，创建随机测试schema并清理自己创建的schema；不要把已有learning_db用作验收目标。不要把DSN或生成的demo token提交到仓库。数据库不可达、依赖未安装或没有真实Git时应先处理环境，不能将跳过的集成测试统计为通过。

旧Docker辅助组件的完整测试需要PowerShell 7。Windows若未自动找到`pwsh`，设置`CAREERGYM_PWSH`为其实际可执行文件；Linux同样可指定已安装的PowerShell。PowerShell语法检查不等于Windows实际运行。整包回归会验证Docker环境缺失时仍保持未完成；真实Docker双服务验收另见`docs/docker_validation.md`。

## 执行并保留真实结果

```powershell
.\.qa-venv\Scripts\python.exe -m unittest discover -s tests -v
.\.qa-venv\Scripts\python.exe tools/check_course_contracts.py --json
node tests/frontend_state.js
node tests/frontend_python_state.js
node tests/frontend_feedback_state.js
node tests/frontend_git_state.js
node tests/frontend_rules_state.js
node tests/frontend_projects_state.js
```

外层unittest按方法计数。其内部会从starter构建项目、执行项目自己的测试、调用真实HTTP/PostgreSQL/OR-Tools，再检查导出与证据；内部场景不能与外层方法混加成一个“完成数”。有任何失败或跳过，记录原输出与缺失环境，再核查对应文件。

单项目复查使用该手册的`portfolio.py verify`。这个命令会真正执行登记的有限验收命令；源码变化后需要重新验证。单元测试、独立外部反例、从最终ZIP解压启动、真实Windows、远端CI和本人独立改动是不同证据，各自记录实际结果。

完整范围的七份来源文件保留在`docs/full_plan/`。`tests/test_course_contracts.py`和独立范围验收检查旧合同与原文保真；结构预检不能自行证明课程讲解有效。
