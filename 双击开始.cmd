@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
for %%P in ("py -3.12" "py -3.11" "python" "py -3") do (
  %%~P -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
  if not errorlevel 1 (
    %%~P "start.py"
    goto done
  )
)
echo Please install Python 3.12 from https://www.python.org/downloads/ and select Add Python to PATH.
:done
pause
