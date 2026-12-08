@echo off
setlocal enabledelayedexpansion
title WorkBuddy Sync - PULL (cloud to this PC)
cd /d "%~dp0"

set "PY="
for /f "usebackq delims=" %%P in (`powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0wb-python.ps1"`) do if not defined PY set "PY=%%P"

if not defined PY (
  echo.
  echo [ERROR] Python 3.11 or newer was not found.
  echo         Install Python 3.15.2 or open WorkBuddy once to use its bundled runtime.
  echo         https://www.python.org/downloads/release/python-3152/
  echo.
  pause
  exit /b 1
)

echo.
echo Using Python: !PY!
"!PY!" --version
echo.
echo Make sure WorkBuddy is FULLY CLOSED before continuing.
echo.
"!PY!" "%~dp0wb_sync.py" pull %*
set "RC=!ERRORLEVEL!"
echo.
pause
exit /b !RC!
