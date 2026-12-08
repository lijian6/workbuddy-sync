@echo off
setlocal
title WorkBuddy auto-sync - INSTALL
echo.
echo Installing WorkBuddy auto-sync ...
echo.
set "PS=powershell"
where pwsh >nul 2>&1 && set "PS=pwsh"
"%PS%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-autostart.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
