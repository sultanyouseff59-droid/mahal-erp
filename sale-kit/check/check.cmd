@echo off
chcp 65001 >nul
title Mahal check - فحص النسخة
cd /d "%~dp0"
if not exist "%~dp0check.ps1" (
  echo   ملف check.ps1 مش موجود جنب الفحص.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check.ps1"
echo.
pause
