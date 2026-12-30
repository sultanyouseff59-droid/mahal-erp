@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Mahal - تجهيز الملفات (طريقة بديلة)
set "HERE=%~dp0"
set "ZIP=%HERE%Mahal-Client-r205.zip"
set "OUT=%USERPROFILE%\Desktop\Mahal"

echo.
echo   بنجمع الأجزاء... استنى شوية
echo.
if exist "%ZIP%" del /q "%ZIP%"
copy /b "%HERE%Mahal-Client-r205.part0"+"%HERE%Mahal-Client-r205.part1"+"%HERE%Mahal-Client-r205.part2"+"%HERE%Mahal-Client-r205.part3"+"%HERE%Mahal-Client-r205.part4"+"%HERE%Mahal-Client-r205.part5"+"%HERE%Mahal-Client-r205.part6"+"%HERE%Mahal-Client-r205.part7" "%ZIP%" >nul
if not exist "%ZIP%" goto failed

taskkill /f /im "MAM ERP.exe" >nul 2>&1
timeout /t 2 >nul

echo   بنفك الضغط على الديسكتوب...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%OUT%' -Force" >nul 2>&1
if not exist "%OUT%\app95\resources\app\main.js" tar -xf "%ZIP%" -C "%OUT%" >nul 2>&1
if not exist "%OUT%\app95\resources\app\main.js" goto failed2

echo.
echo   تم. اتفتح فولدر Mahal على الديسكتوب.
echo   افتحه، وبعدين فولدر app95، ودوس دبل كليك على MAM ERP.exe
echo.
start "" "%OUT%"
pause
exit /b 0

:failed
echo   حصلت مشكلة في جمع الأجزاء. اتأكد إن الثمانية أجزاء في نفس الفولدر وبأسمائهم الأصلية.
echo   ولو محتاج مساعدة: 01000000000
pause
exit /b 1

:failed2
echo   الأجزاء اتجمعت بس فك الضغط ما اشتغلش.
echo   كليك يمين على Mahal-Client-r205.zip - Extract All - وبعدين افتح app95 ودوس MAM ERP.exe
echo   ولو محتاج مساعدة: 01000000000
pause
exit /b 1
