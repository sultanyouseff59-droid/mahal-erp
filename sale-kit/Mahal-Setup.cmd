@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Mahal - التسطيب
color 0F

set "WORK=%TEMP%\mahal-setup"
set "OUT=%USERPROFILE%\Desktop\Mahal"
set "ZIP=%WORK%\Mahal-Client-r205.zip"
set "SUPPORT=01000000000"
set "STEPS=10"

rem  =====================  بيانات الأجزاء  =====================
set "P0_SIZE=20971520"
set "P0_SHA=a4113e3ed9238b513e3a2fb16e2240a90af9f365bb3373a5147dcfde741648e3"
set "P0_ID=1Q60iesrTFoIvR5dL3SZMbWbgKQn0pO31"
set "P1_SIZE=20971520"
set "P1_SHA=4195ddae9c43504224af0ddc54090cdb83f31753e6cd9e1f999c6a6fd78c0d67"
set "P1_ID=1h0aqF4c_Ds_4zt7er2bloGcIvZgK6pyn"
set "P2_SIZE=20971520"
set "P2_SHA=1814187be63f906a84152a6fb7e6228a154ffcb7d7392110cd30a7f4d7b3022f"
set "P2_ID=1dvzv_TVl8Bu-jPOWFLsRWxN8wMbgI7nM"
set "P3_SIZE=20971520"
set "P3_SHA=a23f8c1bf90d4ef225e0b24f59ffaf779b0ca745bd1ab075cf92ce7172b86029"
set "P3_ID=1JbbXe0V0GSoBxCrhDzlFH04uYWiDrp4r"
set "P4_SIZE=20971520"
set "P4_SHA=210eabad75bfc4bd09d38383aa9d5fe3a04465e9c70bcc9fbcf3fb544695d07d"
set "P4_ID=1pssefhjSZsKvdeRRuR18qbGMzNwZxLVz"
set "P5_SIZE=20971520"
set "P5_SHA=99eaa6a46e97fd2b154d1aa537f0762ba7ff4f4c2fdc64242f65b83d34bc6fd6"
set "P5_ID=1mceWXWJ03GRFxGKzzciqKvVM2LpMywpt"
set "P6_SIZE=5005589"
set "P6_SHA=a3c8a8160dae77f13b5825a9e3964a8f9ab49d61e9d0a2f175ee69b6fd7433bf"
set "P6_ID=10U2keOYMvQFjEHnSAfFhLydSf7rFfbvb"
rem  ============================================================

echo.
echo   ==========================================
echo      ماهال - التسطيب خطوة واحدة
echo   ==========================================
echo.
echo   هينزّل البرنامج (حوالي 157 ميجا)، ويتأكد إن كل جزء سليم،
echo   ويفك الضغط على الديسكتوب، ويشغّله.
echo.

if not exist "%WORK%" mkdir "%WORK%" >nul 2>&1
if not exist "%WORK%" (
  echo   مش قادر أعمل فولدر مؤقت: %WORK%
  echo   لو محتاج مساعدة: %SUPPORT%
  goto endfail
)

for /l %%N in (0,1,6) do (
  call :getpart %%N
  if errorlevel 1 goto endfail
)

echo.
echo   [خطوة 9 من %STEPS%] بجمع الأجزاء...
if exist "%ZIP%" del /q "%ZIP%" >nul 2>&1
copy /b "%WORK%\p0"+"%WORK%\p1"+"%WORK%\p2"+"%WORK%\p3"+"%WORK%\p4"+"%WORK%\p5"+"%WORK%\p6" "%ZIP%" >nul
if not exist "%ZIP%" (
  echo   حصلت مشكلة في جمع الأجزاء. لو محتاج مساعدة: %SUPPORT%
  goto endfail
)

rem  أي نسخة شغالة من البرنامج بتتقفل قبل فك الضغط — وإلا الملفات القديمة بتفضل مكانها
taskkill /f /im "MAM ERP.exe" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*Mahal*' -or $_.CommandLine -like '*mam-erp*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
timeout /t 3 >nul

echo   [خطوة 10 من %STEPS%] بفك الضغط على الديسكتوب...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%OUT%' -Force" >nul 2>&1
if not exist "%OUT%\app95\resources\app\main.js" tar -xf "%ZIP%" -C "%OUT%" >nul 2>&1
if not exist "%OUT%\app95\resources\app\main.js" (
  if exist "%ProgramFiles%\7-Zip\7z.exe" "%ProgramFiles%\7-Zip\7z.exe" x -y -o"%OUT%" "%ZIP%" >nul 2>&1
)
if not exist "%OUT%\app95\resources\app\main.js" (
  echo.
  echo   الملفات نزلت كلها صح، بس فك الضغط ما اشتغلش.
  echo   الملف موجود هنا: %ZIP%
  echo   كليك يمين عليه - Extract All - وبعدين افتح app95 ودوس على MAM ERP.exe
  echo   ولو محتاج مساعدة: %SUPPORT%
  goto endfail
)

