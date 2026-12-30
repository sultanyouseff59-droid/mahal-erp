// وضع الجهاز: «server» = اللابتوب اللي عليه الداتا، «client» = جهاز في المعرض بيفتح على اللابتوب.
//
// الملف بيتقرا من جنب البرنامج (mode.json). مفيش ملف = وضع خادم، وده معناه إن أي جهاز متسطّب
// قديم أو جديد بيفضل شغال زي r323 بالحرف من غير أي تغيير.
//
// الشكل:
//   { "mode": "server" }
//   { "mode": "client", "server": "http://192.168.1.20:3041", "device_name": "كاشير ٢" }
//
// الملف ده بيتقرا قبل أي حاجة تانية في الشل، ومش بيتلمس من التحديث (بيتقرا من جنب الـexe،
// والتحديث بيستبدل resources بس).
"use strict";
const fs = require("fs");

const SERVER = { mode: "server", server: "", device_name: "", problem: "" };

/** عنوان نظيف: لازم http(s) و host، والسلاش الأخير بيتشال. بيرجع "" لو العنوان مش صالح. */
function cleanServer(value) {
  let s = String(value == null ? "" : value).trim();
  if (!s) return "";
  if (!/^https?:\/\//i.test(s)) s = "http://" + s;
  let u;
  try { u = new URL(s); } catch { return ""; }
  if (!u.hostname) return "";
  if (u.protocol !== "http:" && u.protocol !== "https:") return "";
  u.hash = "";
  u.search = "";
  const path = u.pathname.replace(/\/+$/, "").replace(/\/login$/i, "");
  return u.protocol + "//" + u.host + path;
}

/**
 * بيقرا ملف الوضع. أي مشكلة في الملف مابتخليش الجهاز يقف: بيرجع وضع خادم (زي r323) ومعاها
 * سبب مكتوب، عشان الشل يعرضه بدل ما يفتح على الفاضي.
 */
function readMode(file) {
  let raw;
  try {
    raw = fs.readFileSync(file, "utf8");
  } catch (e) {
    if (e && e.code === "ENOENT") return { ...SERVER };
    return { ...SERVER, problem: "ملف الوضع مش مقروء: " + ((e && e.message) || "") };
  }
  let j;
  try { j = JSON.parse(raw); } catch { return { ...SERVER, problem: "ملف الوضع مكتوب غلط (JSON)" }; }
  if (!j || typeof j !== "object") return { ...SERVER, problem: "ملف الوضع فاضي" };
  const mode = String(j.mode || "server").trim().toLowerCase() === "client" ? "client" : "server";
  const server = cleanServer(j.server);
  const device_name = String(j.device_name || "").trim().slice(0, 60);
  if (mode === "client" && !server) {
    return { mode: "client", server: "", device_name, problem: "عنوان اللابتوب ناقص أو مش صالح" };
  }
  return { mode, server, device_name, problem: "" };
}

/** عنوان صفحة الدخول على اللابتوب. */
function loginUrl(server) {
  const base = cleanServer(server);
  return base ? base + "/login" : "";
}

/** فحص سريع: اللابتوب بيرد على /login ولا لأ. مهلة قصيرة عشان الشاشة ما تتعلّقش. */
function probeServer(server, timeoutMs, done) {
  const url = loginUrl(server);
  if (!url) return done(false, "مفيش عنوان");
  let finished = false;
  const finish = (ok, why) => { if (!finished) { finished = true; done(ok, why || ""); } };
  const timer = setTimeout(() => { try { req.destroy(); } catch {} finish(false, "مفيش رد"); },
    Math.max(1000, timeoutMs || 4000));
  let req;
  try {
    const lib = url.startsWith("https:") ? require("https") : require("http");
    req = lib.get(url, { timeout: Math.max(1000, timeoutMs || 4000) }, (res) => {
      res.resume();
      clearTimeout(timer);
      finish(res.statusCode > 0 && res.statusCode < 500, "HTTP " + res.statusCode);
    });
    req.on("error", (e) => { clearTimeout(timer); finish(false, (e && e.code) || "خطأ"); });
    req.on("timeout", () => { try { req.destroy(); } catch {} });
  } catch (e) {
    clearTimeout(timer);
    finish(false, (e && e.message) || "خطأ");
  }
}

module.exports = { readMode, cleanServer, loginUrl, probeServer };
