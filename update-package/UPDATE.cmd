@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Mahal update
set "HERE=%~dp0"
if "%HERE:~-1%"=="\" set "HERE=%HERE:~0,-1%"
set "STATE=%APPDATA%\mam-erp-desktop"
set "SAVED=%STATE%\install-path.txt"
set "APP="
rem 0) the batch file must sit next to the rest of the update (a real extraction, not the zip viewer)
if not exist "%HERE%\update.py" (
  echo.
  echo  The update files are missing next to this file.
  echo  You are probably running it from inside the zip.
  echo  Right click the zip  -  Extract All  -  then run UPDATE.cmd from the folder.
  echo.
  if exist "%HERE%\README-first.txt" type "%HERE%\README-first.txt"
  echo.
  pause
  exit /b 1
)
if not exist "%HERE%\files\web\server.js" (
  echo.
  echo  The update payload is missing: files\web\server.js not found.
  echo  Extract the zip again with Extract All and run UPDATE.cmd from that folder.
  echo  Nothing was changed.
  echo.
  if exist "%HERE%\README-first.txt" type "%HERE%\README-first.txt"
  echo.
  pause
  exit /b 1
)


rem 1) the path saved by the last update
if exist "%SAVED%" (
  for /f "usebackq delims=" %%L in (`type "%SAVED%"`) do (
    if exist "%%~L\resources\web\server.js" set "APP=%%~L"
  )
)

rem 2) the uninstall entry in the registry
if not defined APP (
  for /f "usebackq delims=" %%P in (`powershell -NoProfile -ExecutionPolicy Bypass -Command "$k=@('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'); Get-ItemProperty $k -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match 'Mahal|MAM ERP' } | ForEach-Object { if ($_.InstallLocation) { $_.InstallLocation }; if ($_.DisplayIcon) { Split-Path ($_.DisplayIcon -replace ',.*$','') } } | Select-Object -First 4"`) do (
    if exist "%%~P\resources\web\server.js" set "APP=%%~P"
  )
)

rem 3) the usual install places
if not defined APP (
  for %%C in (
    "%USERPROFILE%\Desktop\MAM-OLD\MAM-ERP-desktop-win"
    "%USERPROFILE%\Desktop\MAM-ERP-desktop-win"
    "%LOCALAPPDATA%\Programs\MAM ERP"
    "%LOCALAPPDATA%\Programs\Mahal"
    "%LOCALAPPDATA%\Programs\mam-erp-desktop"
    "%ProgramFiles%\MAM ERP"
    "%ProgramFiles%\Mahal"
    "%ProgramFiles(x86)%\MAM ERP"
    "%ProgramFiles(x86)%\Mahal"
    "%HERE%\.."
  ) do (
    if not defined APP if exist "%%~C\resources\web\server.js" set "APP=%%~C"
  )
)

rem 4) any folder under Programs that looks like the program
if not defined APP (
  for /d %%D in ("%LOCALAPPDATA%\Programs\*") do (
    if not defined APP if exist "%%~D\resources\web\server.js" set "APP=%%~D"
  )
)

rem 5) ask once
if not defined APP (
  echo.
  echo  Could not find the program folder automatically.
  echo  Open the program folder in Explorer, copy the path from the address bar,
  echo  and paste it below. Nothing has been changed yet.
  echo  Example: C:\Users\Mahmoud Haggag\Desktop\MAM-OLD\MAM-ERP-desktop-win
  echo.
  set /p "APP=Program folder: "
)

set "APP=%APP:"=%"
if not exist "%APP%\resources\web\server.js" (
  echo.
  echo  This is not the program folder: "%APP%"
  echo  Nothing was changed.
  echo.
  pause
  exit /b 1
)

echo.
echo  Program folder: %APP%

set "PY=%APP%\resources\python\python.exe"
if exist "%PY%" goto run
set "PY=py"
where py >nul 2>nul
if not errorlevel 1 goto run
set "PY=python"
where python >nul 2>nul
if not errorlevel 1 goto run
echo.
echo  Could not find Python to run the update. Nothing was changed.
pause
exit /b 1

:run
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
"%PY%" "%HERE%\update.py" --target "%APP%"
if errorlevel 1 goto failed
echo.
pause
exit /b 0

:failed
echo.
echo  The update stopped before finishing. Read the messages above.
pause
exit /b 1
