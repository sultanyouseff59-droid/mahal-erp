#!/bin/bash
# بناء باكدج تحديث (زيل صغير فيه UPDATE.cmd + update.ps1 + update/).
# الاستخدام: ./build-update.sh <release-dir> <version> [outzip]
#   release-dir: فولدر فيه resources/web و resources/backend و resources/app/main.js
#   version:     زي v10.12.53-r207
# الفحص الإلزامي (pack-check) بيشتغل على الزيل قبل ما يخلص — لو فشل، مفيش ملف.
set -euo pipefail
SRC="${1:?usage: build-update.sh RELEASE_DIR VERSION [OUTZIP]}"
VER="${2:?usage: build-update.sh RELEASE_DIR VERSION [OUTZIP]}"
OUT="${3:-/tmp/Mahal-Update-$VER.zip}"
KIT="$(cd "$(dirname "$0")" && pwd)"
WORK="/tmp/updpkg-$VER"

[ -f "$SRC/resources/app/main.js" ] || { echo "مفيش $SRC/resources/app/main.js"; exit 1; }
[ -d "$SRC/resources/web" ] || { echo "مفيش $SRC/resources/web"; exit 1; }
[ -d "$SRC/resources/backend" ] || { echo "مفيش $SRC/resources/backend"; exit 1; }

rm -rf "$WORK" && mkdir -p "$WORK/update/resources/app"
cp "$KIT/update-package/UPDATE.cmd" "$WORK/UPDATE.cmd"
cp "$KIT/update-package/update.ps1" "$WORK/update.ps1"
cp "$KIT/update-package/اقرأني-التحديث.txt" "$WORK/اقرأني-التحديث.txt"
cp "$KIT/update-package/files_copy.py" "$WORK/update/files_copy.py"
cp -r "$SRC/resources/web" "$WORK/update/resources/web"
cp -r "$SRC/resources/backend" "$WORK/update/resources/backend"
cp "$SRC/resources/app/main.js" "$WORK/update/resources/app/main.js"
printf '%s' "$VER" > "$WORK/update/version"

# مخلفات بايثون
find "$WORK" \( -name '__pycache__' -type d \) -prune -exec rm -rf {} +
find "$WORK" -name '*.pyc' -delete
find "$WORK" -name '*.db' -delete
rm -rf "$WORK/update/resources/backend/backups"

# .ps1 لازم BOM — نضيفه لو ناقص (pack-check هو الحكم في الآخر)
if [ "$(head -c3 "$WORK/update.ps1" | od -An -tx1 | tr -d ' \n')" != "efbbbf" ]; then
  printf '\xEF\xBB\xBF' > "$WORK/.bom" && cat "$WORK/update.ps1" >> "$WORK/.bom" && mv "$WORK/.bom" "$WORK/update.ps1"
  echo "== BOM اتضاف على update.ps1"
fi

# .cmd لازم يبقى من غير BOM
if [ "$(head -c3 "$WORK/UPDATE.cmd" | od -An -tx1 | tr -d ' \n')" = "efbbbf" ]; then
  tail -c +4 "$WORK/UPDATE.cmd" > "$WORK/.nobom" && mv "$WORK/.nobom" "$WORK/UPDATE.cmd"
  echo "== BOM اتشال من UPDATE.cmd"
fi

rm -f "$OUT"
( cd "$WORK" && zip -qr -9 "$OUT" UPDATE.cmd update.ps1 اقرأني-التحديث.txt update )

echo "== pack-check"
"$KIT/pack-check.sh" "$OUT"
stat -c 'size=%s' "$OUT"
sha256sum "$OUT"
echo "== $OUT جاهز"
