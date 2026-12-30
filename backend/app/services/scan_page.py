"""The phone page, written and served by the backend itself.

It used to be a page of the desktop app, reached through a proxy that had to guess which port the
desktop UI was on. On a real machine that guess was wrong often enough to break the scanner, and
the whole feature hung on a Next.js build that an update could fail to replace.

This page has no build step and no upstream: one HTML document with its inline CSS and JS, served
by the same https listener that holds the certificate, talking only to this backend's own API on
the same origin. If the desktop UI is old, missing or on another port, none of that matters here.

Everything the page needs is in this file except the barcode decoder, which is a static file beside
it (zxing.min.js) so the page works with no internet at all.
"""
from __future__ import annotations

import json
import os

_STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")

PAGE = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<title>محل — سكانر</title>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Mahal">
<meta name="theme-color" content="#000000">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="icon" href="/icon-192.png">
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;padding:0;background:#000;color:#fff;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif}
body{min-height:100vh}
.wrap{display:flex;flex-direction:column;align-items:center;gap:10px;padding:16px}
.row{display:flex;width:100%;max-width:420px;align-items:center;justify-content:space-between;background:rgba(255,255,255,.1);border-radius:14px;padding:8px 12px;font-size:14px;font-weight:700}
.sw{border:0;border-radius:10px;padding:6px 14px;font-size:13px;font-weight:900;background:rgba(255,255,255,.2);color:#fff}
.sw.on{background:#16a34a;color:#fff}
.note{width:100%;max-width:420px;background:rgba(249,115,22,.12);border:1px solid rgba(249,115,22,.6);border-radius:16px;padding:12px;font-size:13px;font-weight:700;line-height:1.9}
.note b{display:block;font-size:15px;color:#fdba74;margin-bottom:4px}
.btn{display:block;width:100%;max-width:420px;border:0;border-radius:16px;padding:18px;font-size:19px;font-weight:900;color:#fff;background:#16a34a;text-align:center}
.btn.small{padding:12px;font-size:15px;background:rgba(255,255,255,.15)}
.btn:active{filter:brightness(.9)}
video{width:100%;max-width:420px;border-radius:16px;background:#000;display:block}
.hint{font-size:13px;color:rgba(255,255,255,.75);text-align:center;max-width:420px}
.err{font-size:13.5px;color:#fdba74;text-align:center;max-width:420px;font-weight:700}
.card{width:100%;max-width:420px;background:#fff;color:#111;border-radius:18px;padding:12px;text-align:start}
.card .lbl{font-size:12px;color:#555;font-weight:700}
.card .nm{font-size:18px;font-weight:900}
.card .meta{font-size:12px;color:#555;font-weight:700}
.card .line{font-size:13px;font-weight:800;margin-top:4px}
.card .qty{font-size:13px;font-weight:900;margin-top:4px}
.badge{margin-top:6px;border-radius:10px;padding:5px 8px;font-size:12.5px;font-weight:900}
.badge.out{background:#fee2e2;color:#b91c1c}
.badge.low{background:#fef3c7;color:#92400e}
.push{width:100%;margin-top:10px;border:0;border-radius:14px;padding:12px;background:#16a34a;color:#fff;font-size:15px;font-weight:900}
.sent{width:100%;margin-top:10px;border-radius:14px;padding:12px;background:#d1fae5;color:#065f46;font-size:14px;font-weight:900;text-align:center}
.last{background:rgba(255,255,255,.1);border-radius:12px;padding:8px 12px;font-size:14px;font-weight:700}
.manual{display:flex;gap:8px;width:100%;max-width:340px}
.manual input{flex:1;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.1);color:#fff;border-radius:12px;padding:10px;text-align:center;font-weight:700;font-size:16px}
.manual button{border:0;border-radius:12px;background:#f97316;color:#fff;font-weight:900;padding:10px 18px;font-size:15px}
.center{display:flex;min-height:100vh;align-items:center;justify-content:center;padding:24px;text-align:center;font-size:16px;font-weight:900;line-height:1.8;color:#fdba74}
.num{direction:ltr;unicode-bidi:embed}
.trust{width:100%;max-width:420px;border:1px solid rgba(16,185,129,.6);background:rgba(16,185,129,.12);border-radius:16px;padding:12px;text-align:start}
.trust .tt{font-size:16px;font-weight:900;color:#6ee7b7}
.trust .tb{font-size:13px;font-weight:700;line-height:1.9;color:rgba(255,255,255,.88);margin-top:4px}
.trust .ta{display:block;margin-top:8px;background:#fff;color:#000;border-radius:14px;padding:12px;text-align:center;font-size:16px;font-weight:900;text-decoration:none}
.trust .td{width:100%;margin-top:8px;border:0;border-radius:14px;padding:12px;background:#059669;color:#fff;font-size:16px;font-weight:900}
</style>
</head>
<body>
<div id="app" class="wrap"></div>
<script src="/zxing.min.js"></script>
<script>
(function () {
  var TOKEN_KEY = "mahal_scan_token", AUTO_KEY = "mahal_scan_auto";
  var app = document.getElementById("app");
  var token = "", auto = false, card = null, sentCode = "", live = false;
  var stream = null, timer = null, detector = null, working = false;
  var lastSeen = {}, reads = 0, sent = 0, last = "", lastAt = "";
  var installed = false;
  try { installed = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true; } catch (e) {}

  function h(tag, attrs, kids) {
    var el = document.createElement(tag);
    if (attrs) for (var k in attrs) {
      if (k === "text") el.textContent = attrs[k];
      else if (k === "html") el.innerHTML = attrs[k];
      else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), attrs[k]);
      else el.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c) el.appendChild(c); });
    return el;
  }
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function api(path, opts) {
    return fetch(path, opts || {}).then(function (r) {
      if (!r.ok) { var e = new Error("http " + r.status); e.status = r.status; throw e; }
      return r.json();
    });
  }
  function screen(msg, attr) {
    app.innerHTML = "";
    app.setAttribute("data-scan-state", attr || "message");
    app.appendChild(h("div", { "class": "center", "data-scan-state": attr || "", text: msg }));
  }

  // ---------- what a read does: the card, and only the card
  function lookup(code) {
    last = code; reads++;
    lastAt = new Date().toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit" });
    return api("/api/v1/scan-bridge/lookup?t=" + encodeURIComponent(token) + "&code=" + encodeURIComponent(code))
      .then(function (j) { card = j; sentCode = ""; draw(); })
      .catch(function (e) { card = null; draw(e && e.status === 429 ? "محاولات كتير غلط — استنى شوية" : "تفاصيل الصنف مش راجعة من اللابتوب"); });
  }
  function push(code) {
    return api("/api/v1/scan-bridge/hit", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: token, code: code })
    }).then(function () {
      sent++; sentCode = code; if (navigator.vibrate) navigator.vibrate(35); draw();
    }).catch(function (e) {
      if (e.status === 403) { screen("سكانر الموبايل مقفول على اللابتوب — افتحه من الإعدادات.", "off"); return; }
      if (e.status === 429) { draw("محاولات كتير غلط — استنى خمس دقايق وجرّب تاني"); return; }
      draw("مش قادر أوصل لللابتوب — اتأكد إنك على نفس الواي فاي");
    });
  }
  function offer(code) {
    if (!code) return;
    var now = Date.now(), prev = lastSeen[code] || 0;
    lastSeen[code] = now;
    if (now - prev < 900) return;            // the same barcode, still in front of the camera
    lookup(code).then(function () { if (auto) push(code); });
  }

  // ---------- the card
  function draw(errText) {
    var old = document.getElementById("card-slot");
    if (!old) return;                        // an error screen has no card to draw

    var slot = h("div", { id: "card-slot" });
    if (card) {
      var c = h("div", { "class": "card", "data-scan-card": "" });
      if (card.found) {
        c.appendChild(h("div", { "class": "lbl", text: "اسم الصنف" }));
        c.appendChild(h("div", { "class": "nm", "data-card-name": "", text: card.name || "" }));
        c.appendChild(h("div", { "class": "meta", text: (card.brand ? card.brand + " · " : "") + (card.code || "") }));
        if (card.kind === "car") {
          c.appendChild(h("div", { "class": "line", text: "اللوحة: " + (card.plate || "—") }));
          c.appendChild(h("div", { "class": "line", text: "الشاسيه: " + (card.chassis || "—") }));
          c.appendChild(h("div", { "class": "line", text: "الحالة: " + (card.status === "available" ? "متاحة" : card.status === "reserved" ? "محجوزة" : card.status === "sold" ? "متباعة" : "في الخدمة") }));
        } else {
          c.appendChild(h("div", { "class": "line", text: "السعر: " + (card.price != null ? card.price : "—") }));
          c.appendChild(h("div", { "class": "line", text: "المقاسات: " + ((card.sizes || []).length ? card.sizes.map(function (x) { return x.label + ": " + x.v; }).join(" · ") : "—") }));
          c.appendChild(h("div", { "class": "line", text: "الألوان: " + ((card.colours || []).length ? card.colours.map(function (x) { return x.label + ": " + x.v; }).join(" · ") : "—") }));
        }
        c.appendChild(h("div", { "class": "qty", text: "المتاح: " + (card.total != null ? card.total : "—") }));
        if (card.out) c.appendChild(h("div", { "class": "badge out", text: "خلصان من المخزن" }));
        else if (card.low) c.appendChild(h("div", { "class": "badge low", text: "الكمية قربت تخلص" }));
      } else {
        c.appendChild(h("div", { "class": "nm", text: "الباركود ده مش مسجل في البرنامج" }));
      }
      var key = String(card.barcode || card.code || last);
      if (sentCode && sentCode === key) c.appendChild(h("div", { "class": "sent", "data-scan-sent": "", text: "اتبعت لللابتوب ✓" }));
      else c.appendChild(h("button", { "class": "push", "data-scan-push": "", text: "ابعت لللابتوب", onclick: function () { push(key); } }));
      slot.appendChild(c);
    }
    old.parentNode.replaceChild(slot, old);
    var lastEl = document.getElementById("last-line");
    if (lastEl) lastEl.textContent = last ? ("آخر باركود: " + last + " · قرأت " + reads + " · اتبعت " + sent + (lastAt ? " · " + lastAt : "")) : "لسه مفيش باركود";
    var errEl = document.getElementById("err-line");
    if (errEl) errEl.textContent = errText || "";
  }

  // ---------- the camera
  function stopCam() {
    if (timer) { clearTimeout(timer); timer = null; }
    if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
    live = false;
  }
  function frameLoop(v) {
    if (!v || !live) return;
    if (v.readyState >= 2 && !working) {
      working = true;
      try {
        if (detector) {
          detector.detect(v).then(function (out) {
            if (out && out.length) offer(String(out[0].rawValue || "").trim());
            working = false;
            timer = setTimeout(function () { frameLoop(v); }, 260);
          }).catch(function () { working = false; timer = setTimeout(function () { frameLoop(v); }, 260); });
          return;
        }
        var w = v.videoWidth, hh = v.videoHeight;
        if (w && hh && window.ZXing) {
          var scale = Math.min(1, 900 / w);
          var cw = Math.round(w * scale), ch = Math.round(hh * scale);
          var cv = document.createElement("canvas"); cv.width = cw; cv.height = ch;
          var ctx = cv.getContext("2d");
          ctx.drawImage(v, 0, 0, cw, ch);
          var img = ctx.getImageData(0, 0, cw, ch), lum = new Uint8ClampedArray(cw * ch);
          for (var i = 0; i < lum.length; i++) { var o = i * 4; lum[i] = img.data[o] * 0.299 + img.data[o + 1] * 0.587 + img.data[o + 2] * 0.114; }
          var text = "";
          try {
            var Z = window.ZXing, hints = new Map();
            hints.set(Z.DecodeHintType.POSSIBLE_FORMATS, [Z.BarcodeFormat.EAN_13, Z.BarcodeFormat.EAN_8, Z.BarcodeFormat.CODE_128, Z.BarcodeFormat.CODE_39, Z.BarcodeFormat.UPC_A, Z.BarcodeFormat.UPC_E, Z.BarcodeFormat.ITF, Z.BarcodeFormat.QR_CODE]);
            hints.set(Z.DecodeHintType.TRY_HARDER, true);
            var src = new Z.RGBLuminanceSource(lum, cw, ch);
            text = new Z.MultiFormatReader().decode(new Z.BinaryBitmap(new Z.HybridBinarizer(src)), hints).getText();
          } catch (e) {}
          if (text) offer(text.trim());
        }
      } catch (e) {}
      working = false;
    }
    timer = setTimeout(function () { frameLoop(v); }, 260);
  }
  function startCam(v) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      document.getElementById("cam-note").textContent = "الكاميرا المباشرة مش متاحة على المتصفح ده — استخدم زرار التصوير تحت.";
      return;
    }
    navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false })
      .then(function (s) {
        stream = s; v.srcObject = s;
        var p = v.play(); if (p && p.catch) p.catch(function () {});
        var C = window.BarcodeDetector;
        detector = C ? new C({ formats: ["ean_13", "ean_8", "code_128", "code_39", "upc_a", "upc_e", "itf", "qr_code"] }) : null;
        live = true;
        document.getElementById("cam-note").textContent = "";
        try { var tb = document.querySelector("[data-scan-trust]"); if (tb && tb.parentNode) { tb.parentNode.removeChild(tb); store("mahal_ca_ok", "1"); } } catch (e) {}
        v.style.display = "block";
        frameLoop(v);
      })
      .catch(function (e) {
        document.getElementById("cam-note").textContent = (e && e.name === "NotAllowedError")
          ? "الكاميرا مش مسموحة — اسمح بالكاميرا من إعدادات الموقع، أو استخدم التصوير تحت."
          : "مش قادر أفتح الكاميرا المباشرة — استخدم التصوير تحت، بيقرا الباركود من صورة.";
      });
  }

  // ---------- a photo of the barcode
  function decodeImage(file) {
    var url = URL.createObjectURL(file);
    var img = new Image();
    img.onload = function () {
      try {
        var cv = document.createElement("canvas");
        cv.width = img.naturalWidth; cv.height = img.naturalHeight;
        var ctx = cv.getContext("2d");
        ctx.drawImage(img, 0, 0);
        var text = decodeCanvas(ctx, cv.width, cv.height);
        if (!text) {
          for (var r = 1; r <= 3 && !text; r++) {
            var c2 = document.createElement("canvas");
            var vert = (r % 2) === 1;
            c2.width = vert ? cv.height : cv.width; c2.height = vert ? cv.width : cv.height;
            var x2 = c2.getContext("2d");
            x2.translate(c2.width / 2, c2.height / 2);
            x2.rotate(r * Math.PI / 2);
            x2.drawImage(cv, -cv.width / 2, -cv.height / 2);
            text = decodeCanvas(x2, c2.width, c2.height);
          }
        }
        if (text) offer(text.trim());
        else document.getElementById("err-line").textContent = "مفيش باركود واضح في الصورة — قرّب الكاميرا وصوّر تاني";
      } catch (e) {
        document.getElementById("err-line").textContent = "مش قادر أقرا الصورة";
      }
      URL.revokeObjectURL(url);
    };
    img.onerror = function () { document.getElementById("err-line").textContent = "الصورة مش مقروءة"; URL.revokeObjectURL(url); };
    img.src = url;
  }
  function decodeCanvas(ctx, w, h) {
    if (!window.ZXing) return "";
    var img = ctx.getImageData(0, 0, w, h), lum = new Uint8ClampedArray(w * h);
    for (var i = 0; i < lum.length; i++) { var o = i * 4; lum[i] = img.data[o] * 0.299 + img.data[o + 1] * 0.587 + img.data[o + 2] * 0.114; }
    try {
      var Z = window.ZXing, hints = new Map();
      hints.set(Z.DecodeHintType.POSSIBLE_FORMATS, [Z.BarcodeFormat.EAN_13, Z.BarcodeFormat.EAN_8, Z.BarcodeFormat.CODE_128, Z.BarcodeFormat.CODE_39, Z.BarcodeFormat.UPC_A, Z.BarcodeFormat.UPC_E, Z.BarcodeFormat.ITF, Z.BarcodeFormat.QR_CODE]);
      hints.set(Z.DecodeHintType.TRY_HARDER, true);
      return new Z.MultiFormatReader().decode(new Z.BinaryBitmap(new Z.HybridBinarizer(new Z.RGBLuminanceSource(lum, w, h))), hints).getText();
    } catch (e) { return ""; }
  }

  // ---------- the screen
  function ready() {
    app.innerHTML = "";
    app.setAttribute("data-scan-state", "ready");
    var sw = h("button", { "class": "sw" + (auto ? " on" : ""), "data-scan-auto": "", text: auto ? "شغال" : "مقفول", onclick: function () {
      auto = !auto; store(AUTO_KEY, auto ? "1" : "0");
      this.textContent = auto ? "شغال" : "مقفول";
      this.className = "sw" + (auto ? " on" : "");
    } });
    app.appendChild(h("div", { "class": "row" }, [h("span", { text: "إرسال تلقائي لللابتوب" }), sw]));
    // آيفون بيدي الكاميرا المباشرة على لينك آمن بس، ولازم يثق في شهادة اللابتوب مرة واحدة.
    // الكارت ده بيمشي الخطوة بالعربي على شاشة الموبايل نفسها، وبيختفي لوحده أول ما الكاميرا تشتغل.
    var needTrust = false;
    try { needTrust = location.protocol === "https:" && store("mahal_ca_ok") !== "1"; } catch (e) {}
    if (needTrust) {
      var trustBox = h("div", { "class": "trust", "data-scan-trust": "" }, [
        h("div", { "class": "tt", text: "خطوة مرة واحدة: خلّي الآيفون يثق في اللابتوب" }),
        h("div", { "class": "tb", text: "بعدها الكاميرا بتفتح على طول، ومش هتتكرر تاني على الموبايل ده." }),
        h("a", { "class": "ta", "data-scan-ca-link": "", href: location.origin + "/ca.crt", target: "_blank", rel: "noreferrer", text: "١) افتح اللينك ده" }),
        h("div", { "class": "tb", text: "٢) هيسألك «تنزيل ملف الإعداد»؟ اختار «السماح»." }),
        h("div", { "class": "tb", text: "٣) الإعدادات ← عام ← VPN وإدارة الأجهزة ← ثبّت الملف." }),
        h("div", { "class": "tb", text: "٤) الإعدادات ← عام ← حول ← ثقة الشهادات ← شغّل المفتاح." }),
        h("button", { "class": "td", "data-scan-ca-done": "", text: "خلصت، افتح الكاميرا", onclick: function () {
          store("mahal_ca_ok", "1"); if (trustBox.parentNode) trustBox.parentNode.removeChild(trustBox); startCam(v);
        } })
      ]);
      app.appendChild(trustBox);
    }
    var v = h("video", { playsinline: "", autoplay: "", muted: "", "data-scan-video": "" });
    v.style.display = "none";
    v.addEventListener("click", function () { var p = v.play(); if (p && p.catch) p.catch(function () {}); });
    var note = h("div", { "class": "hint", id: "cam-note", text: "بفتح الكاميرا…" });
    app.appendChild(v); app.appendChild(note);
    var file = h("input", { type: "file", accept: "image/*", capture: "environment", "data-scan-file": "", style: "display:none" });
    file.addEventListener("change", function () { var f = file.files && file.files[0]; if (f) decodeImage(f); file.value = ""; });
    app.appendChild(file);
    app.appendChild(h("button", { "class": "btn", "data-scan-capture": "", text: "افتح الكاميرا وصوّر الباركود", onclick: function () { file.click(); } }));
    app.appendChild(h("div", { "class": "err", id: "err-line", "data-scan-error": "" }));
    app.appendChild(h("div", { id: "card-slot" }));
    app.appendChild(h("div", { "class": "last", id: "last-line", "data-scan-last": "", text: "لسه مفيش باركود" }));
    var input = h("input", { dir: "ltr", inputmode: "numeric", placeholder: "الباركود", "data-scan-manual": "" });
    var sendBtn = h("button", { "data-scan-manual-send": "", text: "ابعت", onclick: function () {
      var code = (input.value || "").trim(); if (!code) return; input.value = "";
      lookup(code).then(function () { push(code); });
    } });
    app.appendChild(h("div", { "class": "manual" }, [input, sendBtn]));
    startCam(v);
  }

  function boot() {
    var m = location.search.match(/[?&]t=([^&]+)/);
    var param = m ? decodeURIComponent(m[1]) : "";
    var saved = store(TOKEN_KEY) || "";
    token = param || saved;
    auto = store(AUTO_KEY) === "1";
    if (!token) {
      screen("مفيش كود ربط على الموبايل — افتح اللينك اللي على شاشة اللابتوب (الإعدادات ← سكانر الموبايل) مرة واحدة، وبعدها الأيقونة هتشتغل لوحدها.", "badtoken");
      return;
    }
    api("/api/v1/scan-bridge/ping?t=" + encodeURIComponent(token)).then(function (j) {
      if (!j.ok) { screen("سكانر الموبايل مقفول على اللابتوب — افتحه من الإعدادات.", "off"); return; }
      store(TOKEN_KEY, token);
      ready();
    }).catch(function (e) {
      if (e && e.status === 429) {
        screen("محاولات كتير غلط على كود الربط — استنى خمس دقايق وجرّب تاني.", "throttled");
        return;
      }
      screen(installed
        ? "اللابتوب مش واصل — يمكن عنوانه اتغيّر. من الإعدادات على اللابتوب امسح كود السكانر، وافتح الأيقونة دي تاني من اللينك الجديد."
        : "اللابتوب مش واصل — اتأكد إنك على نفس شبكة الواي فاي، وافتح اللينك اللي على شاشة اللابتوب تاني.", "unreachable");
    });
  }
  window.addEventListener("beforeunload", stopCam);
  boot();
})();
</script>
</body>
</html>
"""

MANIFEST = {
    "name": "Mahal Scanner",
    "short_name": "Mahal",
    "description": "قارئ باركود محل — بيبعت القراءة للابتوب على نفس الواي فاي",
    "start_url": "/scan",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#000000",
    "theme_color": "#000000",
    "lang": "ar",
    "dir": "rtl",
    "icons": [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}


def not_found() -> bytes:
    """Anything else on the phone's door: one short Arabic line, never a stack trace."""
    return ("<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>محل</title></head>"
            "<body style=\"margin:0;background:#111112;color:#fdba74;font-family:system-ui,sans-serif;"
            "display:flex;min-height:100vh;align-items:center;justify-content:center;padding:24px;"
            "text-align:center;font-size:16px;font-weight:800;line-height:1.8\">"
            "الصفحة دي مش موجودة — افتح لينك السكانر اللي على شاشة اللابتوب."
            "</body></html>").encode("utf-8")


def manifest_bytes() -> bytes:
    return json.dumps(MANIFEST, ensure_ascii=False).encode("utf-8")


def static_file(name: str) -> bytes | None:
    """One of the files that ship beside this module: the decoder and the home-screen icons."""
    safe = os.path.basename(name)
    path = os.path.join(_STATIC, safe)
    try:
        with open(path, "rb") as f:
            return f.read()
    except Exception:
        return None
