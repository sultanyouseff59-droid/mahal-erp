#!/bin/bash
# فحص إلزامي قبل أي رفع: ترميز سكربتات ويندوز + مخلفات بايثون.
# الاستخدام: ./pack-check.sh DIR_or_ZIP
# القواعد:
#   1) كل .ps1 يبدأ بـ EF BB BF (UTF-8 with BOM) — PowerShell 5.1 بيقرا غير كده كـANSI
#   2) كل .cmd/.bat من غير BOM (cmd بيكسر أول سطر لو فيه BOM)
#   3) مفيش __pycache__ ولا *.pyc
set -uo pipefail
SRC="${1:?usage: pack-check.sh DIR_or_ZIP}"
FAIL=0
TMP=""
if [ -d "$SRC" ]; then
  ROOT="$SRC"
else
  command -v unzip >/dev/null 2>&1 || { echo "PACKCHECK ERROR: unzip مش موجود"; exit 2; }
  TMP=$(mktemp -d) || exit 2
  unzip -q "$SRC" -d "$TMP" || { echo "PACKCHECK ERROR: فك الضغط فشل: $SRC"; exit 2; }
  ROOT="$TMP"
fi
cleanup() { [ -n "$TMP" ] && rm -rf "$TMP"; }
trap cleanup EXIT

bom() { head -c 3 "$1" 2>/dev/null | od -An -tx1 | tr -d ' \n'; }

PS1=0; CMD=0
while IFS= read -r -d '' f; do
  PS1=$((PS1+1))
  b=$(bom "$f")
  if [ "$b" != "efbbbf" ]; then
    echo "FAIL ps1-no-bom: ${f#$ROOT/}  (أول 3 بايت: $b)"
    FAIL=1
  fi
done < <(find "$ROOT" -type f -iname '*.ps1' -print0)

while IFS= read -r -d '' f; do
  CMD=$((CMD+1))
  b=$(bom "$f")
  if [ "$b" = "efbbbf" ]; then
    echo "FAIL cmd-has-bom: ${f#$ROOT/}"
    FAIL=1
  fi
done < <(find "$ROOT" -type f \( -iname '*.cmd' -o -iname '*.bat' \) -print0)

# 4) أنماط Copy-Item الخطرة (wildcard لوجهة مش موجودة / نسخ بدون -LiteralPath)
PS1LIST=()
while IFS= read -r -d '' f; do PS1LIST+=("$f"); done < <(find "$ROOT" -type f -iname '*.ps1' -print0)
if [ "${#PS1LIST[@]}" -gt 0 ]; then
  KITDIR="$(cd "$(dirname "$0")" && pwd)"
  if ! python3 "$KITDIR/ps1-lint.py" "${PS1LIST[@]}"; then FAIL=1; fi
fi

PYC=$(find "$ROOT" \( -name '__pycache__' -o -name '*.pyc' \) | wc -l)
if [ "$PYC" -ne 0 ]; then
  echo "FAIL pycache: $PYC مدخل (__pycache__ أو .pyc)"
  find "$ROOT" \( -name '__pycache__' -o -name '*.pyc' \) | head -5 | sed "s|$ROOT/|  مثال: |"
  FAIL=1
fi

if [ "$FAIL" -eq 0 ]; then
  echo "PACKCHECK PASS ps1=$PS1 cmd=$CMD pycache=0"
  exit 0
fi
echo "PACKCHECK FAILED — مفيش رفع"
exit 1
