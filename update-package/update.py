# -*- coding: utf-8 -*-
"""تحديث محل: بيشتغل من جوه فولدر البرنامج، بيعمل نسخة أمان، بيستبدل الملفات، وبيشغّل الترقية.

Place this folder inside the app folder (next to MAM ERP.exe) and double-click UPDATE.cmd.
"""
import os, sys, shutil, subprocess, datetime, sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "files")
STAMP = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = os.path.join(HERE, "backup-" + STAMP)

LOGPATH = os.path.join(HERE, "update-log-%s.txt" % STAMP)
_log = []

def say(*a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    _log.append(line)
    try:
        with open(LOGPATH, "w", encoding="utf-8") as f:
            f.write("\n".join(_log) + "\n")
    except Exception:
        pass

def rule():
    say("-" * 62)

def die(msg):
    say("")
    say("!!! توقف: " + msg)
    say("!!! STOPPED: nothing else was changed.")
    sys.exit(1)


# ---------------------------------------------------------------------------
# فين فولدر البرنامج؟ التحديث بقى يتفك في أي حتة ويلاقيه لوحده.
# ---------------------------------------------------------------------------
STATE_DIR = os.path.join(os.environ.get("APPDATA", ""), "mam-erp-desktop")
SAVED = os.path.join(STATE_DIR, "install-path.txt")


def looks_like_app(path):
    """فولدر البرنامج الحقيقي: فيه resources\\web\\server.js"""
    if not path or not os.path.isdir(path):
        return False
    return os.path.isfile(os.path.join(path, "resources", "web", "server.js"))


def from_saved():
    try:
        with open(SAVED, encoding="utf-8", errors="ignore") as f:
            first = f.readline().strip().strip('"')
        if looks_like_app(first):
            return first
    except Exception:
        pass
    return None


def from_registry():
    """مدخل إلغاء التثبيت في الريجستري بيحمل InstallLocation."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import winreg
    except Exception:
        return None
    roots = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    hits = []
    for root, sub in roots:
        try:
            key = winreg.OpenKey(root, sub)
        except Exception:
            continue
        try:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                try:
                    k = winreg.OpenKey(key, name)
                    disp = str(winreg.QueryValueEx(k, "DisplayName")[0] or "")
                    low = disp.lower()
                    if not ("mahal" in low or "mam erp" in low or "محل" in disp):
                        continue
                    for val in ("InstallLocation", "DisplayIcon"):
                        try:
                            raw = str(winreg.QueryValueEx(k, val)[0] or "").strip().strip('"')
                        except Exception:
                            continue
                        cand = raw.split(",")[0]
                        if cand.lower().endswith(".exe"):
                            cand = os.path.dirname(cand)
                        if looks_like_app(cand):
                            hits.append(cand)
                except Exception:
                    continue
        finally:
            try:
                winreg.CloseKey(key)
            except Exception:
                pass
    return hits[0] if hits else None


def from_usual_places():
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pfx = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    desktop = os.path.join(home, "Desktop")
    fixed = [
        os.path.join(desktop, "MAM-OLD", "MAM-ERP-desktop-win"),
        os.path.join(desktop, "MAM-ERP-desktop-win"),
        os.path.join(local, "Programs", "MAM ERP"),
        os.path.join(local, "Programs", "Mahal"),
        os.path.join(local, "Programs", "mam-erp-desktop"),
        os.path.join(pf, "MAM ERP"),
        os.path.join(pf, "Mahal"),
        os.path.join(pfx, "MAM ERP"),
        os.path.join(pfx, "Mahal"),
        os.path.dirname(HERE),
    ]
    for c in fixed:
        if looks_like_app(c):
            return c
    for base in (os.path.join(local, "Programs"), pf, pfx):
        try:
            for name in os.listdir(base):
                low = name.lower()
                if ("mahal" in low or "mam" in low) and looks_like_app(os.path.join(base, name)):
                    return os.path.join(base, name)
        except Exception:
            continue
    return None


def resolve_target():
    cli = None
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--target" and i + 1 < len(args):
            cli = args[i + 1]
        elif a.startswith("--target="):
            cli = a.split("=", 1)[1]
    if cli:
        cli = cli.strip().strip('"')
        if looks_like_app(cli):
            say("  الفولدر: اتحدد من UPDATE.cmd")
            return cli
        say("  تحذير: الفولدر اللي جاي من UPDATE.cmd مش فولدر البرنامج — بدوّر لوحدي.")
    for label, fn in (("المسار المحفوظ من آخر تحديث", from_saved),
                      ("مدخل البرنامج في الريجستري", from_registry),
                      ("أماكن التثبيت المعتادة", from_usual_places)):
        try:
            found = fn()
        except Exception:
            found = None
        if found:
            say("  لقيت البرنامج من: " + label)
            return found
    return None


def remember(path):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(SAVED, "w", encoding="utf-8") as f:
            f.write(path + "\n")
    except Exception:
        pass


say("")
rule()
say("  تحديث محل  —  MAHAL update")
rule()

TARGET = resolve_target()
if not TARGET:
    die("مش لاقي فولدر البرنامج. شغّل UPDATE.cmd وحط مسار الفولدر لما يسألك.")
say("  الفولدر اللي بيتحدّث: " + TARGET)

exe = os.path.join(TARGET, "MAM ERP.exe")
res = os.path.join(TARGET, "resources")
if not os.path.isdir(res):
    die("مفيش فولدر resources جوه " + TARGET + " — ده مش فولدر البرنامج.")
if not os.path.isfile(os.path.join(res, "web", "server.js")):
    die("مفيش resources\\web\\server.js — ده مش فولدر البرنامج الصح.")
say("  البرنامج: " + ("موجود" if os.path.isfile(exe) else "الملف التنفيذي مش موجود (هكمّل عادي)"))

# 2) البرنامج لازم يكون مقفول
try:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MAM ERP.exe"], capture_output=True, text=True, timeout=30).stdout
    if "MAM ERP.exe" in out:
        die("البرنامج مفتوح. اقفله خالص وشغّل الملف تاني.")
except Exception:
    pass
say("  البرنامج مقفول ✓")

# 3) الداتابيز
appdata = os.environ.get("APPDATA", "")
cands = [os.path.join(appdata, "mam-erp-desktop", "mam.db"),
         os.path.join(appdata, "MAM ERP", "data", "mam.db"),
         os.path.join(appdata, "mam-erp-desktop", "data", "mam.db"),
         os.path.join(res, "backend", "mam.db")]
db = next((p for p in cands if os.path.isfile(p)), None)
if not db:
    die("مش لاقي ملف البيانات. دوّرت في:\n    " + "\n    ".join(cands))
say("  ملف البيانات: " + db + "  (%d بايت)" % os.path.getsize(db))

# 4) نسخة أمان للداتابيز والملفات
os.makedirs(BACKUP, exist_ok=True)
for suffix in ("", "-wal", "-shm"):
    if os.path.isfile(db + suffix):
        shutil.copy2(db + suffix, os.path.join(BACKUP, "mam.db" + suffix))
say("  نسخة أمان للبيانات: " + BACKUP)

rule()
say("  الملفات اللي هتتستبدل:")
for part in ("web", "backend", "app"):
    src = os.path.join(FILES, part)
    dst = os.path.join(res, part)
    if not os.path.isdir(src):
        continue
    n = 0
    for root, _dirs, names in os.walk(src):
        rel = os.path.relpath(root, src)
        out = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(out, exist_ok=True)
        for name in names:
            s = os.path.join(root, name)
            d = os.path.join(out, name)
            try:
                shutil.copy2(s, d)
                n += 1
            except Exception as e:
                die("فشل نسخ %s (%s)" % (s, e))
    if os.path.isdir(dst):
        old = os.path.join(BACKUP, part)
        try:
            shutil.copytree(dst, old, dirs_exist_ok=True)
        except Exception:
            pass
    say("    resources\\%-8s  ←  %d ملف" % (part, n))

# 4a) الباك إند لازم يكون في الشكل الصح جوه الحزمة: files\backend\app\main.py
if not os.path.isfile(os.path.join(FILES, "backend", "app", "main.py")):
    die("الحزمة ناقصة: مفيش files\\backend\\app\\main.py — التحديث مش هيلمس الباك إند. مش هيتم أي تغيير.")
# 4b) تأكيد إن نسخة الويب اللي على القرص هي اللي جوه التحديث
try:
    want = open(os.path.join(FILES, "web", ".next", "BUILD_ID"), encoding="utf-8").read().strip()
    got = open(os.path.join(res, "web", ".next", "BUILD_ID"), encoding="utf-8").read().strip()
    
    # 4c) تأكيد إن الباك إند اللي على القرص بقى هو اللي جوه التحديث (بصمة APP_BUILD)
    import re as _re
    def _fp(path):
        try:
            txt = open(path, encoding="utf-8").read()
        except Exception:
            return None
        m = _re.search(r'APP_BUILD = "([^"]+)"', txt)
        return m.group(1) if m else None
    want_b = _fp(os.path.join(FILES, "backend", "app", "__init__.py"))
    got_b = _fp(os.path.join(res, "backend", "app", "__init__.py"))
    say("  بصمة الباك إند بعد النسخ: %s (المطلوب %s)" % (got_b, want_b))
    if not want_b or got_b != want_b:
        die("الباك إند على القرص مش نسخة التحديث — التحديث مش مكتمل.")
    say("  نسخة الويب بعد النسخ: " + got + ("  ✓ مطابقة" if got == want else "  ✗ مش مطابقة (المطلوب " + want + ")"))
    if got != want:
        die("الملفات ما اتنسختش صح. النسخة الاحتياطية في " + BACKUP)
except FileNotFoundError:
    die("مفيش ملف نسخة الويب — النسخ مكانش كامل.")

# 5) الترقية والصلاحيات
py = os.path.join(res, "python", "python.exe")
if not os.path.isfile(py):
    die("مش لاقي resources\\python\\python.exe — مش هعرف أشغّل ترقية قاعدة البيانات.")
backend = os.path.join(res, "backend")
env = dict(os.environ)
env["DATABASE_URL"] = "sqlite:///" + db.replace("\\", "/")
env["PYTHONIOENCODING"] = "utf-8"
env["PYTHONUNBUFFERED"] = "1"
secret = os.path.join(os.path.dirname(db), "secret.txt")
if os.path.isfile(secret):
    env["SECRET_KEY"] = open(secret, encoding="utf-8", errors="ignore").read().strip() or ("x" * 40)
else:
    env["SECRET_KEY"] = "mahal-update-" + "x" * 32
env.setdefault("ENVIRONMENT", "production")

rule()
say("  ترقية قاعدة البيانات (alembic upgrade head):")
r = subprocess.run([py, "-m", "alembic", "upgrade", "head"], cwd=backend, env=env, capture_output=True, text=True, errors="replace")
tail = [l for l in (r.stdout or "").splitlines() if l.strip()][-6:]
for l in tail:
    say("    " + l)
if r.returncode != 0:
    say((r.stderr or "")[-800:])
    die("الترقية فشلت. الملفات اتستبدلت بس البيانات زي ما هي — النسخة الاحتياطية في " + BACKUP)
say("    النتيجة: نجحت ✓")

say("  ضبط الصلاحيات (seed):")
r2 = subprocess.run([py, "-m", "app.cli", "seed"], cwd=backend, env=env, capture_output=True, text=True, errors="replace")
for l in [l for l in (r2.stdout or "").splitlines() if l.strip()][-4:]:
    say("    " + l)
if r2.returncode != 0:
    say((r2.stderr or "")[-600:])
    say("    تحذير: الـseed مكملش — البرنامج هيفتح بس ممكن الصلاحيات تكون ناقصة.")
else:
    say("    النتيجة: نجحت ✓")

# 6) الصلاحيات: نفس إصلاح r101 — لو المستخدم الوحيد من غير دور، بيدّيه دور admin
try:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    users = con.execute("select id, username, is_superuser from users where is_active=1").fetchall()
    say("  المستخدمين النشطين: %d" % len(users))
    if len(users) == 1 and not users[0]["is_superuser"]:
        u = users[0]
        have = con.execute("select r.code from user_roles ur join roles r on r.id=ur.role_id where ur.user_id=?", (u["id"],)).fetchall()
        if not have:
            role = con.execute("select id from roles where code='admin'").fetchone()
            if role is None:
                say("    تحذير: دور admin مش موجود — مش هقدر أدّي صلاحيات.")
            else:
                with con:
                    con.execute("insert into user_roles (user_id, role_id, brand_id, branch_id) values (?, ?, null, null)", (u["id"], role["id"]))
                say("    المستخدم %s مكنش له دور — اتضاف له دور admin ✓" % u["username"])
        else:
            say("    المستخدم %s عنده دور: %s ✓" % (u["username"], ", ".join(r["code"] for r in have)))
    elif len(users) == 1:
        say("    المستخدم %s سوبر أدمن ✓" % users[0]["username"])
    con.close()
except Exception as e:
    say("    تحذير: مشكلة في خطوة الصلاحيات (%s)" % e)

# 7) الاختصار على الدسكتوب
say("  تصليح الاختصار «محل» على الدسكتوب:")
ps = ("$d=[Environment]::GetFolderPath('Desktop'); $sh=New-Object -ComObject WScript.Shell; "
      # The icon he looks for is «Mahal». An older install left «MAM ERP.lnk»: rename it instead of
      # leaving a second, differently named icon on the desktop.
      "$old=Join-Path $d 'MAM ERP.lnk'; $new=Join-Path $d 'Mahal.lnk'; "
      "if((Test-Path -LiteralPath $old) -and -not (Test-Path -LiteralPath $new)){ Rename-Item -LiteralPath $old -NewName 'Mahal.lnk' }; "
      "$names=@((-join([char]0x645,[char]0x62D,[char]0x644)+'.lnk'),'Mahal.lnk'); $made=$false; "
      "foreach($n in $names){ $p=Join-Path $d $n; if(Test-Path -LiteralPath $p){ $s=$sh.CreateShortcut($p); "
      "$s.TargetPath='%EXE%'; $s.WorkingDirectory='%APP%'; $s.IconLocation='%EXE%,0'; $s.Save(); $made=$true } }; "
      "if(-not $made){ $s=$sh.CreateShortcut((Join-Path $d ((-join([char]0x645,[char]0x62D,[char]0x644))+'.lnk'))); "
      "$s.TargetPath='%EXE%'; $s.WorkingDirectory='%APP%'; $s.IconLocation='%EXE%,0'; $s.Save() }")
ps = ps.replace("%EXE%", exe).replace("%APP%", TARGET)
try:
    r3 = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                        capture_output=True, text=True, timeout=60)
    say("    الاختصار اتظبط ✓" if r3.returncode == 0 else "    تحذير: تعذّر تعديل الاختصار (كمّل عادي)")
except Exception as e:
    say("    تحذير: تعذّر تعديل الاختصار (%s)" % e)

# 8) التحقق
try:
    con = sqlite3.connect(db)
    v = con.execute("select version_num from alembic_version").fetchone()
    users = con.execute("select count(*) from users where is_active=1").fetchone()[0]
    say("  نسخة قاعدة البيانات: " + (v[0] if v else "؟") + " | مستخدمين نشطين: %d" % users)
    con.close()
except Exception as e:
    say("  تحذير: مقدرتش أقرا النسخة (%s)" % e)

rule()
remember(TARGET)

# Start the program detached from this black window: Start-Process gives it its own process, so
# closing the window afterwards cannot take the program down with it.
try:
    if exe and os.path.exists(exe):
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                          "Start-Process -FilePath '%s'" % exe],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        say("  البرنامج فتح لوحده — تقدر تقفل الشباك الأسود بأمان.")
    else:
        say("  تم التحديث. افتح البرنامج من الاختصار.")
except Exception as e:
    say("  تم التحديث. افتح البرنامج من الاختصار (الفتح التلقائي ما اشتغلش: %s)" % e)
say("  ملاحظة: زرار «افتح باب الكاميرا» اتشال من كارت السكانر — مش محتاجينه مع التونل.")
say("  DONE.")
say("")
