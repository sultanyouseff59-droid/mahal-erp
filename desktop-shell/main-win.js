// MAM ERP desktop shell: one window, starts the backend and the web server, opens the app.
// البورت مش ثابت: البرنامج بيجرّب قائمة بورتات، وأول واحد يقدر يمسكه بيشتغل عليه — لأن ويندوز
// أحيانًا بيحجز 3041 (WinError 10013/10048) والباك إند كان بيقف خالص.
const { app, BrowserWindow, dialog, shell } = require("electron");
const { spawn, spawnSync } = require("child_process");
const net = require("net");
const path = require("path");
const fs = require("fs");
const http = require("http");

// على ويندوز بعض الأجهزة بتفشل كروم فيها بسبب تسريع الرسومات أو الـsandbox — بنقفلهم من الأول.
// كروت الشاشة القديمة/الافتراضية بتطلع «Failed to create GLES3 context» و«Network service crashed»
// والشاشة بترعش. القرار: التسريع مقفول افتراضيًا، ومفتاح في الإعدادات يرجّعه لو جهاز احتاجه.
// المفتاح بيتقرأ من ملف hardware.json في مجلد البيانات (الواجهة بتكتبه من شاشة الإعدادات).
let HW_ACCEL = false;
try {
  const _hp = path.join(app.getPath("userData"), "hardware.json");
  const _hj = JSON.parse(fs.readFileSync(_hp, "utf8"));
  HW_ACCEL = _hj && _hj.hardware_acceleration === true;
} catch {}
try {
  if (!HW_ACCEL) {
    app.disableHardwareAcceleration();
    app.commandLine.appendSwitch("disable-gpu");
    app.commandLine.appendSwitch("disable-gpu-compositing");
    app.commandLine.appendSwitch("disable-gpu-sandbox");
    app.commandLine.appendSwitch("disable-software-rasterizer");
  }
  app.commandLine.appendSwitch("no-sandbox");
  app.commandLine.appendSwitch("disable-dev-shm-usage");
  app.commandLine.appendSwitch("disk-cache-size", "1");
} catch {}

// مكان ثابت للبيانات واللوج: %APPDATA%\Mahal — مش اسم المنتج، عشان ما يتغيرش مع أي تحديث
// وضع التجربة: مسار بيانات منفصل تماماً، ومن غير أي قراءة أو كتابة على بيانات النسخ القديمة.
// وضع التجربة: نفس البرنامج، بيانات تانية خالص. بيتفتح من اختصار «تجربة ماهال» اللي بيبعت
// --trial، أو من MAM_TRIAL=1. مسار البيانات %APPDATA%\Mahal-Trial — مش بياناته الحقيقية.
const TRIAL = process.env.MAM_TRIAL === "1" || process.argv.includes("--trial");
// نسخة العميل المستقلة: MAM_PROFILE يحدد مجلد بيانات خاص بيها لوحده، و MAM_NO_LEGACY
// بيمنع أي قراءة لبيانات أي نسخة قديمة على الجهاز (مفيش ترحيل ولا فولدر قديم).
// لو مفيش MAM_PROFILE في البيئة، بنقروا من ملف profile.txt جنب البرنامج. النسخة النضيفة بتحط
// فيه Mahal-Showroom، فالملف التنفيذي (أو اختصار الديسكتوب) بيفتح على طول من غير أي سكربت تشغيل.
const ROOT_EARLY = process.env.MAM_RESOURCES || (app.isPackaged ? process.resourcesPath : __dirname);
// وضع الجهاز: ملف mode.json جنب البرنامج. مفيش ملف = «خادم» = نفس سلوك r323 بالحرف.
const MODE_FILE = (() => {
  for (const p of [path.join(ROOT_EARLY, "..", "mode.json"), path.join(ROOT_EARLY, "mode.json"),
                   path.join(app.getPath("userData"), "mode.json")]) {
    try { if (fs.existsSync(p)) return p; } catch {}
  }
  return path.join(ROOT_EARLY, "..", "mode.json");
})();
/** بيحفظ الوضع في أول مكان يقبل كتابة (جنب البرنامج، وإلا مجلد البيانات). */
function saveMode(obj) {
  const tries = [MODE_FILE, path.join(app.getPath("userData"), "mode.json")];
  for (const f of tries) {
    try { fs.writeFileSync(f, JSON.stringify(obj, null, 1), "utf8"); return f; } catch {}
  }
  return "";
}
const MODE = require("./mode").readMode(MODE_FILE);
let PEER_NAME = "";   // اسم الجهاز الرئيسي اللي العميل متصل بيه
let clientTimer = null;
function profileFromFile() {
  for (const p of [path.join(ROOT_EARLY, "..", "profile.txt"), path.join(ROOT_EARLY, "profile.txt")]) {
    try { const v = String(fs.readFileSync(p, "utf8")).trim().split(/\r?\n/)[0].trim(); if (v) return v; } catch {}
  }
  return "";
}
const PROFILE_FILE = process.env.MAM_PROFILE ? "" : profileFromFile();
// نشاط البرنامج على مستوى البناء: activity.txt جنب البرنامج (مثلاً «cars» لنسخة معرض السيارات).
// بيتقرا هنا وبيتبعت للباك اند كـMAHAL_ACTIVITY، وبيُستخدم بس لو القاعدة لسه مفيهاش نشاط.
function activityFromFile() {
  for (const p of [path.join(ROOT_EARLY, "..", "activity.txt"), path.join(ROOT_EARLY, "activity.txt")]) {
    try { const v = String(fs.readFileSync(p, "utf8")).trim().split(/\r?\n/)[0].trim(); if (v) return v; } catch {}
  }
  return "";
}
const BUILD_ACTIVITY = process.env.MAHAL_ACTIVITY || activityFromFile();
const APP_DIR = process.env.MAM_PROFILE || PROFILE_FILE || (TRIAL ? "Mahal-Trial" : "Mahal");
const NO_LEGACY = process.env.MAM_NO_LEGACY === "1" || !!PROFILE_FILE;
try { app.setPath("userData", path.join(app.getPath("appData"), APP_DIR)); } catch {}

// نسخة واحدة بس: لو المستخدم دوس على الأيقونة تاني، بنفتح النافذة الموجودة بدل ما نبدأ نسخة
// تانية تقتل عمليات الأولى (ده اللي كان بيخلي الـAPI يموت بعد ما يقوم).
const GOT_LOCK = (() => { try { return app.requestSingleInstanceLock(); } catch { return true; } })();
if (!GOT_LOCK) {
  try { app.quit(); } catch {}
} else {
  try { app.on("second-instance", () => { try { if (win && !win.isDestroyed()) { if (win.isMinimized()) win.restore(); win.focus(); } } catch {} }); } catch {}
}

const ROOT = process.env.MAM_RESOURCES || (app.isPackaged ? process.resourcesPath : __dirname);
const BACKEND = path.join(ROOT, "backend");
const WEB = path.join(ROOT, "web");
const DATA = path.join(app.getPath("userData"), "data");
const LOGS = path.join(app.getPath("userData"), "logs");
fs.mkdirSync(DATA, { recursive: true });
fs.mkdirSync(LOGS, { recursive: true });
const DB = path.join(DATA, "mam.db");
// فولدر النسخة القديمة (اسم المنتج القديم). بنقراه بس — ما بنكتبش فيه ولا بنحرّكه.
const LEGACY = path.join(app.getPath("appData"), "mam-erp-desktop");
const LOGFILE = path.join(LOGS, "app.log");
// MAHAL-SPLASH-v1 — الشل بيفتح باللوجو، ومفيش شباك أسود في أي خطوة من خطوات التشغيل.
// (update.ps1 بيدوّر على العلامة دي في main.js عشان يتأكد إن الشل الجديد هو اللي اتنسخ فعلاً.)
const PY = process.env.MAM_PYTHON || (process.platform === "win32" ? bundledPython() : "python3");
const SUPPORT = "01000000000";
// بيتكتب أول سطر في اللوج — بيه نعرف أي نسخة اشتغلت فعلاً. بيقرا ملف version اللي جنب البرنامج،
// ولو مش موجود بيرجع لرقم النسخة اللي اتبنت بيها الشجرة دي.
const SHELL_BUILD = (() => {
  try { const v = String(fs.readFileSync(path.join(ROOT, "..", "version"), "utf8")).trim(); if (v) return v; } catch {}
  return "v10.12.53-r218";
})();

/** بايثون النسخة المدمجة: pythonw.exe الأول — برنامج ويندوز بواجهة، فمش بيفتح شباك أسود خالص. */
function bundledPython() {
  const dir = path.join(ROOT, "python");
  for (const name of ["pythonw.exe", "python.exe"]) {
    const f = path.join(dir, name);
    try { if (fs.existsSync(f)) return f; } catch {}
  }
  return path.join(dir, "python.exe");
}

