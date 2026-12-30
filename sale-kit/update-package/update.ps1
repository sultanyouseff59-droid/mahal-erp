# ماهال — تحديث (PowerShell: بيتعامل مع المسارات العربية والملفات المقفولة والصلاحيات)
$ErrorActionPreference = 'Stop'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$selfDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$pkgVersion = ''
try { $pv = Join-Path $selfDir 'update\version'; if (Test-Path $pv) { $pkgVersion = (Get-Content $pv -Raw).Trim() } } catch {}
$pkgLabel = if ($pkgVersion) { ($pkgVersion -replace '^v[0-9.]+-', '') } else { 'جديد' }
$log = Join-Path $env:USERPROFILE 'Desktop\Mahal-Update-log.txt'
try { Start-Transcript -Path $log -Append | Out-Null } catch {}
function Say($m) { Write-Host $m }
function Ok($m) { Write-Host "   ✔ $m" }
function Bad($m) { Write-Host "   ✖ $m" }
function Finish($code) { try { Stop-Transcript | Out-Null } catch {}; exit $code }

# ---------- قفل عمليات البرنامج: بالاسم والمسار مع بعض (مش بالاسم بس) ----------
function Stop-AppProcs($appDir) {
  $killed = 0
  if (-not $appDir) { return 0 }
  $appLow = $appDir.ToLower()
  $hits = @()
  try {
    foreach ($p in (Get-CimInstance Win32_Process -ErrorAction Stop)) {
      if ($p.ProcessId -eq $PID) { continue }
      $exe = ''; if ($p.ExecutablePath) { $exe = "$($p.ExecutablePath)" }
      $cmd = ''; if ($p.CommandLine) { $cmd = "$($p.CommandLine)" }
      $name = ''; if ($p.Name) { $name = "$($p.Name)" }
      $underApp = ($exe -and $exe.ToLower().StartsWith($appLow))
      $mentions = ($cmd -and $cmd.ToLower().Contains($appLow))
      $appName = ($name -in @('MAM ERP.exe','MAM-ERP.exe','Mahal.exe','Mahal ERP.exe'))
      $runner = ($name -in @('python.exe','pythonw.exe','node.exe'))
      if ($appName -or ($runner -and ($underApp -or $mentions))) { $hits += $p }
    }
  } catch { Say "   تحذير: مش قادر أسأل ويندوز عن العمليات ($($_.Exception.Message))" }
  if ($hits.Count -eq 0) {
    foreach ($pr in (Get-Process -ErrorAction SilentlyContinue)) {
      if ($pr.Id -eq $PID) { continue }
      try {
        $path = "$($pr.Path)"
        if ($path -and $path.ToLower().StartsWith($appLow)) {
          $hits += [pscustomobject]@{ Name = $pr.ProcessName; ProcessId = $pr.Id }
        }
      } catch {}
    }
  }
  foreach ($p in $hits) {
    try { Say "   بقفل: $($p.Name) ($($p.ProcessId))"; Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; $killed++ } catch {}
  }
  return $killed
}

# ---------- استنى لحد ما الملفات تفضى فعلاً (بنفتح الملف نفسه للكتابة، مش مدة ثابتة) ----------
function Wait-FreeFiles($appDir, $seconds) {
  $probes = @()
  foreach ($rel in @('resources\web\server.js','resources\app\main.js','resources\backend\app\main.py','version')) {
    $f = Join-Path $appDir $rel
    if (Test-Path -LiteralPath $f) { $probes += $f }
  }
  $beDir = Join-Path $appDir 'resources\backend'
  if (Test-Path -LiteralPath $beDir) {
    foreach ($p in (Get-ChildItem -LiteralPath $beDir -Recurse -Filter '*.pyc' -File -ErrorAction SilentlyContinue | Select-Object -First 5)) { $probes += $p.FullName }
  }
  $db = Join-Path $env:APPDATA 'Mahal\data\mam.db'
  if (Test-Path -LiteralPath $db) { $probes += $db }
  if ($probes.Count -eq 0) { return $true }
  $t0 = Get-Date
  while (((Get-Date) - $t0).TotalSeconds -lt $seconds) {
    $busy = $false
    foreach ($f in $probes) {
      try { $fs = [System.IO.File]::Open($f, 'Open', 'ReadWrite', 'None'); $fs.Close() } catch { $busy = $true }
    }
    if (-not $busy) { return $true }
    Start-Sleep -Milliseconds 500
  }
  return $false
}

