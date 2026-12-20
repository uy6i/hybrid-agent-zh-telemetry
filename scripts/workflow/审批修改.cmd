@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH=%CD%\src"
if not exist ".venv\Scripts\python.exe" (
    echo Please follow references/run.md to install the workflow first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m hybrid_agent.cli edit
pause
