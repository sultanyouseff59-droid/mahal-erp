// MAM ERP desktop shell: one window, starts the backend and the web server, opens the app.
const MAM_BUILD = "v10.12.53-r152"; // the updater reads this to prove the shell arrived
const { app, BrowserWindow, dialog, shell } = require("electron");
const { spawn, spawnSync } = require("child_process");
const path = require("path");
// Trial build: its own app-data folder, named so it cannot collide with any MAM ERP or Mahal
// install that already exists on the machine.
try { app.setPath("userData", path.join(app.getPath("appData"), "Mahal Trial")); } catch {}

const fs = require("fs");
const http = require("http");

// تسريع كارت الشاشة مقفول افتراضيًا: أجهزة كتير بتطلع «Failed to create GLES3 context» و
// «Network service crashed» والشاشة بترعش. المفتاح في الإعدادات (hardware.json) يرجّعه.
let HW_ACCEL = false;
try {
  const _hj = JSON.parse(fs.readFileSync(path.join(app.getPath("userData"), "hardware.json"), "utf8"));
  HW_ACCEL = _hj && _hj.hardware_acceleration === true;
} catch {}
try {
  if (!HW_ACCEL) {
    app.disableHardwareAcceleration();
    app.commandLine.appendSwitch("disable-gpu");
    app.commandLine.appendSwitch("disable-gpu-compositing");
    app.commandLine.appendSwitch("disable-gpu-sandbox");
  }
} catch {}

const ROOT = process.env.MAM_RESOURCES || (app.isPackaged ? process.resourcesPath : __dirname);
const BACKEND = path.join(ROOT, "backend");
const WEB = path.join(ROOT, "web");
// Trial build: one fixed, private data folder of its own. It never reads or writes any other
// MAM/Mahal folder on the machine, so a trial install cannot touch a real shop database.
const DATA = path.join(app.getPath("userData"), "data");
const LOGS = path.join(path.dirname(DATA), "logs");
fs.mkdirSync(DATA, { recursive: true });
fs.mkdirSync(LOGS, { recursive: true });
const DB = path.join(DATA, "mam.db");
const LOGFILE = path.join(LOGS, "app.log");
const PY = process.env.MAM_PYTHON || (process.platform === "win32" ? path.join(ROOT, "python", "python.exe") : "python3");
const BACK_PORT = Number(process.env.MAM_BACK_PORT || 8031);
const WEB_PORT = Number(process.env.MAM_WEB_PORT || 3041);

const log = (m) => { try { fs.appendFileSync(LOGFILE, `[${new Date().toISOString()}] ${m}\n`); } catch {} };
const logTail = (n = 40) => { try { return fs.readFileSync(LOGFILE, "utf8").trim().split("\n").slice(-n).join("\n"); } catch { return ""; } };

function secret() {
  const p = path.join(DATA, "secret.txt");
  try { const s = fs.readFileSync(p, "utf8").trim(); if (s.length >= 32) return s; } catch {}
  const s = require("crypto").randomBytes(32).toString("hex");
  fs.writeFileSync(p, s, { mode: 0o600 });
  return s;
}

function writeWebPort(port) {
  try {
    const dir = path.dirname(DB);
    fs.mkdirSync(dir, { recursive: true });
    const p = Number(port || WEB_PORT);
    fs.writeFileSync(path.join(dir, "web-port.txt"), String(p), "utf8");
    // Delete before writing: a value left behind by a killed instance must never outlive it.
    try { fs.rmSync(path.join(dir, "shell-state.json"), { force: true }); } catch {}
    fs.writeFileSync(path.join(dir, "shell-state.json"), JSON.stringify({
      build: MAM_BUILD, web_port: p, back_port: BACK_PORT, pid: process.pid,
      at: new Date().toISOString() }), "utf8");
    return p;
  } catch { return WEB_PORT; }
}