Say "=========================================="
Say "   ماهال — تحديث $pkgLabel"
Say "=========================================="
Say "السجل: $log"
Say ""

# ---------- 1) فولدر ملفات التحديث (سواء جنبه أو جوه فولدر فرعي) ----------
$root = $PSScriptRoot
Say "[0/6] بدوّر على ملفات التحديث..."
$upd = $null
$cand = Join-Path $root 'update'
if (Test-Path (Join-Path $cand 'resources\app\main.js')) { $upd = $cand }
if (-not $upd) {
  foreach ($d in (Get-ChildItem -Path $root -Directory -ErrorAction SilentlyContinue)) {
    $c = Join-Path $d.FullName 'update'
    if (Test-Path (Join-Path $c 'resources\app\main.js')) { $upd = $c; break }
    if (Test-Path (Join-Path $d.FullName 'resources\app\main.js')) { $upd = $d.FullName; break }
  }
}
if (-not $upd) { Bad "مش لاقي ملفات التحديث جنب UPDATE.cmd. فك ضغط الملف المضغوط كله الأول (Extract All) وبعدين شغّل UPDATE.cmd من الفولدر اللي طلع."; Finish 1 }
Ok "ملفات التحديث: $upd"

# ---------- 2) فولدر البرنامج ----------
Say ""
Say "[1/6] بدوّر على مكان البرنامج..."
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
  Say "   بجرّب: $p"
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
  Bad "مش لاقي فولدر البرنامج."
  Say ""
  Say "   هفتحلك فولدر المستخدم. افتح فولدر البرنامج (اللي فيه MAM ERP.exe)،"
  Say "   وانسخ مساره والصقه هنا، وبعدين Enter."
  Start-Process explorer.exe $env:USERPROFILE
  for ($i = 1; $i -le 3; $i++) {
    $typed = Read-Host "   مسار فولدر البرنامج (أو s للخروج)"
    if ($typed -eq 's') { Finish 1 }
    $typed = $typed.Trim('"').Trim()
    if ($typed -and (Test-Path (Join-Path $typed 'resources\app\main.js'))) { $app = $typed; break }
    Bad "المسار ده مش فيه resources\app\main.js — جرّب تاني."
  }
}
if (-not $app) { Bad "ماقدرتش أحدد مكان البرنامج. التحديث ما اتعملش وبياناتك زي ما هي."; Finish 1 }
Ok "البرنامج: $app"

# بنحتفظ بنسخة قديمة واحدة بس من التحديث اللي فات — الباقي بيتشال
foreach ($pat in @('web.old-*', 'web.pre-*', 'backend.old-*')) {
  Get-ChildItem -LiteralPath (Join-Path $app 'resources') -Directory -Filter $pat -ErrorAction SilentlyContinue |
    ForEach-Object { try { Remove-Item -LiteralPath $_.FullName -Recurse -Force } catch {} }
}

# ---------- 3) النسخة الحالية ----------
Say ""
Say "[2/6] بقرا نسخة البرنامج..."
$verFile = Join-Path $app 'version'
$cur = if (Test-Path $verFile) { (Get-Content $verFile -Raw).Trim() } else { '' }
Say "   النسخة الحالية: $(if ($cur) { $cur } else { 'مش معروفة' })"
if ($cur -match 'r(\d+)') {
  $n = [int]$Matches[1]
  if ($n -lt 195) {
    Bad "نسختك ($cur) أقدم من اللي التحديث ده بيشتغل عليها."
    Say "   التحديث ده بيشتغل على r195 وأحدث. قوللي وأنا أعملك تحديث مخصوص لنسختك."
    Finish 2
  }
} else {
  Say "   تحذير: مفيش ملف نسخة — هكمّل، ولو فيه مشكلة هتبان في اللوج."
}