// قائمة البورتات: الأولوية للثابت القديم، وبعده أي بورت فاضي قريب منه
function portList(envValue, start, count) {
  const out = [];
  const first = Number(envValue || 0);
  if (first > 0) out.push(first);
  for (let i = 0; i < count; i++) { const p = start + i; if (!out.includes(p)) out.push(p); }
  return out;
}
// فتح البرنامج لأجهزة الشبكة: الملف ده بيكتبه البرنامج من الإعدادات، والشل بيقراه قبل أي تشغيل.
// مفيش ملف أو مقفول = كل حاجة على 127.0.0.1 زي r323 بالحرف (شرط: سلوك اللابتوب مايتغيّرش).
const SHARE = (() => {
  try {
    const j = JSON.parse(fs.readFileSync(path.join(app.getPath("userData"), "lan-share.json"), "utf8"));
    return { enabled: j && j.enabled === true, port: parseInt(j && j.port, 10) || 0 };
  } catch { return { enabled: false, port: 0 }; }
})();
const API_HOST = SHARE.enabled ? "0.0.0.0" : "127.0.0.1";
const WEB_HOST = SHARE.enabled ? "0.0.0.0" : "127.0.0.1";

const BACK_PORTS = portList(process.env.MAM_BACK_PORT, 8031, 12);
const WEB_PORTS = (() => {
  const base = portList(process.env.MAM_WEB_PORT, 3041, 24);
  // البورت المتفق عليه مع الأجهزة بيتجرّب الأول، وإلا عنوان العميل بيتغيّر كل مرة.
  if (!SHARE.enabled || !SHARE.port) return base;
  return [SHARE.port, ...base.filter((p) => p !== SHARE.port)];
})();

const log = (m) => { try { fs.appendFileSync(LOGFILE, `[${new Date().toISOString()}] ${m}\n`); } catch {} };
log("SHELL BUILD " + SHELL_BUILD + (TRIAL ? " | TRIAL MODE (%APPDATA%\\Mahal-Trial)" : ""));
function desktopDir() {
  // ويندوز ١١ مع OneDrive بينقل سطح المكتب لـ OneDrive\Desktop، والمسار الحرفي
  // %USERPROFILE%\Desktop بيبقى مش موجود والكتابة فيه بتفشل بصمت.
  const home = process.env.USERPROFILE || process.env.HOME || ".";
  for (const base of [process.env.OneDrive, process.env.OneDriveConsumer, process.env.OneDriveCommercial]) {
    if (base && fs.existsSync(path.join(base, "Desktop"))) return path.join(base, "Desktop");
  }
  const plain = path.join(home, "Desktop");
  if (fs.existsSync(plain)) return plain;
  return path.join(process.env.APPDATA || home, "Mahal", "logs");
}

const DESKLOG = (() => {
  try { return path.join(desktopDir(), "Mahal-log.txt"); } catch { return ""; }
})();
const deskLog = (m) => { try { if (DESKLOG) fs.appendFileSync(DESKLOG, `[${new Date().toISOString()}] ${m}\n`); } catch {} };
const APILOG = (() => {
  try { return path.join(desktopDir(), "Mahal-api-log.txt"); } catch { return ""; }
})();
const apiLog = (m) => { try { if (APILOG) fs.appendFileSync(APILOG, `[${new Date().toISOString()}] ${m}\n`); } catch {} };
deskLog("=== تشغيل " + SHELL_BUILD + " ===");
const logTail = (n = 40) => { try { return fs.readFileSync(LOGFILE, "utf8").trim().split("\n").slice(-n).join("\n"); } catch { return ""; } };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function secret() {
  const p = path.join(DATA, "secret.txt");
  try { const s = fs.readFileSync(p, "utf8").trim(); if (s.length >= 32) return s; } catch {}
  const s = require("crypto").randomBytes(32).toString("hex");
  fs.writeFileSync(p, s, { mode: 0o600 });
  return s;
}

// البورت فاضي ولا لأ: بنحاول نمسكه فعلاً، وبنطبع كود الخطأ بالظبط لو فشل.
function probe(port) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once("error", (e) => resolve({ ok: false, code: (e && (e.code || e.errno)) || "ERR" }));
    srv.once("listening", () => srv.close(() => resolve({ ok: true, code: "OK" })));
    try { srv.listen(port, "127.0.0.1"); } catch (e) { resolve({ ok: false, code: (e && e.code) || "ERR" }); }
  });
}

// بنستنى البورت يفضى (بعد قتل النسخة القديمة) لحد ما الوقت يخلص، وبنطبع كل محاولة.
async function waitFree(port, ms) {
  const t0 = Date.now();
  let last = "";
  while (Date.now() - t0 < ms) {
    const r = await probe(port);
    if (r.ok) { log(`probe ${port}: free`); return true; }
    if (r.code !== last) { log(`probe ${port}: busy (${r.code}) — waiting`); last = r.code; }
    await sleep(500);
  }
  log(`probe ${port}: still busy after ${ms}ms (${last})`);
  return false;
}

// اختيار بورت واحد قبل تشغيل أي حاجة — مفيش إعادة محاولة على بورت ثابت بعد كده.
async function pickPort(kind, ports) {
  for (const port of ports) {
    const r = await probe(port);
    if (r.ok) { log(`${kind}: chose port ${port}`); return port; }
    log(`${kind}: port ${port} busy (${r.code}) — next`);
  }
  throw new Error(`مفيش بورت فاضي (${kind})`);
}

function env(backPort, webPort) {
  return { ...process.env, DATABASE_URL: "sqlite:///" + DB.replace(/\\/g, "/"),
    SECRET_KEY: secret(), ENVIRONMENT: "production", MAM_SQLITE_STRICT: "1",
    PYTHONUNBUFFERED: "1", PYTHONIOENCODING: "utf-8",
    PORT: String(webPort), HOSTNAME: WEB_HOST,
    API_INTERNAL_URL: `http://127.0.0.1:${backPort}`,
    // مكان البرنامج نفسه — الباك اند بيدوّر فيه على ملف «اعادة-اختيار-النشاط.txt»
    MAM_APP_DIR: app.isPackaged ? path.dirname(ROOT) : ROOT,
    // الواجهة بتقرا/تكتب مفتاح تسريع الكارت في المجلد ده (hardware.json)
    MAM_APP_DATA: app.getPath("userData"),
    MAHAL_ACTIVITY: BUILD_ACTIVITY };
}

/** يشغّل على بورت متختار مسبقًا، ويستنى الرد. لو العملية وقعت (10048/10013) يجرّب اللي بعده. */
async function startOnPorts(kind, ports, launch, healthUrl, waitMs) {
  let tried = 0;
  for (const port of ports) {
    if (tried >= 4) break;
    if (tried > 0) {                       // البورت الأول جاي متختار مسبقًا
      const r = await probe(port);
      if (!r.ok) { log(`${kind}: port ${port} busy (${r.code}) — next`); continue; }
    }
    tried++;
    const child = launch(port);
    const ok = await waitFor(healthUrl(port), waitMs).then(() => true).catch(() => false);
    if (ok) { log(`${kind}: listening on ${port}`); return { port, child }; }
    log(`${kind}: port ${port} did not answer — killing it and trying the next port`);
    try { child.kill(); } catch {}
    await sleep(800);
  }
  throw new Error(`مفيش بورت شغال (${kind})`);
}


