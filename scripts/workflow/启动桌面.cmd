@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH=%CD%\src"
start "" ".venv\Scripts\pythonw.exe" -B -m hybrid_agent.desktop
