@echo off
chcp 65001 >nul
title Mahal Rollback - رجوع لنسخة قبل التحديث
cd /d "%~dp0"
set "PS=%~dp0rollback.ps1"
echo.
echo   ==========================================
echo      ماهال - رجوع لنسخة قبل التحديث
echo   ==========================================
echo.
if not exist "%PS%" (
  echo   ملف rollback.ps1 مش موجود جنب ROLLBACK.cmd.
  echo   فك ضغط الملف المضغوط كله ^(Extract All^) وشغّل ROLLBACK.cmd من الفولدر اللي طلع.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS%"
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo   تم الرجوع للنسخة القديمة
) else (
  echo   الرجوع ما كملش ^(كود %RC%^). بياناتك زي ما هي.
)
echo.
pause
exit /b %RC%
