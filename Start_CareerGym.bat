@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
if not "%errorlevel%"=="0" goto folder_error

rem Check every candidate before running the app. Never retry a failed app.
if defined CAREERGYM_PYTHON goto explicit_python
set "CG_COMMAND=python"
%CG_COMMAND% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if "%errorlevel%"=="0" goto start_app
set "CG_COMMAND=py -3"
%CG_COMMAND% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if "%errorlevel%"=="0" goto start_app
set "CG_COMMAND=python3"
%CG_COMMAND% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if "%errorlevel%"=="0" goto start_app
echo.
echo No working Python 3.11 or newer was found by this CMD launcher.
echo PowerShell or Anaconda Prompt may use a different Python.
echo In the terminal where python --version works, open this folder and run:
echo   python run.py
echo See docs\windows_startup.md for selecting an existing Python.
set "CG_EXIT=1"
goto failure

:explicit_python
rem CAREERGYM_PYTHON is an executable path only, without arguments or quotes.
set CG_COMMAND="%CAREERGYM_PYTHON%"
%CG_COMMAND% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if "%errorlevel%"=="0" goto start_app
echo.
echo CAREERGYM_PYTHON could not run a Python 3.11 or newer version check.
echo Check the executable path and version. No other Python was selected.
echo See docs\windows_startup.md for help.
set "CG_EXIT=1"
goto failure

:start_app
%CG_COMMAND% run.py %*
set "CG_EXIT=%errorlevel%"
if "%CG_EXIT%"=="0" goto finished
echo.
echo CareerGym exited with code %CG_EXIT%. See the error above.
echo The selected Python passed the version check. No pip install is needed for the workspace.
goto failure

:folder_error
echo Could not open the CareerGym folder. Extract the whole ZIP to a local writable folder.
set "CG_EXIT=2"

:failure
if not defined CAREERGYM_NO_PAUSE pause

:finished
endlocal & exit /b %CG_EXIT%