/** بيقفل أي نسخة قديمة من البرنامج نفسه (python اللي جوه فولدر البرنامج)، وبيستنى لحد ما البورت يفضى. */
function killStale() {
  if (process.platform !== "win32") return false;
  try {
    // بنستثني عملياتنا إحنا — التنظيف ما يقتلش الـAPI اللي الشل نفسه شغّله
    const mine = children.map((c) => c.pid).filter(Boolean).join(",");
    const ps = "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" | Where-Object { ($_.ExecutablePath -like '*" +
      ROOT.replace(/'/g, "''") + "*' -or $_.CommandLine -like '*" + ROOT.replace(/'/g, "''") + "*') -and (" + (mine ? ("@(" + mine + ") -notcontains $_.ProcessId") : "$true") + ") } | " +
      "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }";
    spawnSync("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], { windowsHide: true });
    log("stale processes: cleaned (if any)");
    return true;
  } catch (e) { log("stale processes: cleanup failed " + e.message); return false; }
}


/** يقرا حالة قاعدة البيانات الحالية: موجودة؟ إصدار الـschema؟ عدد الجداول؟ */
function inspectDb() {
  const code = [
    "import json,os,sqlite3,sys",
    "p=sys.argv[1]",
    "out={'exists':os.path.exists(p)}",
    "if out['exists']:",
    "    try:",
    "        c=sqlite3.connect(p)",
    "        t=[r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")]",
    "        out['tables']=len(t)",
    "        out['alembic']=None",
    "        if 'alembic_version' in t:",
    "            row=c.execute('select version_num from alembic_version').fetchone()",
    "            out['alembic']=row[0] if row else None",
    "        c.close()",
    "    except Exception as e:",
    "        out['error']=str(e)",
    "print(json.dumps(out))",
  ].join("\n");
  try {
    const r = spawnSync(PY, ["-c", code, DB], { windowsHide: true });
    return JSON.parse(String(r.stdout || "{}").trim() || "{}");
  } catch (e) { log("inspectDb failed: " + e.message); return {}; }
}

/** إصدار الـschema اللي النسخة دي متوقعة (آخر migration جوه البرنامج). */
function headVersion() {
  try {
    const r = spawnSync(PY, ["-m", "alembic", "heads"], { cwd: BACKEND, windowsHide: true,
      env: env(BACK_PORTS[0], WEB_PORTS[0]) });
    if (r.error || r.status !== 0) log("alembic heads failed: status=" + r.status + " error=" + (r.error && r.error.message) + " stderr=" + String(r.stderr || "").slice(0, 300));
    const m = String(r.stdout || "").match(/^([0-9a-z_]+) \(head\)/m);
    return m ? m[1] : "";
  } catch { return ""; }
}

/** هل الإصدار ده واحد من إصداراتنا المعروفة (وبالتالي أقدم من الـhead أو مساويها)؟ */
function knownRevision(rev, head) {
  if (!rev || !head) return false;
  const code = [
    "import sys",
    "from alembic.config import Config",
    "from alembic.script import ScriptDirectory",
    "s=ScriptDirectory.from_config(Config('alembic.ini'))",
    "rev=sys.argv[1]; head=sys.argv[2]",
    "ids={r.revision for r in s.iterate_revisions(head,'base')}",
    "print('yes' if rev in ids else 'no')",
  ].join("\n");
  try {
    const r = spawnSync(PY, ["-c", code, rev, head], { cwd: BACKEND, windowsHide: true,
      env: env(BACK_PORTS[0], WEB_PORTS[0]) });
    return String(r.stdout || "").trim() === "yes";
  } catch (e) { log("db: knownRevision failed: " + e.message); return false; }
}

/** نسخة أمان من القاعدة قبل أي ترقية — بتتحفظ جنب القاعدة وباسم واضح. */
function backupBeforeUpgrade(stamp) {
  const bak = path.join(DATA, "mam.db.before-" + stamp);
  try {
    fs.copyFileSync(DB, bak);
    for (const ext of ["-wal", "-shm"]) {
      try { if (fs.existsSync(DB + ext)) fs.copyFileSync(DB + ext, bak + ext); } catch {}
    }
    const a = fs.statSync(DB).size, b = fs.statSync(bak).size;
    if (a !== b) { log("db: نسخة الأمان حجمها مختلف (" + b + " ≠ " + a + ") — مش هكمّل"); return ""; }
    log("db: نسخة أمان قبل الترقية: " + path.basename(bak) + " (" + b + " بايت)");
    return bak;
  } catch (e) { log("db: مش قادر أعمل نسخة أمان: " + e.message); return ""; }
}

/**
 * قاعدة البيانات: لو مش موجودة بنعملها. لو موجودة وإصدارها هو نفس إصدار النسخة دي بنستخدمها.
 * لو إصدارها قديم ومعروف عندنا — بنعمل نسخة أمان وبنسيب الترقية تحصل (مفيش فقدان بيانات).
 * لو إصدارها مش معروف (قاعدة من برنامج تاني أو بايظة) — ما بنلمسهاش خالص: بنحوّطها جانبًا
 * باسم تاني وبنعمل قاعدة جديدة، واللوج بيقول ده بالعربي.
 */

/** عدد الفواتير والأصناف والعملاء في قاعدة — للمقارنة قبل/بعد الترحيل. */
function sqliteCounts(dbPath) {
  const code = [
    "import json,sqlite3,sys",
    "p=sys.argv[1]",
    "out={}",
    "try:",
    "    c=sqlite3.connect('file:'+p+'?mode=ro', uri=True)",
    "    for t in ('sales_invoices','sales_payments','purchase_invoices','products','product_variants','customers','suppliers','journal_entries','users','stock_moves'):",
    "        try: out[t]=c.execute('select count(*) from '+t).fetchone()[0]",
    "        except Exception: out[t]=None",
    "    c.close()",
    "except Exception as e:",
    "    out['error']=str(e)",
    "print(json.dumps(out))",
  ].join("\n");
  try {
    const r = spawnSync(PY, ["-c", code, dbPath], { windowsHide: true });
    return JSON.parse(String(r.stdout || "{}").trim() || "{}");
  } catch { return {}; }
}

function copyDir(from, to) {
  fs.mkdirSync(to, { recursive: true });
  for (const e of fs.readdirSync(from, { withFileTypes: true })) {
    const a = path.join(from, e.name), b = path.join(to, e.name);
    if (e.isDirectory()) copyDir(a, b);
    else fs.copyFileSync(a, b);
  }
}

/**
 * ترحيل مرة واحدة: أول تشغيل لنسخة العميل الجديدة، لو مفيش قاعدة في Mahal وعندنا قاعدة قديمة
 * في فولدر النسخة القديمة — بننسخ فولدر البيانات كله. الأصل ما بيتلمسش (يبقى نسخة أمان بإيده).
 * لو النسخ فشل لأي سبب، البرنامج ما بيفتحش على قاعدة فاضية ويقوله السبب بالعربي.
 */
// قاعدة فيها أي حركة حقيقية = مش فاضية. القاعدة الجديدة فيها بس البذور (حسابات، صلاحيات، سنة مالية).
const BUSINESS_TABLES = ["sales_invoices", "sales_payments", "purchase_invoices", "purchase_orders",
  "products", "product_variants", "customers", "suppliers", "journal_entries", "stock_moves", "expenses"];
function hasBusinessData(counts) {
  if (!counts || counts.error) return false;
  for (const t of BUSINESS_TABLES) if ((counts[t] ?? 0) > 0) return true;
  return false;
}

async function migrateLegacyOnce() {
  let src = null;
  for (const c of [path.join(LEGACY, "data"), LEGACY]) {
    if (fs.existsSync(path.join(c, "mam.db"))) { src = c; break; }
  }
  const legacyDb = src ? path.join(src, "mam.db") : null;
  const curCounts = fs.existsSync(DB) ? sqliteCounts(DB) : null;
  const oldCounts = legacyDb ? sqliteCounts(legacyDb) : null;

  if (curCounts && hasBusinessData(curCounts)) {
    log("legacy: قاعدة Mahal فيها بيانات — مفيش ترحيل | " + JSON.stringify(curCounts));
    return;
  }
  if (!legacyDb) {
    log(curCounts ? "legacy: قاعدة Mahal موجودة وفاضية — مفيش قاعدة قديمة" : "legacy: مفيش قاعدة قديمة — أول تشغيل على نظافة");
    return;
  }
  if (!hasBusinessData(oldCounts)) {
    log("legacy: القاعدة القديمة فاضية كمان — مفيش ترحيل | " + JSON.stringify(oldCounts));
    return;
  }

  // قاعدة فاضية عندنا (من محاولة تحديث سابقة) والقاعدة القديمة فيها بيانات: بنحط الفاضية جانبًا
  // وبناخد القديمة، عشان المستخدم ما يلاقيش برنامج فاضي واسم شركة افتراضي.
  if (curCounts) {
    const stamp = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
    const bakEmpty = path.join(DATA, "mam.db.empty-before-legacy-" + stamp);
    try { fs.copyFileSync(DB, bakEmpty); log("legacy: القاعدة الفاضية اتحفظت: " + path.basename(bakEmpty)); }
    catch (e) { log("legacy: تحذير — مش قادر أحفظ القاعدة الفاضية: " + e.message); }
    for (const f of ["mam.db", "mam.db-wal", "mam.db-shm"]) {
      try { fs.unlinkSync(path.join(DATA, f)); } catch {}
    }
    log("legacy: القاعدة الفاضية اتشالت — بنستبدلها بالقديمة اللي فيها " + (oldCounts.sales_invoices ?? 0) + " فاتورة");
  }
  // بيانات نسخة قديمة مابنقلهاش من غير إذن صاحبه. القرار قراره، والأصل مش هيتلمس في الحالتين.
  let proceed = false;
  try {
    const ask = await dialog.showMessageBox(win, {
      type: "question", noLink: true,
      buttons: ["انقل البيانات", "ابدأ نضيف"],
      defaultId: 0, cancelId: 1,
      title: "Mahal",
      message: "لقينا بيانات نسخة قديمة على الجهاز",
      detail: "البيانات موجودة في:\n" + src +
        "\n\nننقلها للنسخة الجديدة؟\n" +
        "لو قلت «ابدأ نضيف» البرنامج هيفتح بقاعدة جديدة، وبياناتك القديمة هتفضل مكانها زي ما هي.",
    });
    proceed = ask && ask.response === 0;
  } catch (e) {
    log("legacy: مش قادر أسأل المستخدم (" + e.message + ") — مش بنقل من غير إذن");
    proceed = false;
  }
  if (!proceed) {
    log("legacy: المستخدم اختار «ابدأ نضيف» — مفيش نقل، والأصل في " + src + " ما اتلمسش");
    return;
  }
  log("legacy: المستخدم وافق — بنسخ فولدر البيانات من " + src + " لـ " + DATA);
  try {
    copyDir(src, DATA);
    if (!fs.existsSync(DB)) throw new Error("النسخة ما وصلتش للفولدر الجديد");
    const before = sqliteCounts(path.join(src, "mam.db"));
    const after = sqliteCounts(DB);
    log("legacy: تم النسخ | قبل: " + JSON.stringify(before) + " | بعد: " + JSON.stringify(after));
    for (const t of ["sales_invoices", "sales_payments", "purchase_invoices", "journal_entries"]) {
      if ((before[t] ?? 0) !== (after[t] ?? 0)) {
        throw new Error("عدد " + t + " بعد النسخ مش زي الأصل (" + (before[t] ?? 0) + " ≠ " + (after[t] ?? 0) + ")");
      }
    }
    if (!hasBusinessData(after)) throw new Error("القاعدة الجديدة طلعت فاضية بعد النسخ");
  } catch (e) {
    log("legacy: النسخ فشل: " + e.message);
    throw new Error("LEGACY_MIGRATION_FAILED|" + src + "|" + e.message);
  }
}

async function prepareDb() {
  // في وضع التجربة مابنقربش من بيانات أي نسخة قديمة — لا قراءة ولا كتابة.
  if (TRIAL) log("trial: وضع تجربة — مسار البيانات منفصل، ومفيش أي ترحيل من النسخ القديمة");
  else if (!NO_LEGACY) await migrateLegacyOnce();
  const info = inspectDb();
  log("db inspect: " + JSON.stringify(info));
  if (!info.exists) { log("db: جديدة — هتتعمل من الأول"); return; }
  const head = headVersion();
  log("db: version=" + info.alembic + " expected=" + head);
  if (info.alembic && head && info.alembic === head) { log("db: مطابقة — هستخدمها زي ما هي"); return; }
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  if (knownRevision(info.alembic, head)) {
    log("db: إصدار قديم معروف (" + info.alembic + ") — هعمل نسخة أمان وأرقّي القاعدة");
    if (!backupBeforeUpgrade(stamp)) {
      throw new Error("مش قادر أعمل نسخة أمان قبل الترقية — مش هلمس القاعدة");
    }
    return;
  }
  const aside = DB + ".other-" + stamp;
  try {
    fs.renameSync(DB, aside);
    for (const ext of ["-wal", "-shm"]) { try { if (fs.existsSync(DB + ext)) fs.renameSync(DB + ext, aside + ext); } catch {} }
    log("db: قاعدة بإصدار مختلف (" + (info.alembic || "غير معروف") + ") اتحوطت جانبًا باسم " + path.basename(aside) + " وهبدأ قاعدة جديدة");
    // ده مش خطأ صامت: المستخدم لازم يعرف إن قاعدته القديمة اتحوّطت وإن البرنامج فتح نسخة جديدة.
    throw new Error("DB_SET_ASIDE|" + aside + "|" + (info.alembic || "غير معروف"));
  } catch (e) {
    log("db: مش قادر أحوّط القاعدة القديمة: " + e.message);
    throw new Error("قاعدة البيانات القديمة مش متوافقة ومش قادر أبدأ قاعدة جديدة");
  }
}

function stateFile(backPort, webPort) {
  const body = JSON.stringify({ build: app.getVersion ? app.getVersion() : "", web_port: webPort,
    back_port: backPort, pid: process.pid, at: new Date().toISOString() });
  try { fs.writeFileSync(path.join(DATA, "ports.json"), body, "utf8"); } catch {}
  try { fs.writeFileSync(path.join(DATA, "web-port.txt"), String(webPort), "utf8"); } catch {}
}

let win = null, children = [];
let slowTimer = null, loaded = false;   // مراقب أول تشغيل: ٤٥ ثانية وبعدها شاشة مهلة فيها «حاول تاني»

const childOut = {};   // آخر سطور كل عملية — عشان لما تقع نعرف ليه

function run(cmd, args, cwd, label, envObj) {
  log(`start ${label}: ${cmd} ${args.join(" ")}`);
  const p = spawn(cmd, args, { cwd, env: envObj || env(BACK_PORTS[0], WEB_PORTS[0]), windowsHide: true });
  childOut[label] = [];
  const keep = (line) => { const b = childOut[label]; b.push(line); if (b.length > 60) b.shift(); };
  p.stdout.on("data", (d) => { String(d).split("\n").filter(Boolean).forEach((l) => { log(`[${label}] ${l.trim()}`); deskLog(`[${label}] ${l.trim()}`); if (label === "api") apiLog(l.trim()); keep(l.trim()); }); });
  p.stderr.on("data", (d) => { String(d).split("\n").filter(Boolean).forEach((l) => { log(`[${label}!] ${l.trim()}`); deskLog(`[${label}!] ${l.trim()}`); if (label === "api") apiLog("! " + l.trim()); keep("! " + l.trim()); }); });
  p.on("error", (e) => log(`[${label}] spawn error: ${e && e.message}`));
  p.on("exit", (c, sig) => {
    log(`[${label}] exited ${c}${sig ? " signal " + sig : ""}`);
    deskLog(`[${label}] exited ${c}${sig ? " signal " + sig : ""}`);
    const tail = (childOut[label] || []).slice(-20);
    if (tail.length) log(`[${label}] last output before exit:\n  ` + tail.join("\n  "));
  });
  children.push(p);
  return p;
}

function waitFor(url, ms) {
  const t0 = Date.now();
  return new Promise((resolve, reject) => {
    const tick = () => {
      http.get(url, (r) => { r.resume(); r.statusCode && r.statusCode < 500 ? resolve(true) : retry(); }).on("error", retry);
    };
    const retry = () => { if (Date.now() - t0 > ms) reject(new Error("timeout waiting for " + url)); else setTimeout(tick, 500); };
    tick();
  });
}

function page(title, body, extra = "") {
  return "data:text/html;charset=utf-8," + encodeURIComponent(
    `<html dir="rtl"><head><meta charset="utf-8"><style>body{font-family:Segoe UI,Tahoma,sans-serif;background:#0e1856;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;text-align:center}div{max-width:760px}h1{font-size:26px;margin:0 0 14px}p{font-size:16px;line-height:1.9;color:#cfd3ff}pre{text-align:left;direction:ltr;background:#07103b;padding:14px;border-radius:10px;max-height:300px;overflow:auto;font-size:12px;color:#9fb0ff}</style></head><body><div><h1>${title}</h1><p>${body}</p>${extra}</div></body></html>`);
}


/** شاشة «البرنامج بياخد وقت» — لازم تبان بعد ٤٥ ثانية بدل ما الشاشة تقعد ساكتة على اللوجو. */
function slowPage() {
  const logPath = LOGFILE;
  const report = (() => { try { return path.join(desktopDir(), "mahal-error.txt"); } catch { return ""; } })();
  return page("البرنامج بياخد وقت أطول من المتوقع",
    "البرنامج فتح بس لسه مش قادر يجهّز نفسه. مش لازم تقفل الكمبيوتر — جرّب الحلول دي بالترتيب:",
    `<ul style="text-align:right;font-size:15px;line-height:2;color:#cfd3ff;padding-inline-start:22px">
       <li><b>أنتي فيرس / ويندوز ديفندر</b> بيمنع <b dir="ltr">python.exe</b> أو <b dir="ltr">Mahal.exe</b> — اعمل للفولدر استثناء.</li>
       <li>نسخة تانية من البرنامج شغالة في الخلفية — اقفلها من <b>Task Manager</b> وجرّب تاني.</li>
       <li>البورت (٣٠٤١/٨٠٣١) محجوز لبرنامج تاني — اقفل البرامج اللي بتستخدمه.</li>
       <li>الجهاز بطيء أول تشغيل بعد التحديث — استنى دقيقة وجرّب تاني.</li>
     </ul>
     <p style="margin-top:18px">ملف اللوج (ابعته للدعم لو المشكلة فضلت):<br><b dir="ltr" style="font-size:13px">${logPath}</b></p>
     ${report ? `<p>تقرير الخطأ:<br><b dir="ltr" style="font-size:13px">${report}</b></p>` : ""}
     <p style="margin-top:20px"><a href="mahal-retry:" target="_blank" style="display:inline-block;background:#fff;color:#0e1856;font-weight:900;padding:12px 26px;border-radius:12px;text-decoration:none">حاول تاني</a></p>`);
}

// ===================== اللوجو وأول تشغيل =====================
// كل حاجة هنا بتستخدم أصول البرنامج نفسها (public/brand) — مفيش لوجو جديد ومفيش صورة من برّه الشجرة.
const BRAND_BG = "#14161b";                 // نفس خلفية شاشة الدخول، فالانتقال بيبان كأنه شاشة واحدة

/** مكان ملف من أصول البراند جوه الحزمة (أو جوه الشجرة وقت التطوير). */
function brandFile(name) {
  const dirs = [path.join(WEB, "public", "brand"), path.join(ROOT, "web", "public", "brand"),
    path.join(__dirname, "..", "public", "brand")];
  for (const d of dirs) {
    const f = path.join(d, name);
    try { if (fs.existsSync(f)) return f; } catch {}
  }
  return "";
}

/** نفس الملف كـ data: URI — عشان شاشة اللوجو تفتح فورًا من غير أي طلب على الشبكة. */
function brandDataUri(name) {
  const f = brandFile(name);
  if (!f) return "";
  try { return "data:image/png;base64," + fs.readFileSync(f).toString("base64"); } catch { return ""; }
}

// أيقونة البرنامج: الملف اللي بيتحط على اختصار الديسكتوب ونافذة البرنامج (ويندوز بيحب .ico)
const APP_ICON = (() => {
  const ico = brandFile("mahal.ico");
  if (process.platform === "win32" && ico) return ico;
  return brandFile("brand_mark_orange.png") || ico;
})();

let splash = null;

/** زرار «حاول تاني» جوه صفحة المهلة: البرنامج يقفل ويفتح نفسه من الأول. */
function wireRetry(w) {
  try {
    w.webContents.setWindowOpenHandler(({ url }) => {
      if (String(url).startsWith("mahal-retry:")) {
        log("retry pressed: relaunching");
        setTimeout(() => { try { app.relaunch(); } catch {} app.exit(0); }, 120);
      }
      return { action: "deny" };
    });
  } catch (e) { log("retry wiring failed: " + e.message); }
}

/** شاشة اللوجو: صغيرة، من غير إطار، على نفس خلفية البرنامج — بتظهر أول ما البرنامج يقوم. */
function splashHTML() {
  const mark = brandDataUri("brand_mark_orange.png");
  const wm = brandDataUri("brand_wordmark_orange.png");
  const html = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
    html,body{margin:0;height:100%;background:${BRAND_BG};overflow:hidden}
    body{display:flex;align-items:center;justify-content:center;-webkit-app-region:drag;cursor:default;
      font-family:"Segoe UI",Tahoma,Arial,sans-serif;
      background-image:radial-gradient(560px 360px at 76% -12%,rgba(232,195,158,.22),transparent 62%),
                       radial-gradient(460px 320px at 6% 112%,rgba(232,195,158,.12),transparent 60%)}
    .b{display:flex;flex-direction:column;align-items:center}
    .m{height:104px;width:104px;-webkit-user-drag:none;user-select:none}
    .w{height:33px;margin-top:12px;-webkit-user-drag:none;user-select:none}
    .t{margin-top:8px;font-size:9.5px;font-weight:700;letter-spacing:.44em;color:rgba(255,255,255,.62)}
    .s{margin-top:24px;font-size:12.5px;font-weight:700;color:rgba(255,255,255,.74)}
    .p{margin-top:13px;width:170px;height:3px;border-radius:3px;background:rgba(255,255,255,.13);overflow:hidden}
    .p i{display:block;width:40%;height:100%;border-radius:3px;background:#e8c39e;animation:mv 1.45s ease-in-out infinite}
    @keyframes mv{0%{transform:translateX(-130%)}100%{transform:translateX(360%)}}
  </style></head><body><div class="b">
    <img class="m" src="${mark}" alt="Mahal">
    <img class="w" src="${wm}" alt="MAHAL">
    <div class="t" dir="ltr">BUSINESS MANAGEMENT SYSTEM</div>
    <div class="s">بنجهّز البرنامج…</div>
    <div class="p"><i></i></div>
  </div></body></html>`;
  return "data:text/html;charset=utf-8," + encodeURIComponent(html);
}

/** شاشة أول تشغيل: اسم المستخدم وكلمة السر بيتكتبوا هنا — مش في شباك أسود. */
function setupHTML() {
  const mark = brandDataUri("brand_mark_orange.png");
  const wm = brandDataUri("brand_wordmark_orange.png");
  const html = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
    html,body{margin:0;height:100%;background:${BRAND_BG};color:#fff;overflow:hidden}
    body{font-family:"Segoe UI",Tahoma,Arial,sans-serif;display:flex;flex-direction:column;
      background-image:radial-gradient(620px 380px at 78% -14%,rgba(232,195,158,.20),transparent 62%),
                       radial-gradient(520px 340px at 4% 116%,rgba(232,195,158,.12),transparent 60%)}
    .bar{display:flex;align-items:center;gap:9px;padding:11px 14px;-webkit-app-region:drag;border-bottom:1px solid rgba(255,255,255,.07)}
    .bar img.h{height:26px;width:26px}.bar img.w{height:13px}
    .x{margin-inline-start:auto;-webkit-app-region:no-drag;width:26px;height:26px;border-radius:8px;border:1px solid rgba(255,255,255,.14);
      background:rgba(255,255,255,.04);color:rgba(255,255,255,.75);font-size:15px;line-height:1;cursor:pointer;font-family:inherit}
    .x:hover{background:rgba(255,255,255,.1)}
    .body{padding:24px 30px 22px;display:flex;flex-direction:column;gap:13px;-webkit-app-region:no-drag}
    h1{margin:0;font-size:21px;font-weight:900}
    p.sub{margin:0;font-size:12.5px;line-height:1.9;color:rgba(255,255,255,.62)}
    label{display:block;font-size:12px;font-weight:800;color:rgba(255,255,255,.78);margin-bottom:6px}
    input{width:100%;box-sizing:border-box;height:42px;border-radius:12px;border:1px solid rgba(255,255,255,.14);
      background:rgba(255,255,255,.05);color:#fff;padding:0 12px;font-size:14px;outline:none;font-family:inherit}
    input:focus{border-color:rgba(232,195,158,.75);background:rgba(255,255,255,.07)}
    .hint{font-size:11px;color:rgba(255,255,255,.5);margin-top:6px}
    .err{display:none;border-radius:10px;background:rgba(248,113,113,.14);border:1px solid rgba(248,113,113,.35);
      color:#ffb4b4;font-size:12px;font-weight:700;padding:9px 11px}
    button.go{height:46px;border:0;border-radius:12px;background:#e8c39e;color:#141418;font-size:15px;font-weight:900;cursor:pointer;font-family:inherit}
    button.go:disabled{opacity:.42;cursor:default}
    .note{font-size:11px;line-height:1.8;color:rgba(255,255,255,.45)}
  </style></head><body>
    <div class="bar"><img class="h" src="${mark}" alt=""><img class="w" src="${wm}" alt="MAHAL">
      <button class="x" id="x" title="إغلاق">×</button></div>
    <div class="body">
      <h1>أول تشغيل — حسابك</h1>
      <p class="sub">اكتب اسم المستخدم وكلمة السر بتوعك. دول اللي هتدخل بيهم كل مرة، وانت اللي بتفتكرهم.</p>
      <div><label for="u">اسم المستخدم</label>
        <input id="u" value="admin" maxlength="40" dir="ltr" autocomplete="username"></div>
      <div><label for="p">كلمة السر</label>
        <input id="p" type="password" maxlength="120" dir="ltr" autocomplete="new-password">
        <div class="hint">8 حروف على الأقل.</div></div>
      <div><label for="p2">كلمة السر تاني</label>
        <input id="p2" type="password" maxlength="120" dir="ltr" autocomplete="new-password"></div>
      <div class="err" id="err"></div>
      <button class="go" id="go" disabled>ابدأ</button>
      <div class="note">بعد ما تدوس «ابدأ» البرنامج بيجهّز قاعدة البيانات — أول مرة بتاخد شوية ثواني.</div>
    </div>
    <script>
      var u=document.getElementById('u'),p=document.getElementById('p'),p2=document.getElementById('p2'),
          err=document.getElementById('err'),go=document.getElementById('go');
      function fail(m){err.textContent=m;err.style.display='block';}
      function hide(){err.style.display='none';}
      function paint(){
        var a=p.value,b=p2.value;
        go.disabled=!(a.length>=8&&a===b);
        if(a&&a.length<8)fail('كلمة السر قصيرة — 8 حروف على الأقل.');
        else if(a&&b&&a!==b)fail('الكلمتين مش زي بعض.');
        else hide();
      }
      [u,p,p2].forEach(function(e){e.addEventListener('input',paint);});
      document.getElementById('x').onclick=function(){window.close();};
      function submit(){
        var a=p.value,b=p2.value;
        if(a.length<8){fail('كلمة السر قصيرة — 8 حروف على الأقل.');p.focus();return;}
        if(a!==b){fail('الكلمتين مش زي بعض.');p2.focus();return;}
        hide();go.disabled=true;go.textContent='بنجهّز…';
        if(window.__mahalSubmit)window.__mahalSubmit({u:(u.value||'admin').trim(),p:a});
      }
      go.onclick=submit;
      document.addEventListener('keydown',function(e){if(e.key==='Enter')submit();});
      u.focus();u.select();
    </script></body></html>`;
  return "data:text/html;charset=utf-8," + encodeURIComponent(html);
}

function createSplash() {
  try {
    splash = new BrowserWindow({ width: 520, height: 330, frame: false, transparent: false,
      resizable: false, minimizable: false, maximizable: false, fullscreenable: false,
      alwaysOnTop: true, center: true, backgroundColor: BRAND_BG, title: "Mahal", icon: APP_ICON,
      show: false, webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true } });
    splash.once("ready-to-show", () => { try { if (splash && !splash.isDestroyed()) { splash.show(); splash.focus(); } } catch {} });
    splash.loadURL(splashHTML());
    log("splash: shown (logo)");
  } catch (e) { log("splash: failed " + e.message); splash = null; }
}

/** بيغيّر نص شاشة الانتظار للمرحلة الحالية — عشان المستخدم يشوف إن فيه حاجة بتحصل. */
function splashStage(text) {
  try {
    if (splash && !splash.isDestroyed()) {
      splash.webContents.executeJavaScript(
        "var s=document.querySelector('.s'); if(s) s.textContent=" + JSON.stringify(String(text || "")) + ";")
        .catch(() => {});
    }
  } catch {}
}

function closeSplash() {
  if (!splash) return;
  try { if (!splash.isDestroyed()) splash.destroy(); log("splash: closed"); } catch (e) { log("splash: close failed " + e.message); }
  splash = null;
}

/**
 * أول تشغيل: شاشة صغيرة فيها الاسم وكلمة السر. بترجع {u,p} لما يدوس «ابدأ»،
 * أو null لو قفل الشباك. مفيش أي إدخال في الكونسول.
 */
function askFirstAdmin() {
  return new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v && v.p ? v : null); } };
    let w = null;
    try {
      w = new BrowserWindow({ width: 560, height: 560, frame: false, resizable: false, alwaysOnTop: true,
        backgroundColor: BRAND_BG, title: "Mahal", icon: APP_ICON, show: false,
        webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true } });
    } catch (e) { log("setup: window failed " + e.message); return finish(null); }
    const splashHide = () => { try { if (splash && !splash.isDestroyed()) splash.hide(); } catch {} };
    const splashShow = () => { try { if (splash && !splash.isDestroyed()) splash.show(); } catch {} };
    w.once("closed", () => { splashShow(); finish(null); });
    w.webContents.once("did-finish-load", () => {
      w.webContents.executeJavaScript("new Promise((r) => { window.__mahalSubmit = r; })")
        // الشباك بيتقفل فورًا بعد ما يبعت: التجهيز بياخد ثواني، والشباك لو فضل مفتوح
        // بيبان كأنه واقف (الزر متعطّل من غير أي رسالة) والمستخدم مش عارف إيه بيحصل.
        .then((v) => { finish(v); try { if (w && !w.isDestroyed()) w.close(); } catch {} })
        .catch(() => { finish(null); try { if (w && !w.isDestroyed()) w.close(); } catch {} });
    });
    w.once("ready-to-show", () => { try { if (!w.isDestroyed()) { w.show(); w.focus(); } } catch {} });
    splashHide();
    w.loadURL(setupHTML());
    log("setup: asking for the first account (in the app window, no console)");
  });
}

