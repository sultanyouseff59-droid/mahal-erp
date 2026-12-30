@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Mahal - تجربة نظيفة (مش للتوزيع)
set "HERE=%~dp0"
set "EXE=%HERE%MAM ERP.exe"
set "TRIAL=%APPDATA%\Mahal-Trial"
set "SUPPORT=01000000000"

echo.
echo   ============================================
echo      ماهال - تجربة نظيفة
echo   ============================================
echo.
echo   الملف ده للتجربة على الجهاز ده بس، ومش بيتوزع للمشتري.
echo   بيشتغل على بيانات منفصلة تماماً في:
echo     %TRIAL%
echo   ومابيقراش ومابيكتبش في بيانات أي نسخة قديمة عندك.
echo.

if not exist "%EXE%" (
  echo   الملفات ناقصة. فك الضغط كامل الأول، وبعدها دوس على الملف ده من جوه الفولدر.
  echo.
  pause
  exit /b 1
)

if exist "%TRIAL%" (
  echo   فيه تجربة قديمة من قبل في المسار ده.
  set "A="
  set /p "A=نمسحها ونبدأ تجربة جديدة؟ (y = نمسح / n = أكمل على القديمة): "
  if /i "!A!"=="y" (
    echo   بمسح التجربة القديمة...
    rd /s /q "%TRIAL%" >nul 2>&1
    if exist "%TRIAL%" (
      echo   مش قادر أمسح الفولدر — اقفل أي نافذة للبرنامج مفتوحة وشغّل الملف تاني.
      echo   ولو محتاج مساعدة: %SUPPORT%
      pause
      exit /b 1
    )
    echo   اتمسحت.
  ) else (
    echo   تمام، هكمل على التجربة القديمة زي ما هي.
    set "MAM_TRIAL=1"
    start "" "%EXE%"
    exit /b 0
  )
)

echo.
echo   هنعمل حساب الأدمن بتاع التجربة.
echo   كلمة السر 8 حروف على الأقل، وانت اللي هتفتكرها.
echo.
set "U="
set /p "U=اسم المستخدم (مثال: admin): "
if "%U%"=="" set "U=admin"

set "P1="
set /p "P1=كلمة السر: "
if "%P1%"=="" goto shortpass
set "P2="
set /p "P2=اكتب كلمة السر تاني: "
if not "%P1%"=="%P2%" goto mismatch
call :len "%P1%"
if !LEN! LSS 8 goto shortpass

set "FIRST_ADMIN_USERNAME=%U%"
set "FIRST_ADMIN_PASSWORD=%P1%"
set "MAM_TRIAL=1"
echo.
echo   بنجهز قاعدة تجربة فاضية... أول مرة بتاخد شوية ثواني.
start "" "%EXE%"
echo.
echo   تم. البرنامج بيفتح دلوقتي على شاشة نوع النشاط، وادخل بـ %U% وبكلمة السر اللي كتبتها.
echo   كل اللي هتعمله هنا في مسار منفصل، وبياناتك القديمة ما اتلمستش.
echo.
timeout /t 8 >nul
exit /b 0

:shortpass
echo.
echo   كلمة السر قصيرة. لازم 8 حروف على الأقل. شغّل الملف تاني وجرب.
pause
exit /b 1

:mismatch
echo.
echo   الكلمتين مش زي بعض. شغّل الملف تاني وجرب.
pause
exit /b 1

:len
set "S=%~1"
set "LEN=0"
:lenloop
if defined S (
  set "S=!S:~1!"
  set /a LEN+=1
  goto lenloop
)
exit /b 0
