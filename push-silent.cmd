@echo off
REM Non-interactive push for Windows Task Scheduler.
REM Output is appended to %LOCALAPPDATA%\wb-sync\push.log.
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "CFG=%LOCALAPPDATA%\wb-sync"
if not exist "%CFG%" mkdir "%CFG%" >nul 2>&1

REM Rotate the log at 1 MB so it never grows forever.
if exist "%CFG%\push.log" for %%A in ("%CFG%\push.log") do if %%~zA GTR 1048576 del "%CFG%\push.log" >nul 2>&1

set "PY="
for /f "usebackq delims=" %%P in (`powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0wb-python.ps1"`) do if not defined PY set "PY=%%P"

if not defined PY (
  echo [%DATE% %TIME%] ERROR Python 3.11+ not found >> "%CFG%\push.log"
  exit /b 1
)

if not exist "%~dp0wb_sync.py" (
  echo [%DATE% %TIME%] ERROR wb_sync.py not found - cloud folder not ready? >> "%CFG%\push.log"
  exit /b 2
)

echo. >> "%CFG%\push.log"
echo ===== %DATE% %TIME% ===== >> "%CFG%\push.log"
echo Using Python: !PY! >> "%CFG%\push.log"
"!PY!" --version >> "%CFG%\push.log" 2>&1
"!PY!" "%~dp0wb_sync.py" push >> "%CFG%\push.log" 2>&1
set "RC=!ERRORLEVEL!"
echo [rc] push rc=!RC! >> "%CFG%\push.log"
exit /b !RC!
