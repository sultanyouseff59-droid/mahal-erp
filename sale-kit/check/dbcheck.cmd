@echo off
chcp 65001 >nul
title Mahal DB check - فحص القواعد
cd /d "%~dp0"
if not exist "%~dp0dbcheck.ps1" (
  echo   ملف dbcheck.ps1 مش موجود.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0dbcheck.ps1"
echo.
pause