/**
 * ملفات التحديث اللي كانت مقفولة وقت التحديث اتكتبت جنبها باسم <الملف>.mahalnew.
 * هنا بنبدّلها قبل ما البرنامج يشغّل أي حاجة — بمحاولات، ولو لسه مقفولة بنسيبها للفتح اللي بعده.
 * (ده اللي بيخلي التحديث يوصل للنسخة الجديدة حتى لو الأنتي فيرس كان ماسك ملف وقت النسخ.)
 */
async function applyPendingFiles() {
  const listPath = path.join(ROOT, "..", "pending-files.json");
  let list = [];
  try { list = JSON.parse(fs.readFileSync(listPath, "utf8")); } catch { return; }
  if (!Array.isArray(list) || !list.length) { try { fs.unlinkSync(listPath); } catch {} return; }
  const left = [];
  let swapped = 0;
  for (const e of list) {
    const dst = e && (e.dst || e.target);
    if (!dst) continue;
    const nw = (e && e.new) || dst + ".mahalnew";
    if (!fs.existsSync(nw)) continue;
    let done = false;
    for (let i = 0; i < 8 && !done; i++) {
      try { fs.renameSync(nw, dst); done = true; }
      catch { await sleep(250); }
    }
    if (done) { swapped++; log("pending: بدّلت " + dst); }
    else { left.push(e); log("pending: لسه مقفول — هجرّب تاني في الفتح الجاي: " + dst); }
  }
  try {
    if (left.length) fs.writeFileSync(listPath, JSON.stringify(left, null, 1), "utf8");
    else fs.unlinkSync(listPath);
  } catch {}
  if (swapped) log("pending: اتبدّل " + swapped + " ملف من التحديث قبل التشغيل");
}

