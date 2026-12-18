# Windows 启动时说 Python 太旧，但 PowerShell 显示 3.11.11

Python 3.11.11 满足工作台要求，不必因为这条提示重装 Python。

旧启动脚本只要找到 `py`，就固定执行 `py -3 run.py`，不会检查后再回退到 `python`。`py -3` 和 PowerShell 中的 `python` 可能使用不同解释器。旧脚本还把所有启动错误都归因为版本不够，掩盖了其他真实原因。

## 现在直接打开

1. 完整解压项目，打开有 `run.py`、`Start_CareerGym.bat` 的文件夹。
2. 使用之前运行 `python --version` 显示 3.11.11 的那个 PowerShell。输入 `cd `（末尾有空格），再输入用双引号括住的实际项目路径，按回车。
3. 确认位置并启动：

```powershell
Get-Item .\run.py
python --version
python .\run.py
```

第一条应显示本项目的 run.py。若显示找不到文件，先修正当前目录。
浏览器会打开；没有自动打开时，复制终端中 `Open:` 后的地址。保持终端打开，停止时按 Ctrl+C。工作台不需要 `pip install`。

## 修复版双击启动

新版按 `python` → `py -3` → `python3` 的顺序逐个执行版本检查，选到合格解释器后只启动应用一次。应用失败不会触发另一解释器重试。`run.py` 会打印实际 Python 版本和解释器路径，其他启动错误保留原信息。

可以只把修复包里的 `Start_CareerGym.bat`、`run.py` 和本说明复制到原项目对应位置；先关闭旧服务。不要覆盖自己的 `user_data`、`my_projects` 或 `github_projects`。本修复不需要重新做课程。

## PowerShell 能用，双击仍找不到时

双击 BAT 使用 CMD 继承的环境；PowerShell 配置或激活的 Conda 环境可能只在终端中有效。修复版不会扫描整块磁盘或修改系统 PATH。

在能运行 Python 的 PowerShell、项目目录中，明确使用当前解释器：

```powershell
$env:CAREERGYM_PYTHON = (python -c "import sys; print(sys.executable)")
.\Start_CareerGym.bat
```

这只设置当前终端和它启动的子进程，不改系统设置。`CAREERGYM_PYTHON` 必须是 python.exe 的路径，值内不要添加引号或命令参数；PowerShell 上面的赋值会正确处理含空格路径。显式指定的解释器不可用时会报错，不会悄悄换一个。

比较原先两个命令到底选了谁：

```powershell
python -c "import sys; print(sys.version); print(sys.executable)"
py -3 -c "import sys; print(sys.version); print(sys.executable)"
```

第二条找不到命令也不代表第一条不可用。若应用已经打印合格版本而随后出现端口、目录权限或其他错误，应处理后续的原始错误。

## 验证边界

本修复做了 Linux 上的版本分支、启动失败与工作区完整性回归，以及完整压缩包的新目录启动检查。版本分支中模拟 3.11.11 只检验判断逻辑，不是实际 Python 3.11 运行证明。BAT 经独立代码审查并保存为 CRLF；当前环境没有 Windows CMD，未声称已完成 Windows 双击实测。

官方说明：[Python Windows launcher 与 PATH 的选择规则](https://docs.python.org/3.11/using/windows.html#python-launcher-for-windows)。