// The port the web server is really on: ask the OS which port the server process listens on,
// so nothing downstream has to trust a number written in code.
function realWebPort(pid) {
  try {
    if (process.platform === "win32") {
      const out = require("child_process").execFileSync("powershell",
        ["-NoProfile", "-Command",
          "(Get-NetTCPConnection -OwningProcess " + pid + " -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort) -join ','"],
        { encoding: "utf8", timeout: 15000 });
      const ports = String(out).split(",").map((x) => parseInt(x, 10)).filter((n) => n > 0);
      return ports.length ? ports[0] : WEB_PORT;
    }
    const lines = require("fs").readFileSync("/proc/net/tcp", "utf8").split("\n").slice(1);
    for (const line of lines) {
      const f = line.trim().split(/\s+/);
      if (f.length > 9 && Number(f[9]) === pid && f[3] === "0A") return parseInt(f[1].split(":")[1], 16);
    }
  } catch {}
  return WEB_PORT;
}

function env() {
  return { ...process.env, DATABASE_URL: "sqlite:///" + DB.replace(/\\/g, "/"),
    SECRET_KEY: secret(), ENVIRONMENT: "production", MAM_SQLITE_STRICT: "1",
    PYTHONUNBUFFERED: "1", PYTHONIOENCODING: "utf-8",
    PORT: String(WEB_PORT), HOSTNAME: "0.0.0.0",
    // The backend reads this to build the phone link, so the QR and the firewall rule always name
    // the port the web server is really on, not a number written down somewhere else.
    MAM_WEB_PORT: String(WEB_PORT),
    MAM_APP_DATA: app.getPath("userData"),
    API_INTERNAL_URL: `http://127.0.0.1:${BACK_PORT}` };
}

