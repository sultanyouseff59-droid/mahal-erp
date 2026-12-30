#!/bin/bash
# بناء نسخة العميل + بوابة الإصدار + التقسيم. الاستخدام: ./package-release.sh r201
set -euo pipefail
V="${1:?usage: package-release.sh rNNN}"
REPO=/workspace/mahal
MB=/tmp/mb
KIT=$REPO/sale-kit
WORK=/tmp/release-$V

echo "== 1) label + build"
sed -i "s/v10.12.53-r[0-9]*/v10.12.53-$V/" "$REPO/src/lib/build.ts" "$REPO/backend/app/__init__.py"
rsync -a --delete "$REPO/src/" "$MB/src/"
(cd "$MB" && npx next build > "/tmp/build-$V.log" 2>&1) || { tail -20 "/tmp/build-$V.log"; exit 1; }

echo "== 2) assemble"
rm -rf "$WORK" && mkdir -p "$WORK/app95"
cat /downloads/MAM-ERP-Setup-10.12.40-r95.part* > /tmp/setup95.exe
rm -rf /tmp/full95 && mkdir /tmp/full95 && 7z x -y -o/tmp/full95 /tmp/setup95.exe >/dev/null
cp -r /tmp/full95/. "$WORK/app95/"
cd "$WORK/app95" && rm -rf '$PLUGINSDIR' resources/web resources/backend first-run.cmd
mkdir -p resources/web && cp -r "$MB/.next/standalone/." resources/web/
mkdir -p resources/web/.next && cp -r "$MB/.next/static" resources/web/.next/static && cp -r "$MB/public" resources/web/public
cp -r "$REPO/backend" resources/backend
find resources/backend -name __pycache__ -type d -prune -exec rm -rf {} + ; find resources/backend -name '*.pyc' -delete
rm -f resources/backend/*.db; rm -rf resources/backend/backups
cp "$REPO/desktop-shell/main-win.js" resources/app/main.js
cp "$KIT/profile.txt" . ; cp "$KIT/activity.txt" . ; cp "$REPO/public/brand/mahal.ico" Mahal.ico ; cp "$KIT/README-first.txt" . ; cp "$KIT/README.txt" . 2>/dev/null || true
echo "v10.12.53-$V" > version

echo "== 3a) pack-check (ترميز .ps1/.cmd + مخلفات بايثون) — لازم PASS"
"$KIT/pack-check.sh" "$WORK/app95" | tee "/tmp/packcheck-$V.txt"
grep -q "PACKCHECK PASS" "/tmp/packcheck-$V.txt" || { echo "PACKCHECK FAILED — مفيش رفع"; exit 1; }

echo "== 3) release gate (لازم GATE PASS)"
node "$KIT/release-gate.js" "$WORK/app95" | tee "/tmp/gate-$V.txt"
grep -q "GATE PASS" "/tmp/gate-$V.txt" || { echo "GATE FAILED — مفيش رفع"; exit 1; }

echo "== 4) zip + split"
cd "$WORK" && rm -f "/tmp/Mahal-Client-$V.zip"
zip -qr -1 "/tmp/Mahal-Client-$V.zip" app95
"$KIT/pack-check.sh" "/tmp/Mahal-Client-$V.zip" || { echo "PACKCHECK FAILED على الزيل — مفيش تقسيم/رفع"; exit 1; }
rm -rf "/tmp/parts-$V" && mkdir "/tmp/parts-$V" && cd "/tmp/parts-$V"
split -b 20971520 -d -a 1 "/tmp/Mahal-Client-$V.zip" "Mahal-Client-$V.part"
sha256sum "/tmp/Mahal-Client-$V.zip"
for f in Mahal-Client-$V.part*; do printf "%s %s %s\n" "$f" "$(stat -c%s "$f")" "$(sha256sum "$f" | cut -d' ' -f1)"; done
echo "== parts in /tmp/parts-$V — رفعها على الدرايف وحدّث Mahal-Setup.cmd بالبصمات والـids"
