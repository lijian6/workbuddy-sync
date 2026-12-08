@echo off
setlocal enabledelayedexpansion
title WorkBuddy - Sync then Launch
cd /d "%~dp0"

set "CFG=%LOCALAPPDATA%\wb-sync"
if not exist "%CFG%" mkdir "%CFG%" >nul 2>&1
set "PF86=%ProgramFiles(x86)%"

REM Wait until the cloud provider has delivered this folder (max 90s).
set /a WAIT=0
:wait_cloud
if exist "%~dp0wb_sync.py" goto cloud_ok
set /a WAIT+=2
if !WAIT! GEQ 90 goto cloud_timeout
timeout /t 2 /nobreak >nul
goto wait_cloud

:cloud_timeout
echo [WARN] Cloud folder not ready after 90s - sync skipped.
set "SYNC_OK=0"
goto find_py

:cloud_ok
set "SYNC_OK=1"

REM Use the shared runtime selector. It validates the actual interpreter,
REM rejects pre-3.11/prerelease runtimes and sorts versions numerically.
:find_py
set "PY="
for /f "usebackq delims=" %%P in (`powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0wb-python.ps1"`) do if not defined PY set "PY=%%P"

REM Pull before WorkBuddy starts, while its database is not in use.
if "!SYNC_OK!"=="1" if defined PY (
  echo.
  echo [1/2] Pulling cloud changes BEFORE WorkBuddy starts ...
  echo Using Python: !PY!
  echo.
  "!PY!" "%~dp0wb_sync.py" pull
  set "RC=!ERRORLEVEL!"
  echo [%DATE% %TIME%] pull rc=!RC! >> "%CFG%\launch.log"
  echo.
  echo [1/2] Pull finished ^(exit !RC!^).
) else (
  echo [1/2] Cloud sync skipped.
  if not defined PY echo [%DATE% %TIME%] ERROR Python 3.11+ not found >> "%CFG%\launch.log"
)

REM Always start WorkBuddy, even if synchronization failed.
set "WBEXE="
if exist "%CFG%\workbuddy-exe.txt" set /p WBEXE=<"%CFG%\workbuddy-exe.txt"
if not defined WBEXE if exist "%LOCALAPPDATA%\Programs\WorkBuddy\WorkBuddy.exe" set "WBEXE=%LOCALAPPDATA%\Programs\WorkBuddy\WorkBuddy.exe"
if not defined WBEXE if exist "%ProgramFiles%\WorkBuddy\WorkBuddy.exe" set "WBEXE=%ProgramFiles%\WorkBuddy\WorkBuddy.exe"
if not defined WBEXE if exist "%PF86%\WorkBuddy\WorkBuddy.exe" set "WBEXE=%PF86%\WorkBuddy\WorkBuddy.exe"

if not defined WBEXE (
  echo.
  echo [ERROR] WorkBuddy.exe not found. Please start it manually.
  echo         Expected at: %LOCALAPPDATA%\Programs\WorkBuddy\WorkBuddy.exe
  timeout /t 8 >nul
  exit /b 1
)

echo [2/2] Starting WorkBuddy ...
start "" "!WBEXE!"
exit /b 0