# ---------- 4) قفل البرنامج ----------
Say ""
Say "[3/6] بقفل البرنامج..."
$killed1 = Stop-AppProcs $app
Say "   اتقفل $killed1 عملية من البرنامج (بالاسم والمسار)"
$freed1 = Wait-FreeFiles $app 20
if ($freed1) { Say "   الملفات بقت متاحة" } else { Say "   تحذير: فيه ملفات لسه مقفولة — هستنى تاني قبل الاستبدال" }
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and ($_.CommandLine -like "*$app*" -or $_.CommandLine -like '*mam-erp*' -or $_.CommandLine -like '*Mahal*') } |
  ForEach-Object { Say "   بقفل python ($($_.ProcessId))"; try { Stop-Process -Id $_.ProcessId -Force } catch {} }

# ---------- 4) نسخة احتياطية للبيانات — قبل أي تحريك لأي ملف ----------
Say ""
Say "[4/6] بأخد نسخة احتياطية من البيانات قبل أي حاجة..."
try {
  $dataNew = Join-Path $env:APPDATA 'Mahal\data'
  $dataOld = Join-Path $env:APPDATA 'mam-erp-desktop\data'
  $src = if (Test-Path (Join-Path $dataNew 'mam.db')) { $dataNew } elseif (Test-Path (Join-Path $dataOld 'mam.db')) { $dataOld } else { $null }
  if ($src) {
    $bk = Join-Path $env:APPDATA "Mahal\backups\before-update-$stamp"
    New-Item -ItemType Directory -Force -Path $bk | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $bk -Recurse -Force
    if (Test-Path (Join-Path $bk 'mam.db')) { Ok "نسخة احتياطية: $bk" } else { Say "   تحذير: النسخة الاحتياطية ما اتعملتش — بكمّل، وبياناتك الأصلية ما بتتلمسش." }
  } else { Say "   مفيش قاعدة بيانات لسه — أول تشغيل." }
} catch {
  Say "   تحذير: النسخة الاحتياطية ما اتعملتش ($($_.Exception.Message)) — بكمّل، وملفاتك وبياناتك الأصلية ما بتتلمسش."
}

# ---------- 4ب) تحريك ملفات الويب جانبًا (بعد النسخة الاحتياطية) ----------
$web = Join-Path $app 'resources\web'
$bakWeb = "$web.old-$stamp"
$bakWebPre = $null
if (Test-Path -LiteralPath $bakWeb) { Remove-Item -LiteralPath $bakWeb -Recurse -Force -ErrorAction SilentlyContinue }
$locked = $true
for ($i = 1; $i -le 20; $i++) {
  try {
    if (Test-Path $web) { Move-Item -LiteralPath $web -Destination $bakWeb -Force }
    $locked = $false; break
  } catch {
    if ($i -eq 1) { Say "   الملفات مقفولة — بستنى البرنامج يقفل..." }
    Start-Sleep -Seconds 1
  }
}
if ($locked) {
  # الفولدر القديم نفسه مقفول: مش بنوقف التحديث. بنكمل بنسخ الملفات فوق القديم ملف ملف
  # (المحرّك بيحاول كل ملف لوحده، واللي يفضل مقفول بيتأجل للفتح الجاي) — وبياناتك زي ما هي.
  Say "   تحذير: فولدر الويب القديم مقفول — هنحدّث الملفات فوقه ملف ملف بدل ما ننقله"
  # بناخد نسخة من الويب القديم الأول، عشان لو الاستبدال وقف نقدر نرجّعه ملف ملف
  $bakWebPre = Join-Path $app "resources\web.pre-$stamp"
  try { Copy-Item -LiteralPath $web -Destination $bakWebPre -Recurse -Force -ErrorAction Stop; Say "   خدت نسخة من الويب القديم: $bakWebPre" }
  catch { Say "   تحذير: نسخة الويب القديم ما اتعملتش ($($_.Exception.Message))" }
  Ok "بنكمل من غير ما ننقل الفولدر"
}
Ok "البرنامج اتقفل والملفات بقت متاحة"

