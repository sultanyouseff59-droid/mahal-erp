# -*- coding: utf-8 -*-
# الرجوع لنسخة قبل التحديث: يرجّع مجلدات web و backend القديمة اللي التحديث سابها جانبًا.
# مفيش أي لمس لبيانات البرنامج (القاعدة والنسخ الاحتياطية و .env) — دول بره الفولدرين خالص.
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try { chcp 65001 | Out-Null } catch {}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$LOG = Join-Path $env:USERPROFILE "Desktop\Mahal-Rollback-log.txt"
function Say($m) { Write-Host $m; try { Add-Content -LiteralPath $LOG -Value $m -Encoding UTF8 } catch {} }
function Ok($m) { Write-Host $m -ForegroundColor Green; try { Add-Content -LiteralPath $LOG -Value $m -Encoding UTF8 } catch {} }
function Bad($m) { Write-Host $m -ForegroundColor Red; try { Add-Content -LiteralPath $LOG -Value $m -Encoding UTF8 } catch {} }
function Finish($code) { Say ""; Say "سجل العملية: $LOG"; exit $code }

Say "=========================================="
Say "   ماهال - الرجوع لنسخة قبل التحديث"
Say "=========================================="
Say ""

# ---------- 1) مكان البرنامج ----------
Say "[1/4] بدوّر على مكان البرنامج..."
$places = @(
  (Join-Path $env:USERPROFILE 'Desktop\Mahal\app95'),
  (Join-Path $env:USERPROFILE 'Desktop\Mahal'),
  (Join-Path $env:USERPROFILE 'Desktop\MAM-OLD\MAM-ERP-desktop-win'),
  (Join-Path $env:USERPROFILE 'Desktop\MAM-ERP-desktop-win'),
  (Join-Path $env:USERPROFILE 'Downloads\Mahal\app95'),
  $(if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'Programs\Mahal' }),
  $(if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'Programs\Mahal\app95' })
)
$app = $null
foreach ($p in $places) {
  if (Test-Path (Join-Path $p 'resources\app\main.js')) { $app = $p; break }
}
if (-not $app) {
  Say "   مش موجود في الأماكن المعروفة — بدوّر جوه فولدر المستخدم..."
  $roots = @($env:USERPROFILE, (Join-Path $env:USERPROFILE 'Desktop'), (Join-Path $env:USERPROFILE 'Downloads'))
  if ($env:LOCALAPPDATA) { $roots += (Join-Path $env:LOCALAPPDATA 'Programs') }
  foreach ($r in $roots) {
    if (-not (Test-Path $r)) { continue }
    $hit = Get-ChildItem -Path $r -Filter 'MAM ERP.exe' -Recurse -ErrorAction SilentlyContinue -File | Select-Object -First 1
    if ($hit) {
      $dir = $hit.Directory.FullName
      if (Test-Path (Join-Path $dir 'resources\app\main.js')) { $app = $dir; break }
    }
  }
}
if (-not $app) {
  Bad "مش لاقي فولدر البرنامج. مفيش حاجة اتغيرت."
  Finish 1
}
Ok "البرنامج: $app"

# ---------- 2) قفل البرنامج ----------
Say ""
Say "[2/4] بقفل البرنامج..."
$killed = 0
foreach ($name in @('MAM ERP', 'Mahal')) {
  Get-Process -Name $name -ErrorAction SilentlyContinue | ForEach-Object {
    try { Stop-Process -Id $_.Id -Force; $killed++ } catch {}
  }
}
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and $_.CommandLine -like "*$app*" } |
  ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force; $killed++ } catch {} }
Start-Sleep -Seconds 2
Ok "اتقفل $killed عملية"

# ---------- 3) بايثون ----------
$py = Join-Path $app 'resources\python\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }
$tool = Join-Path $PSScriptRoot 'rollback_copy.py'
if (-not (Test-Path -LiteralPath $tool)) { $tool = Join-Path $PSScriptRoot 'update\rollback_copy.py' }
if (-not (Test-Path -LiteralPath $tool)) {
  Bad "ملف rollback_copy.py مش موجود جنب ROLLBACK.cmd — فك ضغط الملف المضغوط كله تاني."
  Finish 2
}

# ---------- 4) الرجوع ----------
Say ""
Say "[3/4] برجّع ملفات البرنامج القديمة..."
& $py $tool --app $app
$rc = $LASTEXITCODE
Say ""
Say "[4/4] خلصت."
if ($rc -eq 0) {
  Ok "البرنامج رجع للنسخة اللي قبله. بياناتك زي ما هي."
  Ok "افتح البرنامج وجرّب. لو تمام، ابعتلي إنه اشتغل."
} else {
  Bad "الرجوع ما كملش (كود $rc). بياناتك زي ما هي — ابعتلي اللوج ده."
}
Finish $rc
