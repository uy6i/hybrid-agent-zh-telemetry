@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH=%CD%\src"
title Hybrid Agent - http://127.0.0.1:8765/
".venv\Scripts\python.exe" -m hybrid_agent.web --open
if errorlevel 1 pause