/**
 * وضع العميل: الجهاز ده مالوش داتا ولا باك اند — نافذة واحدة بتفتح على اللابتوب.
 * لو اللابتوب مش بيرد، بتظهر شاشتنا (مش شاشة متصفح) وفيها العنوان، وبتجرّب كل ٥ ثواني لوحدها.
 */
function clientOffline(reason) {
  const q = new URLSearchParams({ why: String(reason || ""), server: String(MODE.server || ""),
    name: String(MODE.device_name || "") });
  return win.loadFile(path.join(__dirname, "client-offline.html"), { search: q.toString() });
}

function clientWatch_install() {
  win.webContents.on("did-fail-load", (_e, code, desc, url) => {
    if (!url || !MODE.server || !url.startsWith(MODE.server)) return;
    if (code === -3) return;                       // مقاطعة تحميل عادية
    log("client: lost the laptop (" + code + " " + desc + ")");
    clientOffline("اللابتوب مش بيرد (" + desc + ")");
    clientWatch();
  });
}

function clientWatch() {
  const { probeServer, loginUrl } = require("./mode");
  if (clientTimer) clearInterval(clientTimer);
  clientTimer = setInterval(() => {
    probeServer(MODE.server, 3000, (ok) => {
      if (!ok) return;
      if (clientTimer) { clearInterval(clientTimer); clientTimer = null; }
      try { win.loadURL(clientUrl()); } catch {}
    });
  }, 5000);
}