# ---------- 5) الاستبدال ----------
Say ""
Say "[5/6] بستبدل ملفات البرنامج..."
$backend = Join-Path $app 'resources\backend'
$bkBackend = Join-Path $app "resources\backend.old-$stamp"
$webSrc = Join-Path $upd 'resources\web'
$backendSrc = Join-Path $upd 'resources\backend'
$mainSrc = Join-Path $upd 'resources\app\main.js'
$verSrc = Join-Path $upd 'version'
foreach ($need in @($webSrc, $backendSrc, $mainSrc, $verSrc)) {
  if (-not (Test-Path -LiteralPath $need)) { Bad "ناقص في ملفات التحديث: $need"; Finish 5 }
}
if (Test-Path -LiteralPath $bkBackend) { Remove-Item -LiteralPath $bkBackend -Recurse -Force -ErrorAction SilentlyContinue }
# نسخ الملفات: كل ملف بمحاولات، والملف المقفول بيتأجل للفتح الجاي بدل ما التحديث كله يرجع
$pyUpd = Join-Path $app 'resources\python\python.exe'
$copyTool = Join-Path $upd 'files_copy.py'
if (-not (Test-Path -LiteralPath $copyTool)) { $copyTool = Join-Path (Split-Path -Parent $upd) 'files_copy.py' }
if (-not (Test-Path -LiteralPath $pyUpd)) { throw "مش لاقي resources\python\python.exe — مش هعرف أنسخ الملفات." }
if (-not (Test-Path -LiteralPath $copyTool)) { throw "ملف files_copy.py مش موجود في حزمة التحديث — التحديث ناقص." }
$pendFile = Join-Path $app 'pending-files.json'
$pendingTotal = 0
$backendBackedUp = $false

