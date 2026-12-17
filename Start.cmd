@echo off
setlocal DisableDelayedExpansion
set "check=import sys; sys.exit(sys.version_info < (3, 10))"
python.exe -E -s -B -c "%check%" >nul 2>&1
if not errorlevel 1 (
    start "" pythonw.exe -E -s -B "%~dp0tray.py"
    exit /b
)
py.exe -3 -E -s -B -c "%check%" >nul 2>&1
if not errorlevel 1 (
    start "" pyw.exe -3 -E -s -B "%~dp0tray.py"
    exit /b
)
echo AI Quota Tray requires Python 3.10 or newer.
echo Install Python for Windows and enable the Python launcher or PATH option.
pause
exit /b 1