/** شاشة أول مرة على جهاز عميل: عنوان اللابتوب + «جرّب»، وبعدها بيتحفظ ويفتح على طول. */
function clientAskAddress() {
  return new Promise((resolve) => {
    try { win.loadFile(path.join(__dirname, "client-setup.html")); } catch { resolve(null); return; }
    try { win.show(); closeSplash(); } catch {}
    win.webContents.once("did-finish-load", () => {
      win.webContents.executeJavaScript("new Promise((r) => { window.__mahalMode = r; })")
        .then((v) => resolve(v)).catch(() => resolve(null));
    });
  });
}


/** استكشاف الأجهزة الرئيسية على الشبكة قبل أي قرار: نفس بروتوكول الباك اند (UDP 47823). */
function lanProbe(timeoutMs) {
  const dgram = require("dgram");
  return new Promise((resolve) => {
    const found = new Map();
    let sock;
    try { sock = dgram.createSocket({ type: "udp4", reuseAddr: true }); } catch { return resolve([]); }
    const finish = () => { try { sock.close(); } catch {} resolve(Array.from(found.values())); };
    const timer = setTimeout(finish, Math.max(600, timeoutMs || 1800));
    sock.on("message", (buf, rinfo) => {
      let j = null;
      try { j = JSON.parse(String(buf)); } catch { return; }
      if (!j || j.app !== "mahal") return;
      const ip = (rinfo && rinfo.address) || "";
      found.set(ip || j.url || "", { ip, host: j.host || "", url: j.url || "", port: j.port || 0 });
    });
    sock.on("error", finish);
    sock.bind(() => {
      try { sock.setBroadcast(true); } catch {}
      const targets = ["255.255.255.255"];
      const os = require("os");
      Object.values(os.networkInterfaces()).forEach((list) => (list || []).forEach((n) => {
        if (n.family === "IPv4" && !n.internal) {
          targets.push(n.address);
          const p = n.address.split(".");
          if (p.length === 4) targets.push(p.slice(0, 3).concat("255").join("."));
        }
      }));
      targets.forEach((t) => { try { sock.send(Buffer.from("MAHAL?"), 47823, t); } catch {} });
    });
  });
}

