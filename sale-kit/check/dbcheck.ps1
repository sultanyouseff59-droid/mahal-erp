# ماهال — فحص قواعد البيانات (قراءة فقط، ما بيغيرش أي حاجة)
$ErrorActionPreference = 'SilentlyContinue'
$out = Join-Path $env:USERPROFILE 'Desktop\Mahal-dbcheck.txt'
$lines = @()
function L($s) { $script:lines += [string]$s }

L "Mahal DB check - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
L ""

# 1) فولدر البرنامج: من العملية الشغالة الأول، وبعدين بحث
$app = $null
$proc = Get-Process -Name 'MAM ERP' | Select-Object -First 1
if ($proc -and $proc.Path) { $app = Split-Path -Parent $proc.Path }
if (-not $app) {
  foreach ($r in @((Join-Path $env:USERPROFILE 'Desktop'), (Join-Path $env:USERPROFILE 'Downloads'), (Join-Path $env:LOCALAPPDATA 'Programs'))) {
    if (-not (Test-Path -LiteralPath $r)) { continue }
    $hit = Get-ChildItem -LiteralPath $r -Filter 'MAM ERP.exe' -Recurse -File | Select-Object -First 1
    if ($hit) { $app = $hit.Directory.FullName; break }
  }
}
L ("app folder: " + $(if ($app) { $app } else { 'مش لاقيه' }))

$py = $null
if ($app) {
  $cand = Join-Path $app 'resources\python\python.exe'
  if (Test-Path -LiteralPath $cand) { $py = $cand }
}
if (-not $py) {
  $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
  if ($cmd) { $py = $cmd.Source }
}
L ("python: " + $(if ($py) { $py } else { 'مش لاقي python' }))
L ""

# 2) ملفات القواعد
$dbs = @()
foreach ($p in @((Join-Path $env:APPDATA 'Mahal\data'), (Join-Path $env:APPDATA 'mam-erp-desktop\data'))) {
  if (-not (Test-Path -LiteralPath $p)) { L ("فولدر مش موجود: " + $p); continue }
  L ("فولدر: " + $p)
  Get-ChildItem -LiteralPath $p -Filter '*.db' -File | ForEach-Object { $dbs += $_.FullName; L ("   " + $_.Name + "   " + [math]::Round($_.Length / 1MB, 2) + " MB") }
}
L ""

if (-not $py -or $dbs.Count -eq 0) {
  L "مفيش قاعدة أو مفيش python — مافيش تفاصيل."
} else {
  $pyfile = Join-Path $env:TEMP 'mahal_dbcheck.py'
  $code = @'
import json, sqlite3, sys, os, datetime

for p in sys.argv[1:]:
    print("== " + p)
    if not os.path.exists(p):
        print("   missing")
        continue
    st = os.stat(p)
    print("   size: %.2f MB   mtime: %s" % (st.st_size / 1048576.0, datetime.datetime.fromtimestamp(st.st_mtime)))
    try:
        c = sqlite3.connect("file:" + p + "?mode=ro", uri=True)
    except Exception as e:
        print("   open error: " + str(e))
        continue

    def one(q):
        try:
            return c.execute(q).fetchone()[0]
        except Exception as e:
            return "ERR:" + str(e)[:40]

    print("   alembic: %s" % one("select version_num from alembic_version"))
    for t in ("sales_invoices", "sales_payments", "purchase_invoices", "purchase_orders",
              "products", "product_variants", "customers", "suppliers", "journal_entries",
              "stock_moves", "expenses", "users", "warehouses"):
        print("   %-20s %s" % (t, one("select count(*) from " + t)))
    try:
        print("   companies: %s" % (c.execute("select id,code,name,display_name from companies").fetchall(),))
    except Exception as e:
        print("   companies: ERR " + str(e)[:60])
    try:
        rows = c.execute("select key, substr(value,1,60) from app_settings limit 15").fetchall()
        if rows:
            print("   app_settings:")
            for k, v in rows:
                print("      %s = %s" % (k, v))
    except Exception:
        pass
    c.close()
    print("")
'@
  Set-Content -LiteralPath $pyfile -Value $code -Encoding ASCII
  L "== تفاصيل القواعد =="
  $res = & $py $pyfile @dbs 2>&1
  foreach ($r in $res) { L $r }
}

L ""
$lines | Out-File -FilePath $out -Encoding UTF8
Write-Host ""
Write-Host "  =========================================="
Write-Host "   الفحص خلص - الملف:"
Write-Host "   $out"
Write-Host "  =========================================="
Write-Host ""
foreach ($l in $lines) { Write-Host $l }
Write-Host ""
Read-Host "   دوس Enter لما تخلص"
