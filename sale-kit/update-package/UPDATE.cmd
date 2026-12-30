@echo off
chcp 65001 >nul
title Mahal Update - تحديث ماهال
cd /d "%~dp0"
set "PS=%~dp0update.ps1"
set "LOG=%USERPROFILE%\Desktop\Mahal-Update-log.txt"
echo.
echo   ==========================================
echo      ماهال - تحديث
echo   ==========================================
echo.
if not exist "%PS%" (
  echo   ملف update.ps1 مش موجود جنب UPDATE.cmd.
  echo   فك ضغط الملف المضغوط كله ^(Extract All^) وشغّل UPDATE.cmd من الفولدر اللي طلع.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS%"
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo   تم التحديث
) else (
  echo   التحديث ما كملش ^(كود %RC%^). بياناتك زي ما هي.
)
echo   سجل العملية كامل هنا:
echo   %LOG%
echo.
pause
exit /b %RC%