/** أول تشغيل: نسأل إزاي الجهاز يشتغل. الاختيار الافتراضي عميل لو فيه رئيسي، والرئيسي بتأكيد. */
function askRole(peers) {
  return new Promise((resolve) => {
    const page = path.join(__dirname, "client-choice.html");
    // الملف لو مش موجود في الباكدج: الجهاز بيكمّل رئيسي زي أول تشغيل العادي.
    // قبل كده كان loadFile بيفشل والوعد مبيتحلّش والشباك يفضل أسود من غير أي رسالة.
    if (!fs.existsSync(page)) {
      log("setup: client-choice.html missing — treating this PC as the main one");
      resolve(null);
      return;
    }
    const q = "?peers=" + encodeURIComponent(JSON.stringify(peers || []));
    let done = false;
    const finish = (v, why) => {
      if (done) return;
      done = true;
      if (why) log("setup: role screen failed (" + why + ") — treating this PC as the main one");
      resolve(v);
    };
    try { win.loadFile(page, { search: q }); } catch (e) { finish(null, e.message); return; }
    try { win.show(); closeSplash(); } catch {}
    // أي فشل في التحميل بينتهي فورًا (رئيسي) بدل ما نستنى وعد مش هيوصل أبدًا
    win.webContents.once("did-fail-load", (_e, code, desc) => finish(null, code + " " + desc));
    win.webContents.once("did-finish-load", () => {
      win.webContents.executeJavaScript("new Promise((r) => { window.__mahalChoice = r; })")
        .then((v) => finish(v)).catch((e) => finish(null, e.message));
    });
    setTimeout(() => finish(null, "timeout"), 60000);
  });
}


/** رابط العميل مع هوية الرئيسي في العنوان: الشريط بيعرض «متصل بالجهاز الرئيسي: …». */
function clientUrl() {
  const { loginUrl } = require("./mode");
  const base = loginUrl(MODE.server);
  if (!base) return "";
  let host = "";
  try { host = new URL(MODE.server).host; } catch { host = String(MODE.server || ""); }
  const q = "client=1&host=" + encodeURIComponent(host) + "&name=" + encodeURIComponent(PEER_NAME || "");
  return base + (base.indexOf("?") >= 0 ? "&" : "?") + q;
}

async function clientBoot() {
  const { probeServer, loginUrl } = require("./mode");
  loaded = true;
  clearTimeout(slowTimer);
  clientWatch_install();
  if (!MODE.server) {
    log("client: no server address — asking for one");
    const pick = await clientAskAddress();
    const clean = require("./mode").cleanServer(pick && pick.server);
    if (!clean) { log("client: no address typed, staying closed"); app.quit(); return; }
    const where = saveMode({ mode: "client", server: clean, device_name: MODE.device_name || "" });
    log("client: address saved in " + (where || "(failed)"));
    MODE.server = clean;
    win.webContents.removeAllListeners("did-fail-load");
    clientWatch_install();
    win.loadURL(clientUrl());
    return;
  }
  log("client mode → " + MODE.server);
  try { win.setTitle("Mahal — متصل بالجهاز الرئيسي " + (PEER_NAME || MODE.server)); } catch {}
  probeServer(MODE.server, 4000, (ok, why) => {
    if (ok) {
      log("client: laptop answers, opening " + loginUrl(MODE.server));
      win.loadURL(clientUrl());
    } else {
      log("client: laptop did not answer (" + why + ")");
      clientOffline("اللابتوب مش بيرد (" + why + ")");
      clientWatch();
    }
    try { win.show(); closeSplash(); } catch {}
  });
}