try {
  # 1) نقفل أي حاجة ممكن تكون ماسكة الملفات، وبعدين نستنى الملفات تفضى فعلاً (مش مدة ثابتة)
  Say "   بقفل أي نسخة شغالة وأستنى الملفات تفضى..."
  $killed2 = Stop-AppProcs $app
  if ($killed2 -gt 0) { Say "   اتقفل $killed2 عملية كانت ماسكة الملفات" }
  $freed = Wait-FreeFiles $app 45
  if ($freed) { Say "   الملفات بقت متاحة" }
  else { Say "   تحذير: فيه ملفات لسه مقفولة بعد القفل — بكمّل، والملفات المقفولة بتتأجل للفتح الجاي" }

  # 2) الويب: نسخ ملف ملف بمحاولات (Copy-Item كان بيقف على أول ملف مقفول)
  # بايثون على ويندوز بيطبع بكود بيج النظام، فأي حرف عربي في مخرج النسخ كان بيوقع
  # UnicodeEncodeError عند [5/6]. بنجبر UTF-8 قبل أي نداء للنسخ.
  $env:PYTHONIOENCODING = 'utf-8'
  $env:PYTHONUTF8 = '1'
  Say "   web: بنسخ الملفات..."
  New-Item -ItemType Directory -Force -Path $web | Out-Null
  $outWeb = & $pyUpd $copyTool --src $webSrc --dst $web --pending $pendFile --label web 2>&1
  $outWeb | ForEach-Object { Say ("   " + $_) }
  if ($LASTEXITCODE -ne 0) { throw "نسخ ملفات الويب فشل — في ملفات مش قادر أوصلها خالص." }
  $sumWeb = ($outWeb | Where-Object { "$_" -match '^SUMMARY ' } | Select-Object -Last 1)
  if ($sumWeb -and ("$sumWeb" -match 'pending=(\d+)')) { $pendingTotal += [int]$Matches[1] }

  # 3) الباك اند: بننقل القديم جانبًا وبعدين بنسخ الجديد بنفس الطريقة
  $env:PYTHONIOENCODING = 'utf-8'
  $env:PYTHONUTF8 = '1'
  Say "   backend: بناخد نسخة من القديم جانبًا وبعدين بنسخ الجديد فوقه ملف ملف"
  if (Test-Path -LiteralPath $backend) {
    try { Copy-Item -LiteralPath $backend -Destination $bkBackend -Recurse -Force -ErrorAction Stop; $backendBackedUp = $true }
    catch { Say "   تحذير: نسخة الباك اند القديم ما اتعملتش كاملة ($($_.Exception.Message))" }
  }
  $outBe = & $pyUpd $copyTool --src $backendSrc --dst $backend --pending $pendFile --label backend 2>&1
  $outBe | ForEach-Object { Say ("   " + $_) }
  if ($LASTEXITCODE -ne 0) { throw "فيه عملية من البرنامج لسه شغالة وماسكة ملفات الباك اند — قفلها وشغّل التحديث تاني." }
  $sumBe = ($outBe | Where-Object { "$_" -match '^SUMMARY ' } | Select-Object -Last 1)
  if ($sumBe -and ("$sumBe" -match 'pending=(\d+)')) { $pendingTotal += [int]$Matches[1] }

  # 4) الشل (main.js) — بنفس الطريقة، وبعدها نتأكد إن العلامة الجديدة موجودة فعلاً
  Say "   main.js: بنسخ الشل الجديد"
  $outApp = & $pyUpd $copyTool --src (Join-Path $upd 'resources\app') --dst (Join-Path $app 'resources\app') --pending $pendFile --label app 2>&1
  $outApp | ForEach-Object { Say ("   " + $_) }
  if ($LASTEXITCODE -ne 0) { throw "نسخ الشل فشل." }

  Say "   version: بنكتب رقم النسخة"
  try { Copy-Item -LiteralPath $verSrc -Destination (Join-Path $app 'version') -Force }
  catch { Set-Content -LiteralPath (Join-Path $app 'version') -Value $pkgVersion -NoNewline }

  # أيقونة ماهال: بتتحط جنب البرنامج، والاختصار على الديسكتوب بياخدها
  $icoSrc = Join-Path $upd 'Mahal.ico'
  if (-not (Test-Path -LiteralPath $icoSrc)) { $icoSrc = Join-Path (Split-Path -Parent $upd) 'Mahal.ico' }
  if (Test-Path -LiteralPath $icoSrc) {
    Copy-Item -LiteralPath $icoSrc -Destination (Join-Path $app 'Mahal.ico') -Force
    Say "   أيقونة ماهال: اتنقلت جنب البرنامج"
  }

  # مفيش START.cmd خلاص: البرنامج بيفتح من الأيقونة/الملف التنفيذي على طول. القديم بيتحوّل لـ.bak
  # (مش بيتمسح — أي حاجة قديمة بتتحفظ، وبياناتك ما بتتلمسش)
  $oldStart = Join-Path $app 'START.cmd'
  if (Test-Path -LiteralPath $oldStart) {
    try { Move-Item -LiteralPath $oldStart -Destination (Join-Path $app 'START.cmd.bak') -Force; Say "   START.cmd القديم اتحوّل لـ START.cmd.bak — مفيش شباك أسود" } catch {}
  }

  # مفيش أدوات تغيير نشاط: النشاط بيتحدد على شاشة الدخول، وأدوات الشل القديمة بتتشال لو موجودة
  foreach ($oldTool in @('تغيير-نوع-النشاط.cmd', 'اعادة-اختيار-النشاط.cmd', 'اعادة-اختيار-النشاط.txt')) {
    $tp = Join-Path $app $oldTool
    if (Test-Path -LiteralPath $tp) {
      try { Move-Item -LiteralPath $tp -Destination ($tp + '.bak') -Force; Say "   أداة النشاط القديمة اتحوّلت لـ.bak: $oldTool" } catch {}
    }
  }

  # تأكيد إن الويب اللي اتنسخ فعلاً هو نسخة الباكدج (مش نسخة قديمة سايبة)
  if ($pkgVersion) {
    Say "   بتأكد إن الويب بقى $pkgVersion..."
    $chunks = Join-Path $web '.next\static\chunks'
    $okWeb = $false
    if (Test-Path -LiteralPath $chunks) {
      $hit = Get-ChildItem -LiteralPath $chunks -Recurse -File -Filter '*.js' -ErrorAction SilentlyContinue |
        Select-String -SimpleMatch $pkgVersion -List -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($hit) { $okWeb = $true }
    }
    if (-not $okWeb) {
      if ($pendingTotal -gt 0) { Say "   $pendingTotal ملف لسه مقفول — الشل هيبدّله أول ما البرنامج يفتح" }
      else { throw "الويب اللي اتنسخ مش $pkgVersion — النسخ ما كمّلش." }
    }
    # الشل الجديد بيتعرف بعلامته (MAHAL-SPLASH-v1) مش برقم النسخة — الرقم بيتغير مع كل بناء
    $shellNow = Join-Path $app 'resources\app\main.js'
    if (-not (Select-String -LiteralPath $shellNow -SimpleMatch 'MAHAL-SPLASH-v1' -Quiet -ErrorAction SilentlyContinue)) { throw "الشل ما اتنسخش صح (مش لاقي علامة الشل الجديد MAHAL-SPLASH-v1 في main.js)." }
  }
} catch {
  $err = $_
  Bad "الاستبدال وقف: $($err.Exception.Message)"
  Say "   السطر: $($err.InvocationInfo.ScriptLineNumber) — العنصر: $($err.TargetObject)"
  Say "   برجّع الملفات القديمة زي ما كانت..."
  # الويب: بنرجّعه من النسخة الجانبية بس لو موجودة. لو كنا نسخنا فوق القديم (مفيش نسخة)
  # منمسحش حاجة خالص — أحسن ما نسيب المستخدم من غير ملفات.
  try {
    if ($bakWeb -and (Test-Path -LiteralPath $bakWeb)) {
      if (Test-Path -LiteralPath $web) { Remove-Item -LiteralPath $web -Recurse -Force -ErrorAction SilentlyContinue }
      Move-Item -LiteralPath $bakWeb -Destination $web -Force
    } elseif ($bakWebPre -and (Test-Path -LiteralPath $bakWebPre)) {
      $env:PYTHONIOENCODING = 'utf-8'
      $env:PYTHONUTF8 = '1'
      $outRbW = & $pyUpd $copyTool --src $bakWebPre --dst $web --pending $pendFile --label restore-web 2>&1
      $outRbW | ForEach-Object { Say ("   " + $_) }
    } else {
      Say "   الويب القديم ما كانش متنقل جانبًا — سايبه مكانه زي ما هو (مفيش ملف اتمسح)"
    }
  } catch { Say "   تحذير: رجوع ملفات الويب ما كملش ($($_.Exception.Message))" }
  # الباك اند: بنرجّعه بالنسخ فوق القديم، مش بالنقل (النقل بيفشل لو فيه ملف مفتوح)
  try {
    if ($backendBackedUp -and (Test-Path -LiteralPath $bkBackend)) {
      $env:PYTHONIOENCODING = 'utf-8'
      $env:PYTHONUTF8 = '1'
      $outRb = & $pyUpd $copyTool --src $bkBackend --dst $backend --pending $pendFile --label restore 2>&1
      $outRb | ForEach-Object { Say ("   " + $_) }
    }
  } catch { Say "   تحذير: رجوع الباك اند ما كملش ($($_.Exception.Message))" }
  $okWebRb = Test-Path -LiteralPath (Join-Path $app 'resources\web\server.js')
  $okBeRb = Test-Path -LiteralPath (Join-Path $app 'resources\backend\app\main.py')
  if ($okWebRb -and $okBeRb) {
    Ok "النسخة القديمة رجعت كاملة (ويب + باك اند) — البرنامج هيفتح على النسخة القديمة"
  } else {
    Bad "الرجوع ما كملش — متفتحش البرنامج دلوقتي."
    Say "   شغّل UPDATE.cmd تاني كمسؤول (كليك يمين → Run as administrator)."
    if ($bakWeb) { Say "   نسخة الويب القديمة: $bakWeb" }
    if ($bkBackend) { Say "   نسخة الباك اند القديمة: $bkBackend" }
  }
  Say ""
  Say "   السبب الغالب: فيه عملية من البرنامج لسه شغالة وماسكة الملفات (python.exe أو MAM ERP.exe)."
  Say "   الخطوات: افتح Task Manager → اقفل أي MAM ERP و python اللي من فولدر البرنامج،"
  Say "   أو أعد تشغيل الويندوز، وبعدين شغّل UPDATE.cmd تاني."
  Say "   بياناتك ما اتلمستش — فيه نسخة احتياطية في %APPDATA%\Mahal\backups"
  if ($err.Exception -is [System.UnauthorizedAccessException]) {
    Say "   المشكلة صلاحيات: كليك يمين على UPDATE.cmd → Run as administrator."
  }
  Finish 4
}
$mainJs = Join-Path $backend 'app\main.py'
$versDir = Join-Path $backend 'alembic\versions'
if (-not (Test-Path $mainJs) -or -not (Test-Path $versDir)) { Bad "الباك إند ما اتنسخش صح."; Finish 5 }
if (-not (Get-ChildItem -Path $versDir -Filter '*.py' -File -ErrorAction SilentlyContinue)) { Bad "ملفات الترقية مش موجودة."; Finish 5 }
if ($pendingTotal -gt 0) { Ok "الملفات اتستبدلت — و$pendingTotal ملف مقفول هيتبدّل أول ما البرنامج يفتح" } else { Ok "الملفات اتستبدلت" }