let win = null, children = [];
function run(cmd, args, cwd, label) {
  log(`start ${label}: ${cmd} ${args.join(" ")}`);
  const p = spawn(cmd, args, { cwd, env: env(), windowsHide: true });
  p.stdout.on("data", (d) => log(`[${label}] ${d.toString().trim()}`));
  p.stderr.on("data", (d) => log(`[${label}!] ${d.toString().trim()}`));
  p.on("exit", (c) => log(`[${label}] exited ${c}`));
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

// ---- client mode: a showroom PC that keeps no data of its own.
// The join script writes the laptop's address into server.txt next to the app; when it is there
// this shell never starts a local backend or web server, it just opens that address in its own
// window. One icon, one window, no browser chrome, nothing to configure again.
function remoteServer() {
  const raw = [process.env.MAM_SERVER];
  for (const p of [path.join(ROOT, "server.txt"), path.join(path.dirname(ROOT), "server.txt"),
                   path.join(app.getPath("userData"), "server.txt")]) {
    try { raw.push(fs.readFileSync(p, "utf8").trim()); } catch {}
  }
  const url = raw.find((u) => u && /^https?:\/\//i.test(String(u).trim()));
  return url ? String(url).trim().replace(/\/+$/, "") : "";
}

async function bootClient(server) {
  win = new BrowserWindow({ width: 1366, height: 768, backgroundColor: "#0e1856", show: false,
    title: "محل", autoHideMenuBar: true, webPreferences: { contextIsolation: true } });
  win.once("ready-to-show", () => win.show());
  win.loadURL(page("محل", "بفتح البرنامج على اللابتوب… " + server));
  for (let i = 0; i < 40; i++) {
    try {
      const ok = await new Promise((res) => {
        const req = http.get(server + "/login", { timeout: 4000 }, (r) => { r.resume(); res(r.statusCode && r.statusCode < 500); });
        req.on("error", () => res(false));
        req.on("timeout", () => { req.destroy(); res(false); });
      });
      if (ok) { await win.loadURL(server + "/login"); log("client mode: loaded " + server); return; }
    } catch {}
    await new Promise((r) => setTimeout(r, 1500));
  }
  win.loadURL(page("مش قادر أوصل للابتوب",
    "البرنامج مش لاقي اللابتوب اللي عليه الداتا على الشبكة.<br>" +
    "اتأكد إن اللابتوب مفتوح وعلى نفس الواي فاي، وبعدين اقفل الأيقونة وافتحها تاني.",
    `<p style="font-size:13px">العنوان المسجل: <b>${server}</b></p>`));
}

function page(title, body, extra = "") {
  return "data:text/html;charset=utf-8," + encodeURIComponent(
    `<html dir="rtl"><head><meta charset="utf-8"><style>body{font-family:Segoe UI,Tahoma,sans-serif;background:#0e1856;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;text-align:center}div{max-width:760px}h1{font-size:26px;margin:0 0 14px}p{font-size:16px;line-height:1.9;color:#cfd3ff}pre{text-align:left;direction:ltr;background:#07103b;padding:14px;border-radius:10px;max-height:300px;overflow:auto;font-size:12px;color:#9fb0ff}</style></head><body><div><h1>${title}</h1><p>${body}</p>${extra}</div></body></html>`);
}

async function boot() {
  const server = remoteServer();
  if (server) { await bootClient(server); return; }
  writeWebPort();
  win = new BrowserWindow({ width: 1366, height: 768, backgroundColor: "#0e1856", show: false,
    title: "Mahal", autoHideMenuBar: true, webPreferences: { contextIsolation: true } });
  win.once("ready-to-show", () => win.show());
  win.loadURL(page("Mahal", "بنجهّز البرنامج… أول مرة بتاخد شوية ثواني."));
  try {
    if (!fs.existsSync(DB)) {
      // No database and no chosen password: refuse to invent an account. The first run is a
      // separate step that asks the person for their own admin password.
      log("no database yet - first-time setup required");
      win.loadURL(page("البرنامج لسه ما اتجهزش",
        "شغّل <b>First-time setup</b> الأول مرة واحدة (جنب البرنامج في نفس الفولدر)،<br>" +
        "هيسألك تختار كلمة سر للمستخدم admin، وبعدها افتح البرنامج عادي."));
      return;
    }
    // 1) schema, then the first admin, then the API
    const mig = spawnSync(PY, ["-m", "alembic", "upgrade", "head"], { cwd: BACKEND, env: env() });
    log("alembic: " + (mig.status === 0 ? "ok" : "FAILED\n" + (mig.stderr || mig.stdout || "").toString()));
    if (mig.status !== 0) throw new Error("تعذر تجهيز قاعدة البيانات");
    const seed = spawnSync(PY, ["-m", "app.cli", "seed"], { cwd: BACKEND, env: env() });
    log("seed: " + (seed.status === 0 ? "ok" : "skip " + (seed.stderr || "").toString().slice(0, 400)));
    run(PY, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(BACK_PORT)], BACKEND, "api");
    await waitFor(`http://127.0.0.1:${BACK_PORT}/health`, 60000);
    // 2) the web server, using this same Electron binary as node
    let webBuild = "(missing)";
    try { webBuild = fs.readFileSync(path.join(WEB, ".next", "BUILD_ID"), "utf8").trim(); } catch {}
    log("version: web build " + webBuild + " | app " + require("./package.json").version + " | data " + DATA);
    const webProc = run(process.execPath, [path.join(WEB, "server.js")], WEB, "web");
    await waitFor(`http://127.0.0.1:${WEB_PORT}/login`, 60000);
    const actualPort = realWebPort(webProc.pid);
    writeWebPort(actualPort);
    log("web port (real): " + actualPort);
    await win.loadURL(`http://127.0.0.1:${actualPort}/login`);
    log("app loaded");
    if (process.env.MAM_SHOT) {
      await new Promise((r) => setTimeout(r, 4000));
      const img = await win.webContents.capturePage();
      fs.writeFileSync(process.env.MAM_SHOT, img.toPNG());
      log("screenshot written to " + process.env.MAM_SHOT);
    }
  } catch (e) {
    log("BOOT FAILED: " + (e && e.message));
    win.loadURL(page("مش قادر يفتح البرنامج", String(e && e.message || e) + "<br>الملف ده فيه تفاصيل الخطأ — ابعته للدعم.",
      `<pre>${logTail().replace(/[<>&]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" }[c]))}</pre>`));
  }
}

app.whenReady().then(boot);
app.on("window-all-closed", () => { children.forEach((c) => { try { c.kill(); } catch {} }); app.quit(); });
app.on("before-quit", () => { children.forEach((c) => { try { c.kill(); } catch {} }); });
