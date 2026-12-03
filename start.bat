@echo off
chcp 65001 >nul
cd /d "%~dp0"

set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (
  echo 没有找到 Python。请先安装 Python 3.10 或更新版本：https://www.python.org/downloads/
  echo 安装时记得勾选 "Add python.exe to PATH"。
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo 第一次运行，正在创建 Python 虚拟环境...
  %PY% -m venv .venv || (pause & exit /b 1)
)

".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || (
  echo 安装依赖失败，请检查网络后重试。
  pause
  exit /b 1
)

".venv\Scripts\python.exe" server\run.py %*
pause
