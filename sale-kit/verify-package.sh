#!/bin/bash
# فحص الباكدج النهائي نفسه (مش الشجرة): الشِل، النضافة، وموانع الحلقة.
# الاستخدام: ./verify-package.sh <zip> <version like v10.12.53-r204>
set -uo pipefail
ZIP="${1:?usage: verify-package.sh <zip> <version>}"; VER="${2:?}"
FAIL=0
MAIN=$(unzip -p "$ZIP" 'app95/resources/app/main.js' 2>/dev/null)
[ -z "$MAIN" ] && MAIN=$(unzip -p "$ZIP" '*/resources/app/main.js' 2>/dev/null)
if [ -z "$MAIN" ]; then echo "FAIL: main.js مش موجود جوه الـzip"; exit 1; fi
echo "main.js bytes: ${#MAIN}"
grep -q "SHELL_BUILD = \"$VER\"" <<<"$MAIN" && echo "OK   SHELL_BUILD = $VER" || { echo "FAIL SHELL_BUILD: $(grep -o 'SHELL_BUILD = \"[^\"]*\"' <<<"$MAIN" | head -1)"; FAIL=1; }
grep -q "ELECTRON_RUN_AS_NODE" <<<"$MAIN" && echo "OK   web runs with ELECTRON_RUN_AS_NODE" || { echo "FAIL: مفيش ELECTRON_RUN_AS_NODE — الويب هيقوم كشِل تاني"; FAIL=1; }
grep -q "requestSingleInstanceLock" <<<"$MAIN" && echo "OK   single instance lock" || { echo "FAIL: مفيش single instance lock"; FAIL=1; }
grep -q "mine" <<<"$MAIN" && grep -q "notcontains" <<<"$MAIN" && echo "OK   stale-kill excludes own PIDs" || { echo "FAIL: stale-kill بيقتل ولاده"; FAIL=1; }
grep -q "sys.path.insert(0,os.getcwd())" <<<"$MAIN" && grep -q "run_module('app.cli'" <<<"$MAIN" && echo "OK   seed runs with backend dir on sys.path (Windows _pth fix)" || { echo "FAIL: seed لسه -m app.cli (هيفشل على ويندوز نضيف)"; FAIL=1; }
grep -q "users after seed" <<<"$MAIN" && echo "OK   boot fails loudly if no user was created" || { echo "FAIL: مفيش بوابة مستخدم بعد البذرة"; FAIL=1; }
python3 - "$ZIP" <<'PY' || FAIL=1
import sys, zipfile
z=zipfile.ZipFile(sys.argv[1]); names=z.namelist()
bad=[n for n in names if n.endswith('.db') or n.endswith('.db-wal') or '__pycache__' in n or n.endswith('.pyc') or '/backups/' in n]
print("files:", len(names), "| db/pyc/pycache/backups:", len(bad))
if bad: print("FAIL leftovers:", bad[:5]); sys.exit(1)
print("OK   no db, no pycache, no backups")
PY
[ "$FAIL" = "0" ] && echo "VERIFY PASS" || echo "VERIFY FAILED"
exit $FAIL