async function boot() {
  createSplash();          // أول حاجة على الشاشة: اللوجو — قبل أي خطوة تانية
  win = new BrowserWindow({ width: 1366, height: 768, backgroundColor: BRAND_BG, show: false,
    title: TRIAL ? "MAM ERP — نسخة تجريبية (بيانات منفصلة)" : "MAM ERP", icon: APP_ICON,
    autoHideMenuBar: true, webPreferences: { contextIsolation: true } });
  wireRetry(win);
  // X بتاعة ويندوز لازم تقفل البرنامج: صفحات البيع والمشتريات بتحط beforeunload لمنع
  // الخروج بالغلط من الشاشة، وإلكترون كان بيحترمه ويخلي الشباك مايتقفلش خالص.
  // هنا بنسمح بالإغلاق، وبعدها بنقفل عمليات البايثون والويب اللي ورا.
  try {
    win.webContents.on("will-prevent-unload", (e) => {
      log("close: page tried to block unload — closing anyway");
      e.preventDefault();
    });
  } catch (e) { log("close hook failed " + e.message); }
  win.on("close", () => {
    log("close: window closing — stopping background processes");
    children.forEach((c) => { try { c.kill(); } catch {} });
  });
  // مفيش صفحة وسيطة في الشباك الرئيسي: بيفضل مخفي لحد ما البرنامج يبقى جاهز، واللوجو هو اللي ظاهر.
  try {
    // 0) أي ملفات تحديث كانت مقفولة وقت التحديث بتتبدّل هنا، قبل تشغيل أي حاجة
    await applyPendingFiles();
    // أول تشغيل: قبل أي حاجة، بنشوف إزاي الجهاز يشتغل — عميل على رئيسي موجود، ولا رئيسي.
    // القرار بيتحفظ في mode.json، فبعد كده الجهاز بيفتح على طول.
    if (!fs.existsSync(MODE_FILE) && !MODE.problem) {
      log("first run: probing the network for a main PC");
      log("first run: lan probe start");
      const peers = await lanProbe(1800);
      log("first run: lan probe done");
      log("first run: peers=" + JSON.stringify(peers));
      log("first run: asking the role screen (before)");
      const pick = await askRole(peers);
      log("first run: role screen answered " + JSON.stringify(pick));
      if (!pick) { log("first run: no choice made"); }
      if (pick && pick.choice === "client") {
        const clean = require("./mode").cleanServer(pick.server);
        if (clean) {
          saveMode({ mode: "client", server: clean, device_name: "" });
          MODE.mode = "client"; MODE.server = clean;
          if (pick.name) PEER_NAME = pick.name;
        }
      } else if (pick && pick.choice === "server") {
        saveMode({ mode: "server", server: "", device_name: "" });
        MODE.mode = "server";
      } else if (pick && pick.choice === "manual") {
        MODE.mode = "client";
      }
    }
    // وضع العميل: مفيش بايثون ولا قاعدة بيانات ولا بورتات — نافذة على اللابتوب وبس.
    if (MODE.mode === "client") { await clientBoot(); return; }
    // 0ب) اقفل أي نسخة قديمة من البرنامج نفسه، واستنى البورت يفضى فعلاً
    log("step 1/6: cleaning stale processes");
    const killed = killStale();
    for (const p of [BACK_PORTS[0], WEB_PORTS[0]]) await waitFree(p, killed ? 10000 : 1500);

    // 1) البورتات بتتختار قبل أي تشغيل
    log("step 2/6: picking ports");
    const backPort = await pickPort("api", BACK_PORTS);
    const webPort = await pickPort("web", WEB_PORTS);
    const firstBack = backPort, firstWeb = webPort;
    log("step 3/6: database check + migration");
    splashStage("بنجهّز قاعدة البيانات…");
    await prepareDb();
    const mig = spawnSync(PY, ["-m", "alembic", "upgrade", "head"], { cwd: BACKEND, env: env(firstBack, firstWeb), windowsHide: true });
    log("alembic: " + (mig.status === 0 ? "ok" : "FAILED\n" + (mig.stderr || mig.stdout || "").toString()));
    if (mig.status !== 0) throw new Error("تعذر تجهيز قاعدة البيانات");
    log("step 4/6: first admin seed");
    splashStage("بنعمل حسابك…");
    // عدد المستخدمين قبل أي حاجة: صفر = أول تشغيل، فبناخد الاسم وكلمة السر في شاشة جوه البرنامج
    // (مش في شباك أسود زي الأول). بعدها الـseed بيتشغّل بالبيانات دي.
    const countUsers = () => {
      const r = spawnSync(PY, ["-c",
        "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);print(c.execute('select count(*) from users').fetchone()[0])", DB],
        { cwd: BACKEND, env: env(firstBack, firstWeb), windowsHide: true });
      return parseInt(String(r.stdout || "0").trim(), 10) || 0;
    };
    let users = countUsers();
    log("users before seed: " + users);
    let creds = null;
    if (users === 0) {
      creds = await askFirstAdmin();
      if (!creds) throw new Error("FIRST_RUN_CANCELLED|اتقفلت شاشة أول تشغيل قبل ما تكتب الحساب");
      log("setup: first account typed in the app (user=" + String(creds.u || "").slice(0, 40) + ")");
    }
    // البايثون المدمج على ويندوز معزول بـ`python3xx._pth`، فمجلد الشغل مش في sys.path:
    // `-m app.cli` بيرجع ModuleNotFoundError: No module named 'app' وقاعدة تفضل من غير مستخدم —
    // والمشتري بيكتب اسم وكلمة سر ومش يقدر يدخل. فبنحط مسار الباك إند في sys.path بنفسنا.
    const SEED_CODE = "import sys,os;sys.path.insert(0,os.getcwd());import runpy;sys.argv=['cli','seed'];runpy.run_module('app.cli',run_name='__main__')";
    const seedEnv = { ...env(firstBack, firstWeb) };
    if (creds) {
      seedEnv.FIRST_ADMIN_USERNAME = String(creds.u || "").trim() || "admin";
      seedEnv.FIRST_ADMIN_PASSWORD = String(creds.p || "");
    }
    const seed = spawnSync(PY, ["-c", SEED_CODE], { cwd: BACKEND, env: seedEnv, windowsHide: true });
    log("seed: " + (seed.status === 0 ? "ok" : "skip " + (seed.stderr || "").toString().slice(0, 400)));
    // بوابة: قاعدة من غير ولا مستخدم = مشتري مقفول بره البرنامج. بنوقف برسالة واضحة بدل ما نفتحله شاشة.
    users = countUsers();
    log("users after seed: " + users);
    if (users === 0) {
      // سبب فشل الحساب لازم يوصل للمستخدم في تقرير الخطأ، مش يتكتب في اللوج وبس
      const why = String((seed.stderr || seed.stdout || "")).trim().split("\n").slice(-6).join(" | ").slice(0, 500);
      throw new Error("مفيش مستخدم اتخلق في قاعدة البيانات — مفيش حد هيعرف يدخل" + (why ? " || سبب الـseed: " + why : ""));
    }

    // 2) الباك إند على البورت المتختار (ولو وقع، اللي بعده)
    log("step 5/6: starting api");
    splashStage("بنشغّل البرنامج…");
    log(`python: ${PY} (exists=${fs.existsSync(PY)})`);
    try {
      const ver = spawnSync(PY, ["--version"], { windowsHide: true });
      log("python --version: " + String(ver.stdout || ver.stderr || "").trim() + " (status " + ver.status + ")");
    } catch (e) { log("python --version failed: " + e.message); }
    log(`app/main.py: ${fs.existsSync(path.join(BACKEND, "app", "main.py"))} | data: ${DATA} | db: ${DB}`);
    const back = await startOnPorts("api", [backPort, ...BACK_PORTS.filter((x) => x !== backPort)],
      (port) => run(PY, ["-m", "uvicorn", "app.main:app", "--host", API_HOST, "--port", String(port),
        "--log-level", "error"], BACKEND, "api", env(port, firstWeb)),
      // أول تشغيل على قاعدة كبيرة بياخد وقت (migration + فحص الجداول) — دقيقتين ونص مهلة،
      // ولو العملية لسه عايشة بنستنى شوية كمان بدل ما نقتلها.
      (port) => `http://127.0.0.1:${port}/health`, 150000);

    // 3) الويب على البورت المتختار، وبيروح للباك إند اللي اشتغل فعلاً
    // مراقب: الشاشة ما تقعدش ساكتة على «بنجهّز البرنامج» للأبد.
    slowTimer = setTimeout(() => {
      if (loaded) return;
      log("WATCHDOG: 45s and the app is not open yet — showing the slow-start screen");
      try { closeSplash(); } catch {}
      try { win.show(); } catch {}
      try { win.loadURL(slowPage()); } catch {}
    }, 45000);
    log("step 6/6: starting web");
    splashStage("بنجهّز الشاشات…");
    const web = await startOnPorts("web", [webPort, ...WEB_PORTS.filter((x) => x !== webPort)],
      // process.execPath في النسخة المبنية هو MAM ERP.exe — من غير ELECTRON_RUN_AS_NODE
      // كان بيقوم بنسخة تانية من البرنامج كله تقتل الـAPI. ده كان سبب الانهيار عند r200.
      (port) => run(process.execPath, [path.join(WEB, "server.js")], WEB, "web",
        { ...env(back.port, port), ELECTRON_RUN_AS_NODE: "1" }),
      (port) => `http://127.0.0.1:${port}/login`, 60000);

    stateFile(back.port, web.port);
    if (SHARE.enabled) {
      // البورت الحقيقي اللي الويب مسكه بيتكتب في نفس الملف، عشان كارت الإعدادات يعرض العنوان الصح
      // اللي الجهاز التاني يكتبه — مش رقم متوقع.
      try {
        fs.writeFileSync(path.join(app.getPath("userData"), "lan-share.json"),
          JSON.stringify({ enabled: true, port: web.port }), "utf8");
      } catch {}
      log("lan-share: open on the network, web port " + web.port + " (api " + back.port + ")");
    }
    log("opening window on " + web.port);
    await win.loadURL(`http://127.0.0.1:${web.port}/login`);
    loaded = true; clearTimeout(slowTimer);
    win.show();              // البرنامج جاهز: بنقفل اللوجو وبنفتح الشاشة
    closeSplash();
    log(`app loaded on ${web.port} (api ${back.port})`);
    if (process.env.MAM_SHOT) {
      await new Promise((r) => setTimeout(r, 4000));
      const img = await win.webContents.capturePage();
      fs.writeFileSync(process.env.MAM_SHOT, img.toPNG());
      log("screenshot written to " + process.env.MAM_SHOT);
    }
  } catch (e) {
    log("BOOT FAILED: " + (e && e.message) + "\n" + (e && e.stack ? e.stack : ""));
    loaded = true; clearTimeout(slowTimer);
    closeSplash();
    try { win.show(); } catch {}   // صفحة الخطأ لازم تبان، والشباك كان مخفي
    for (const k of Object.keys(childOut)) {
      if (childOut[k] && childOut[k].length) log(`--- ${k} last output ---\n  ` + childOut[k].slice(-30).join("\n  "));
    }
    let reportPath = "";
    try {
      reportPath = path.join(desktopDir(), "mahal-error.txt");
      const body = `Mahal error report\nSHELL BUILD ${SHELL_BUILD}\nwhen: ${new Date().toISOString()}\n` +
        `error: ${e && e.message}\n\n--- app.log tail ---\n` + logTail(120);
      fs.writeFileSync(reportPath, body, "utf8");
      log("error report written to " + reportPath);
    } catch (err) { log("could not write error report: " + err.message); }
    const msg = String((e && e.message) || "");
    if (msg.startsWith("DB_SET_ASIDE|")) {
      const [, asidePath, rev] = msg.split("|");
      win.loadURL(page("قاعدتك إصدارها قديم ومش هنقدر نرقّيها تلقائياً",
        `إصدار قاعدة البيانات عندك (<b dir="ltr">${rev}</b>) مش معروف للنسخة الجديدة، فالبرنامج ما رقّاهاش.<br><br>` +
        `بياناتك الأصلية سليمة ومحفوظة في:<br><b dir="ltr">${asidePath}</b><br><br>` +
        `والبرنامج فتح نسخة جديدة فاضية عشان ما يشتغلش على بيانات نص مترقّية.<br>` +
        `<b>متبعتش حد «يصلّح» القاعدة بنفسه.</b> كلّم ${SUPPORT} وهو هيحدد الخطوة الصح.`));
      return;
    }
    if (msg.startsWith("FIRST_RUN_CANCELLED|")) {
      win.loadURL(page("لسه محتاج تعمل حساب البرنامج",
        "البرنامج بياخد اسم المستخدم وكلمة السر أول مرة عشان تقدر تدخل.<br>" +
        "افتحه تاني وكمّل الخطوة دي — بياناتك ما اتلمستش، ومفيش أي حاجة اتغيرت."));
      return;
    }
    if (msg.startsWith("LEGACY_MIGRATION_FAILED|")) {
      const [, from, why] = msg.split("|");
      win.loadURL(page("في نسخة قديمة محتاجة تتنقل الأول",
        `عندك بيانات البرنامج القديمة في:<br><b dir="ltr">${from}</b><br>` +
        `والبرنامج ما قدرش ينسخها لمكانها الجديد، فمفتحش خالص عشان ما يشتغلش على بيانات ناقصة.<br>` +
        `السبب: <b dir="ltr">${why || ""}</b><br><br>` +
        `اتأكد إن مفيش نسخة تانية من البرنامج شغالة، وإن فيه مساحة على القرص، وبعدين افتح البرنامج تاني. ` +
        `بياناتك القديمة زي ما هي ما اتلمستش. لو محتاج مساعدة: ${SUPPORT}`));
      return;
    }
    win.loadURL(page("مش قادر يفتح البرنامج",
      `حصلت مشكلة والبرنامج وقف.<br>السبب: <b dir="ltr">${String((e && e.message) || "غير معروف").replace(/[<>&]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" }[c]))}</b><br><br>` +
      `جرّب تقفل البرنامج وتفتحه تاني، ولو المشكلة زي ما هي ابعت الملف ده للرقم ${SUPPORT}:<br><b dir="ltr">${reportPath || "app.log"}</b>`,
      `<pre>${(Object.keys(childOut).map((k) => `--- ${k} ---\n` + (childOut[k] || []).slice(-30).join("\n")).join("\n") || logTail())
        .replace(/[<>&]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" }[c]))}</pre>`));
  }
}

app.whenReady().then(boot);
app.on("window-all-closed", () => { children.forEach((c) => { try { c.kill(); } catch {} }); app.quit(); });
app.on("before-quit", () => { children.forEach((c) => { try { c.kill(); } catch {} }); });