# ---------- 6) الاختصار + تشغيل ----------
Say ""
Say "[6/6] الاختصار على الديسكتوب وبفتح البرنامج..."
try {
  $sh2 = New-Object -ComObject WScript.Shell
  $desk = [Environment]::GetFolderPath('Desktop')
  $exe2 = Join-Path $app 'MAM ERP.exe'
  $ico2 = Join-Path $app 'Mahal.ico'
  $iconLoc = if (Test-Path -LiteralPath $ico2) { $ico2 + ',0' } else { $exe2 + ',0' }
  $names = @('Mahal.lnk', ((-join([char]0x645,[char]0x62D,[char]0x644)) + '.lnk'), 'MAM ERP.lnk')
  $made = $false
  foreach ($n in $names) {
    $p2 = Join-Path $desk $n
    if (Test-Path -LiteralPath $p2) {
      $sc = $sh2.CreateShortcut($p2)
      $sc.TargetPath = $exe2
      $sc.WorkingDirectory = $app
      $sc.IconLocation = $iconLoc
      $sc.Save()
      $made = $true
    }
  }
  if (-not $made) {
    $sc = $sh2.CreateShortcut((Join-Path $desk 'Mahal.lnk'))
    $sc.TargetPath = $exe2
    $sc.WorkingDirectory = $app
    $sc.IconLocation = $iconLoc
    $sc.Save()
  }
  Ok "الاختصار على الديسكتوب: أيقونة ماهال، وبيفتح البرنامج على طول من غير أي شباك أسود"
} catch {
  Say "   تحذير: تعذّر تعديل الاختصار ($($_.Exception.Message)) — البرنامج شغال عادي"
}
try { Start-Process -FilePath (Join-Path $app 'MAM ERP.exe') -WorkingDirectory $app } catch { Bad "ماقدرتش أفتح البرنامج لوحده — افتحه من الفولدر: $app" }
if (Test-Path -LiteralPath $bakWeb) { Say "   نسخة الملفات القديمة محفوظة لو حصلت مشكلة: $bakWeb" }

$verNow = ''
try { $verNow = (Get-Content (Join-Path $app 'version') -Raw).Trim() } catch {}
Say ""
Say "=========================================="
Say "   تم التحديث — $(if ($verNow) { $verNow } else { $pkgVersion })"
Say "   النسخة اللي اتكتبت: $verNow"
Say "   الملف: $(Join-Path $app 'version')"
Say "=========================================="
Say "أول تشغيل بس: لو بياناتك في الفولدر القديم، البرنامج بينسخها لوحده"
Say "لـ %APPDATA%\Mahal، والأصل بيفضل مكانه."
Finish 0