rem  تأكيد إن محرك البرنامج الجديد هو اللي اتفك فعلاً (مش ملف قديم مستعصي)
findstr /c:"SHELL_BUILD" "%OUT%\app95\resources\app\main.js" >nul 2>&1
if errorlevel 1 (
  echo.
  echo   ==========================================
  echo      الملفات القديمة ما اتغيرتش
  echo   ==========================================
  echo   البرنامج القديم كان لسه شغال وقت فك الضغط، فملفاته فضلت مكانها.
  echo   اقفل أي نافذة للبرنامج مفتوحة، وشغّل الملف ده تاني.
  echo   ولو محتاج مساعدة: %SUPPORT%
  goto endfail
)

rd /s /q "%WORK%" >nul 2>&1

echo.
echo   ==========================================
echo      تم. البرنامج اتسطّب على الديسكتوب.
echo   ==========================================
echo.
rem  اختصار على الديسكتوب بأيقونة ماهال — البرنامج بيفتح منه على طول من غير أي شباك أسود
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $exe=Join-Path $d 'Mahal\app95\MAM ERP.exe'; if(Test-Path -LiteralPath $exe){ $sh=New-Object -ComObject WScript.Shell; $s=$sh.CreateShortcut((Join-Path $d 'Mahal.lnk')); $s.TargetPath=$exe; $s.WorkingDirectory=(Split-Path -Parent $exe); $ico=Join-Path (Split-Path -Parent $exe) 'Mahal.ico'; if(Test-Path -LiteralPath $ico){ $s.IconLocation=$ico+',0' } else { $s.IconLocation=$exe+',0' }; $s.Save() }" >nul 2>&1

echo   [خطوة %STEPS% من %STEPS%] البرنامج بيفتح دلوقتي — أول شاشة هتسألك على اسم المستخدم وكلمة السر جوه البرنامج.
echo.
start "" "%OUT%\app95\MAM ERP.exe"
timeout /t 2 >nul
exit /b 0

rem  ------------------------------------------------------------------
:getpart
set "N=%~1"
set /a SHOW=%N%+1
set "FILE=%WORK%\p%N%"
set "SIZE=!P%N%_SIZE!"
set "SHA=!P%N%_SHA!"
set "ID=!P%N%_ID!"
set /a ATT=0
:attempt
set /a ATT+=1
echo.
echo   [خطوة %SHOW% من %STEPS%] بنزّل الجزء %SHOW% من 7 — استنى، الحجم حوالي 20 ميجا
if !ATT! GTR 1 echo         محاولة رقم !ATT! — هيكمّل من المكان اللي وقف عنده
set "URL=https://drive.usercontent.google.com/download?id=!ID!&export=download&confirm=t"
where curl.exe >nul 2>&1
if not errorlevel 1 (
  rem  -C - يعني يكمّل من اللي نزل، و --speed-limit/--speed-time يعني لو التحميل وقف يرجع تاني لوحده
  set "RES="
  if exist "!FILE!" set "RES=-C -"
  curl.exe -L --fail !RES! --retry 5 --retry-delay 3 --retry-all-errors --speed-limit 8192 --speed-time 45 --max-time 3600 --progress-bar -o "!FILE!" "!URL!"
  if errorlevel 33 (
    del /q "!FILE!" >nul 2>&1
    curl.exe -L --fail --retry 5 --retry-delay 3 --retry-all-errors --speed-limit 8192 --speed-time 45 --max-time 3600 --progress-bar -o "!FILE!" "!URL!"
  )
) else (
  echo         بجرّب PowerShell...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Invoke-WebRequest -UseBasicParsing -Uri '!URL!' -OutFile '!FILE!' -TimeoutSec 600 } catch { exit 1 }"
)
if not exist "%FILE%" goto retryorstop
for %%A in ("%FILE%") do set "GOT=%%~zA"
if "!GOT!"=="!SIZE!" goto checkhash
if !GOT! GTR !SIZE! del /q "%FILE%" >nul 2>&1
goto retryorstop
:checkhash
certutil -hashfile "%FILE%" SHA256 | findstr /i "!SHA!" >nul 2>&1
if errorlevel 1 (
  del /q "%FILE%" >nul 2>&1
  goto retryorstop
)
echo         الجزء %SHOW% من 7 اتنزّل وسليم (البصمة مطابقة).
exit /b 0

:retryorstop
if !ATT! LSS 4 (
  echo         الجزء %SHOW% ناقص أو مش مطابق — بحاول تاني (المحاولة !ATT! من 3)...
  goto attempt
)
echo.
echo   ==========================================
echo      وقفت عند الجزء %SHOW% من 7
echo   ==========================================
if not exist "%FILE%" (
  echo   التحميل ما كملش. اتأكد إن النت شغال، وشغّل الملف تاني.
) else (
  echo   الملف نزل بس مش مطابق (الحجم أو البصمة) — يعني التحميل اتقطع.
  echo   شغّل الملف تاني وهو هينزّله من جديد.
)
echo   ولو كررت والمشكلة زي ما هي: ابعت سكرين شوت للرقم %SUPPORT%
exit /b 1

:endfail
echo.
pause
exit /b 1
