# ماهال — فحص: أي نسخة شغالة فعلاً؟ (بيقرا فقط، مابيغيرش حاجة)
$ErrorActionPreference = 'SilentlyContinue'
$out = Join-Path $env:USERPROFILE 'Desktop\Mahal-check.txt'
$script:lines = @()
function L($s) { $script:lines += [string]$s }

L "Mahal check - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
L ""

L "== 1) العمليات الشغالة =="
Get-Process -Name 'MAM ERP' | ForEach-Object { L ("proc: " + $_.Path + "  (pid " + $_.Id + ")") }
Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='node.exe' or Name='MAM ERP.exe'" | ForEach-Object {
  L ("cmd : " + $_.Name + "  |  " + $_.CommandLine)
}

L ""
L "== 2) اختصارات الديسكتوب =="
$ws = New-Object -ComObject WScript.Shell
Get-ChildItem -LiteralPath (Join-Path $env:USERPROFILE 'Desktop') -Filter '*.lnk' -File | ForEach-Object {
  $sc = $ws.CreateShortcut($_.FullName)
  L ("lnk : " + $_.Name + "  ->  " + $sc.TargetPath)
}

L ""
L "== 3) كل فولدرات البرنامج ونسخها =="
$roots = @(
  (Join-Path $env:USERPROFILE 'Desktop'),
  (Join-Path $env:USERPROFILE 'Downloads'),
  (Join-Path $env:LOCALAPPDATA 'Programs')
)
$apps = @()
foreach ($r in $roots) {
  if (-not (Test-Path -LiteralPath $r)) { continue }
  Get-ChildItem -LiteralPath $r -Filter 'MAM ERP.exe' -Recurse -File | ForEach-Object {
    $d = $_.Directory.FullName
    if ($apps -notcontains $d) { $apps += $d }
  }
}
if ($apps.Count -eq 0) { L "مفيش أي فولدر فيه MAM ERP.exe في الأماكن المعتادة." }

foreach ($a in $apps) {
  L ""
  L ("app : " + $a)
  $vf = Join-Path $a 'version'
  if (Test-Path -LiteralPath $vf) { L ("   version file : " + ((Get-Content -LiteralPath $vf -Raw).Trim())) }
  else { L "   version file : مش موجود" }

  $ch = Join-Path $a 'resources\web\.next\static\chunks'
  $hits = @()
  if (Test-Path -LiteralPath $ch) {
    Get-ChildItem -LiteralPath $ch -Recurse -File -Filter '*.js' | ForEach-Object {
      $m = Select-String -LiteralPath $_.FullName -Pattern 'v10\.12\.53-r[0-9a-z]+' -AllMatches
      foreach ($x in $m.Matches) { if ($hits -notcontains $x.Value) { $hits += $x.Value } }
    }
  }
  if ($hits.Count -gt 0) { L ("   web build    : " + ($hits -join ' , ')) } else { L "   web build    : مش لاقي (مفيش resources\web\.next\static\chunks)" }

  $sh = Join-Path $a 'resources\app\main.js'
  if (Test-Path -LiteralPath $sh) {
    $sm = Select-String -LiteralPath $sh -Pattern 'SHELL_BUILD\s*=\s*"([^"]+)"' -AllMatches
    if ($sm -and $sm.Matches.Count -gt 0) { L ("   shell        : " + $sm.Matches[0].Groups[1].Value) }
    else { L "   shell        : مفيش SHELL_BUILD" }
  } else { L "   shell        : مفيش resources\app\main.js" }

  $bk = Get-ChildItem -LiteralPath (Join-Path $a 'resources') -Directory -Filter '*.old-*'
  foreach ($b in $bk) { L ("   نسخة قديمة   : " + $b.Name) }
}

L ""
L "== 4) بيانات البرنامج =="
foreach ($p in @((Join-Path $env:APPDATA 'Mahal'), (Join-Path $env:APPDATA 'mam-erp-desktop'))) {
  if (Test-Path -LiteralPath $p) {
    $db = Join-Path $p 'data\mam.db'
    $sz = ''
    if (Test-Path -LiteralPath $db) { $sz = [string]([math]::Round((Get-Item -LiteralPath $db).Length / 1MB, 2)) + ' MB' }
    L ("data: " + $p + "   mam.db: " + $(if ($sz) { $sz } else { 'مش موجود' }))
  }
}

L ""
$script:lines | Out-File -FilePath $out -Encoding UTF8
Write-Host ""
Write-Host "  =========================================="
Write-Host "   الفحص خلص - الملف اتكتب هنا:"
Write-Host "   $out"
Write-Host "  =========================================="
Write-Host ""
Write-Host "   ابعت الملف ده زي ما هو."
Write-Host ""
Read-Host "   دوس Enter لما تخلص"
