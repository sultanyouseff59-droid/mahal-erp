// بوابة الإصدار: بتشغّل نسخة العميل زي ما العميل بيشغّلها (بمحاكاة ويندوز على لينكس)،
// وبتتأكد من 3 حاجات قبل أي رفع: الباك إند سامع، الويب بيرد 200 على /login، والدخول بحساب جديد شغال.
// الاستخدام: node release-gate.js <مجلد app95> [بورتات محجوزة...]
const { spawn } = require("child_process");
const net = require("net");
const http = require("http");
const fs = require("fs");
const path = require("path");

const APP = process.argv[2];
if (!APP) { console.error("usage: node release-gate.js <app95 dir>"); process.exit(2); }
const DATA = fs.mkdtempSync("/tmp/gate-");
const BLOCK = [3041, 3042, 8031];
const PASSWORD = "GateTest12345";

process.env.MAM_RESOURCES = path.join(APP, "resources");
process.env.MAM_PYTHON = process.env.MAM_PYTHON || "/workspace/mahal/.venv/bin/python";
process.env.MAM_USERDATA = DATA;
process.env.FIRST_ADMIN_PASSWORD = PASSWORD;
process.env.FIRST_ADMIN_USERNAME = "gate";
process.env.DATABASE_URL = "sqlite:///" + path.join(DATA, "gate.db");

const blockers = [];
for (const p of BLOCK) { const s = net.createServer(); s.on("error", () => {}); s.listen(p, "127.0.0.1"); blockers.push(s); }

// نحتاج نوجّه userData بتاع المحاكي لمجلد الاختبار
const Module = require("module");
const origLoad = Module._load;
Module._load = function (req, parent, isMain) {
  if (req === "electron") return require("/tmp/node_modules/electron/index.js");
  return origLoad.apply(this, arguments);
};
process.env.HOME = DATA;

function get(url) {
  return new Promise((resolve) => {
    const req = http.get(url, (r) => { let b = ""; r.on("data", (d) => (b += d)); r.on("end", () => resolve({ status: r.statusCode, body: b })); });
    req.on("error", () => resolve({ status: 0, body: "" }));
  });
}
function post(url, body) {
  return new Promise((resolve) => {
    const data = JSON.stringify(body);
    const u = new URL(url);
    const req = http.request({ hostname: u.hostname, port: u.port, path: u.pathname, method: "POST",
      headers: { "Content-Type": "application/json", "x-mam-client": "web", "Content-Length": Buffer.byteLength(data) } },
      (r) => { let b = ""; r.on("data", (d) => (b += d)); r.on("end", () => resolve({ status: r.statusCode, body: b })); });
    req.on("error", () => resolve({ status: 0, body: "" }));
    req.write(data); req.end();
  });
}

const started = Date.now();
require(path.join(APP, "resources", "app", "main.js"));

(async () => {
  // فولدر البيانات ممكن يكون <DATA>/Mahal (المسار المعزول) أو <DATA>/userData (الشل القديم)
  const candidates = [path.join(DATA, "Mahal", "data", "ports.json"), path.join(DATA, "userData", "data", "ports.json")];
  let ports = null, portsFile = "";
  for (let i = 0; i < 120; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    for (const f of candidates) {
      if (fs.existsSync(f)) { try { ports = JSON.parse(fs.readFileSync(f, "utf8")); portsFile = f; break; } catch {} }
    }
    if (ports) break;
    if (Date.now() - started > 110000) break;
  }
  if (!ports) { console.log("GATE FAIL: البرنامج ما كتبش ports.json — البوت ما كملش"); process.exit(1); }
  const web = `http://127.0.0.1:${ports.web_port}`;
  const login = await get(web + "/login");
  console.log(`GATE data_folder=${path.relative(DATA, path.dirname(portsFile))}`);
  console.log(`GATE api_port=${ports.back_port} web_port=${ports.web_port}`);
  console.log(`GATE /login -> ${login.status}`);
  const auth = await post(web + "/api/session/login", { username: "gate", password: PASSWORD, remember: true });
  console.log(`GATE login(fresh account) -> ${auth.status}`);
  const ok = login.status === 200 && auth.status === 200 && ports.back_port !== 8031 && ports.web_port !== 3041;
  console.log(ok ? "GATE PASS" : "GATE FAIL");
  blockers.forEach((b) => b.close());
  process.exit(ok ? 0 : 1);
})();
