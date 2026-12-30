"use client";
// The phone camera page. It is opened on the phone, on the same Wi-Fi as the laptop, at the
// address the laptop shows. Two ways to read a barcode, and one decision about what happens next.
//
//  1. Live camera. This is the main path, and iOS Safari only gives it to a secure page, so the
//     laptop also serves this page over https on 3443 with a certificate it signs itself. The
//     phone trusts that certificate once (the settings card shows how) and then the camera opens.
//  2. A photo. When the camera stream is not available at all — a plain http page, or a browser
//     that refuses — the same page reads a picture instead: the phone's camera app takes it and
//     the decoder that ships inside the app reads it, with no network at all.
//
// A read shows the item, its price and its stock and stops there. It reaches the till only when he
// presses «ابعت للابتوب», or when he has switched auto-send on for a hands-free run.
//
// Nothing is fetched from the internet: there is no CDN script here, and the decoder is bundled.
import { useCallback, useEffect, useRef, useState } from "react";
import { ResultCard, type Lookup } from "./ResultCard";

type State = "checking" | "ready" | "off" | "badtoken" | "unreachable";

// The pairing code the laptop showed once. It is kept on the phone so the home-screen icon opens
// the scanner on its own: standing in front of a customer, nobody wants to walk to the laptop.
const TOKEN_KEY = "mahal_scan_token";
// Whether every read goes to the till by itself. Off unless he turns it on.
const AUTO_KEY = "mahal_scan_auto";
const ZXING_FORMATS = ["ean_13", "ean_8", "code_128", "code_39", "upc_a", "upc_e", "qr_code", "itf", "code_93"];

export default function PhoneScanPage() {
  const [state, setState] = useState<State>("checking");
  const [last, setLast] = useState("");
  const [lastAt, setLastAt] = useState("");
  const [reads, setReads] = useState(0);
  const [sent, setSent] = useState(0);
  const [sentCode, setSentCode] = useState("");
  const [err, setErr] = useState("");
  const [sendErr, setSendErr] = useState("");
  const [engine, setEngine] = useState<"none" | "native" | "zxing">("none");
  const [live, setLive] = useState(false);
  const [camNote, setCamNote] = useState("");
  const [busyPhoto, setBusyPhoto] = useState(false);
  const [card, setCard] = useState<Lookup | null>(null);
  const [installed, setInstalled] = useState(false);
  // آيفون مش بيدي الكاميرا المباشرة غير لما يثق في شهادة اللابتوب. الكارت ده بيمشي الخطوة مرة
  // واحدة بالعربي، وبعدها مش بيظهر تاني على الجهاز ده.
  const [caOk, setCaOk] = useState(true);
  const [caLink, setCaLink] = useState("/ca.crt");
  const [auto, setAuto] = useState(false);
  // وضع جرد العربيات: القراءة بتروح للجرد المفتوح على اللابتوب بدل كارت الصنف
  // جرد العربيات متاح افتراضيًا: سلطان بيمسح من تليفونه من غير ما يلمس اللابتوب.
  // الاختيار بيتحفظ، فلو قفله مرة بيفضل مقفول على الجهاز ده.
  const [carMode, setCarMode] = useState(true);
  // سبب تعطّل الربط كما رجّعه اللابتوب (كود غلط ≠ سكانر مقفول) — التليفون يعرضه بالحرف
  const [pingReason, setPingReason] = useState("");
  const [car, setCar] = useState<any>(null);

  const token = useRef("");
  const autoRef = useRef(false);
  const carModeRef = useRef(false);
  const seen = useRef<Record<string, number>>({});
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const detector = useRef<{ detect: (s: HTMLVideoElement) => Promise<{ rawValue: string }[]> } | null>(null);
  const working = useRef(false);
  const lastMiss = useRef(0);
  const lastSeen = useRef<Record<string, number>>({});
  const alive = useRef(true);

  // ---- the laptop: is it there and is the bridge on
  useEffect(() => {
    alive.current = true;
    try {
      const mm = window.matchMedia && window.matchMedia("(display-mode: standalone)").matches;
      setInstalled(Boolean(mm || (navigator as unknown as { standalone?: boolean }).standalone));
    } catch { /* it is only used to word one sentence */ }
    try {
      const a = localStorage.getItem(AUTO_KEY) === "1";
      setAuto(a);
      autoRef.current = a;
    } catch { /* private mode: auto-send stays off */ }
    try {
      setCaLink(`${location.origin}/ca.crt`);
      setCaOk(location.protocol !== "https:" || localStorage.getItem("mahal_ca_ok") === "1");
    } catch { setCaOk(location.protocol !== "https:"); }
    const param = new URLSearchParams(location.search).get("t") ?? "";
    let saved = "";
    try { saved = localStorage.getItem(TOKEN_KEY) || ""; } catch { /* private mode */ }
    const t = param || saved;
    token.current = t;
    (async () => {
      if (!t) { setState("badtoken"); return; }
      try {
        const r = await fetch(`/api/scan/ping?t=${encodeURIComponent(t)}`, { cache: "no-store" });
        if (r.status === 502) { setState("unreachable"); return; }
        const j = await r.json().catch(() => ({}));
        if (j.ok) {
          // Paired once, remembered for good: the ?t= link is only needed the first time.
          try { localStorage.setItem(TOKEN_KEY, t); } catch { /* private mode */ }
          setState("ready");
        } else if (r.status === 200) { setPingReason(String(j.reason || "")); setState("off"); }
        else setState("badtoken");
      } catch { setState("unreachable"); }
    })();
    return () => { alive.current = false; };
  }, []);

  useEffect(() => {
    try { const v = localStorage.getItem("mahal_car_mode"); if (v === "0") setCarMode(false); } catch { /* private mode */ }
  }, []);
  useEffect(() => { autoRef.current = auto; }, [auto]);
  useEffect(() => { carModeRef.current = carMode; if (carMode) void carStatus(); /* eslint-disable-next-line */ }, [carMode]);

  const carScan = useCallback(async (code: string) => {
    try {
      const r = await fetch(`/api/scan/cars?t=${encodeURIComponent(token.current)}&code=${encodeURIComponent(code)}`, { cache: "no-store" });
      const d = await r.json();
      setCar(d);
      if (d?.found && !d?.already && navigator.vibrate) navigator.vibrate(35);
    } catch { setSendErr("مش قادر أوصل للابتوب — اتأكد إنك على نفس الواي فاي"); }
  }, []);

  // جرد العربيات من الموبايل: فتح · مسح (بيتحسب في نفس اللحظة) · قفل ومشاهدة الفرق
  const [stockMsg, setStockMsg] = useState("");
  const stockAction = useCallback(async (action: string, code?: string) => {
    setStockMsg("");
    try {
      const qs = `t=${encodeURIComponent(token.current)}&action=${encodeURIComponent(action)}` +
        (code ? `&code=${encodeURIComponent(code)}` : "");
      const r = await fetch(`/api/scan/stocktake?${qs}`, { method: "POST", cache: "no-store" });
      const d = await r.json();
      if (!r.ok) { setStockMsg(d?.detail || "مش قادر أعمل العملية"); return null; }
      if (action === "close") {
        const miss = (d.missing || []).map((m: any) => m?.name).filter(Boolean).slice(0, 4).join(" · ");
        setStockMsg(`اتقفل الجرد: اتعدّ ${d.counted ?? 0} من ${d.total ?? 0} · ناقص ${d.missing_count ?? 0} عربية` +
          (d.shortage_total ? ` بقيمة ${d.shortage_total}` : "") +
          (d.extras_count ? ` · زيادة ${d.extras_count}` : "") + (miss ? ` — الناقص: ${miss}` : ""));
      } else if (action === "scan" && d?.found === false) {
        setStockMsg("الكود ده مش عربية في المعرض");
      }
      setCar((c: any) => ({ ...(c || {}), open: action === "close" ? false : true,
        counted: d.counted ?? c?.counted, total: d.total ?? c?.total,
        found: d.found, name: d.name, already: d.already }));
      return d;
    } catch { setStockMsg("مش قادر أوصل للابتوب — اتأكد إنك على نفس الواي فاي"); return null; }
  }, []);

  const carStatus = useCallback(async () => {
    try {
      const r = await fetch(`/api/scan/cars?t=${encodeURIComponent(token.current)}`, { cache: "no-store" });
      setCar(await r.json());
    } catch { /* اللابتوب مش واصل: الكارت هيقول كده عند أول قراية */ }
  }, []);

  // ---- what a read does: the card, and only the card
  const lookup = useCallback(async (code: string) => {
    setLast(code);
    setLastAt(new Date().toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit" }));
    setReads((n) => n + 1);
    setSendErr("");
    try {
      const r = await fetch(`/api/scan/lookup?t=${encodeURIComponent(token.current)}&code=${encodeURIComponent(code)}`, { cache: "no-store" });
      if (r.ok) setCard((await r.json()) as Lookup);
      else setSendErr("تفاصيل الصنف مش راجعة من اللابتوب");
    } catch { setSendErr("تفاصيل الصنف مش راجعة من اللابتوب"); }
  }, []);

  // ---- the only thing that reaches the till
  const push = useCallback(async (code: string): Promise<boolean> => {
    setSendErr("");
    try {
      const r = await fetch("/api/scan/hit", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: token.current, code }),
      });
      if (r.ok) {
        setSent((n) => n + 1);
        setSentCode(code);
        if (navigator.vibrate) navigator.vibrate(35);
        return true;
      }
      if (r.status === 403) { setState("off"); setSendErr("سكانر الموبايل اتقفل من اللابتوب"); return false; }
      setSendErr("اللابتوب رفض الباركود — جرّب تاني");
      return false;
    } catch {
      setSendErr("مش قادر أوصل للابتوب — اتأكد إنك على نفس الواي فاي");
      return false;
    }
  }, []);

  // One code, once: a live camera sees the same barcode thirty times a second. It counts again
  // only after it left the frame — which is what happens when he moves to the next piece.
  const offer = useCallback(async (code: string) => {
    const now = Date.now();
    if (!code) return;
    // The same barcode held in front of the camera is one read, not fifty: it counts again only
    // after it stopped being read for most of a second, which is what happens when he moves on.
    const prev = lastSeen.current[code] ?? 0;
    lastSeen.current[code] = now;
    if (now - prev < 900) return;
    seen.current[code] = now;
    setSentCode("");
    setCard(null);
    if (carModeRef.current) { setLast(code); setReads((n) => n + 1); await carScan(code); return; }
    await lookup(code);
    if (autoRef.current) await push(code);
  }, [lookup, push, carScan]);

  // The typed code is a deliberate action: it goes to the till, same as before.
  const manualSend = useCallback(async (code: string) => {
    setCard(null);
    setSentCode("");
    if (carModeRef.current) { await carScan(code); return; }
    await lookup(code);
    await push(code);
  }, [lookup, push, carScan]);

  const toggleAuto = useCallback(() => {
    setAuto((a) => {
      const next = !a;
      try { localStorage.setItem(AUTO_KEY, next ? "1" : "0"); } catch { /* private mode */ }
      return next;
    });
  }, []);

  // ---- the live camera (main path)
  const stopCamera = useCallback(() => {
    if (timerRef.current) { clearTimeout(timerRef.current); timerRef.current = null; }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    if (videoRef.current) videoRef.current.srcObject = null;
    setLive(false);
  }, []);

  const frame = useCallback(async () => {
    const v = videoRef.current;
    if (!v || !alive.current) return;
    if (v.readyState >= 2 && !working.current) {
      working.current = true;
      try {
        if (detector.current) {
          const out = await detector.current.detect(v);
          if (out && out.length) { setEngine("native"); await offer(String(out[0].rawValue || "").trim()); }
          else lastMiss.current = Date.now();
        } else {
          const w = v.videoWidth || 0, h = v.videoHeight || 0;
          if (w && h) {
            const scale = Math.min(1, 900 / w);
            const canvas = document.createElement("canvas");
            canvas.width = Math.round(w * scale);
            canvas.height = Math.round(h * scale);
            const ctx = canvas.getContext("2d", { willReadFrequently: true });
            if (ctx) {
              ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
              const zx = await import("@zxing/library");
              const hints = new Map();
              hints.set(zx.DecodeHintType.POSSIBLE_FORMATS, [
                zx.BarcodeFormat.EAN_13, zx.BarcodeFormat.EAN_8, zx.BarcodeFormat.CODE_128,
                zx.BarcodeFormat.CODE_39, zx.BarcodeFormat.UPC_A, zx.BarcodeFormat.UPC_E,
                zx.BarcodeFormat.QR_CODE, zx.BarcodeFormat.ITF, zx.BarcodeFormat.CODE_93,
              ]);
              hints.set(zx.DecodeHintType.TRY_HARDER, true);
              const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
              const lum = new Uint8ClampedArray(canvas.width * canvas.height);
              for (let i = 0; i < lum.length; i++) {
                const o = i * 4;
                lum[i] = img.data[o] * 0.299 + img.data[o + 1] * 0.587 + img.data[o + 2] * 0.114;
              }
              const src = new zx.RGBLuminanceSource(lum, canvas.width, canvas.height);
              const bmp = new zx.BinaryBitmap(new zx.HybridBinarizer(src));
              let text = "";
              try { text = new zx.MultiFormatReader().decode(bmp, hints).getText(); } catch { /* nothing in this frame */ }
              if (text) { setEngine("zxing"); await offer(text.trim()); } else lastMiss.current = Date.now();
            }
          }
        }
      } catch { /* a frame with no barcode in it: that is the normal case */ }
      working.current = false;
    }
    if (alive.current && streamRef.current) timerRef.current = setTimeout(() => { void frame(); }, 260);
  }, [offer]);

  const startCamera = useCallback(async () => {
    // على http (شبكة المعرض) الآيفون/أندرويد مش بيسيبوا الكاميرا المباشرة تفتح. الطريق الوحيد
    // اللي بيشتغل من غير شهادة: صورة بتتصور بالكاميرا الأصلية وبتتقرا هنا (نفس فك الباركود).
    if (typeof window !== "undefined" && !window.isSecureContext) {
      setLive(false);
      setCamNote("امسح بالتصوير: دوس الزرار الأخضر تحت — بيفتح كاميرا التليفون ويقرا اللوحة/الشاسيه من الصورة.");
      return;
    }
    const md = typeof navigator !== "undefined" ? navigator.mediaDevices : undefined;
    if (!md || typeof md.getUserMedia !== "function") {
      setLive(false);
      setCamNote(window.isSecureContext
        ? "المتصفح ده مش بيفتح كاميرا مباشرة — استخدم زرار التصوير تحت، بيقرا الباركود من صورة."
        : "الصفحة دي مفتوحة على http، والآيفون مش بيسيب الكاميرا تفتح غير على لينك آمن. استخدم زرار التصوير تحت — بيقرا نفس الباركود.");
      return;
    }
    try {
      const stream = await md.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
      if (!alive.current) { stream.getTracks().forEach((t) => t.stop()); return; }
      streamRef.current = stream;
      const v = videoRef.current;
      if (v) { v.srcObject = stream; await v.play().catch(() => { /* iOS plays on the next tap */ }); }
      const Ctor = (window as unknown as { BarcodeDetector?: new (o?: { formats?: string[] }) => { detect: (s: HTMLVideoElement) => Promise<{ rawValue: string }[]> } }).BarcodeDetector;
      detector.current = Ctor ? new Ctor({ formats: ZXING_FORMATS }) : null;
      setLive(true);
      setCamNote("");
      setErr("");
      timerRef.current = setTimeout(() => { void frame(); }, 400);
    } catch (e) {
      setLive(false);
      const name = (e as { name?: string }).name || "";
      setCamNote(name === "NotAllowedError"
        ? "الكاميرا مش مسموحة — دوس على علامة الكاميرا في شريط العنوان واسمح، أو استخدم التصوير تحت."
        : "مش قادر افتح الكاميرا المباشرة — استخدم زرار التصوير تحت، بيقرا الباركود من صورة.");
    }
  }, [frame]);

  useEffect(() => {
    if (state !== "ready") return;
    void startCamera();
    return () => stopCamera();
  }, [state, startCamera, stopCamera]);

  // iOS sometimes hands the camera over only after a real touch. One touch anywhere on the page
  // starts it, so standing in front of a customer he taps the screen — nothing to look for.
  useEffect(() => {
    if (state !== "ready" || live) return;
    const kick = () => { void startCamera(); };
    window.addEventListener("touchend", kick, { once: true, passive: true });
    window.addEventListener("click", kick, { once: true });
    return () => {
      window.removeEventListener("touchend", kick);
      window.removeEventListener("click", kick);
    };
  }, [state, live, startCamera]);

  // ---- a photo of the barcode (fallback, and the only path on a plain http page)
  async function decodeFile(file: File) {
    setErr("");
    setBusyPhoto(true);
    try {
      const zx = await import("@zxing/library");
      const hints = new Map();
      hints.set(zx.DecodeHintType.POSSIBLE_FORMATS, [
        zx.BarcodeFormat.EAN_13, zx.BarcodeFormat.EAN_8, zx.BarcodeFormat.CODE_128,
        zx.BarcodeFormat.CODE_39, zx.BarcodeFormat.UPC_A, zx.BarcodeFormat.UPC_E,
        zx.BarcodeFormat.QR_CODE, zx.BarcodeFormat.ITF, zx.BarcodeFormat.CODE_93,
      ]);
      hints.set(zx.DecodeHintType.TRY_HARDER, true);
      const url = URL.createObjectURL(file);
      try {
        const img = await new Promise<HTMLImageElement>((res, rej) => {
          const i = new Image();
          i.onload = () => res(i);
          i.onerror = () => rej(new Error("الصورة مش مقروءة"));
          i.src = url;
        });
        const canvas = document.createElement("canvas");
        canvas.width = img.naturalWidth || img.width;
        canvas.height = img.naturalHeight || img.height;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        if (!ctx) throw new Error("مش قادر أقرا الصورة");
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const data = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const lum = new Uint8ClampedArray(canvas.width * canvas.height);
        for (let i = 0; i < lum.length; i++) {
          const o = i * 4;
          lum[i] = data.data[o] * 0.299 + data.data[o + 1] * 0.587 + data.data[o + 2] * 0.114;
        }
        const src = new zx.RGBLuminanceSource(lum, canvas.width, canvas.height);
        const bmp = new zx.BinaryBitmap(new zx.HybridBinarizer(src));
        let text = "";
        try { text = new zx.MultiFormatReader().decode(bmp, hints).getText(); } catch { /* maybe rotated */ }
        if (!text) {
          for (const rot of [90, 180, 270]) {
            const c2 = document.createElement("canvas");
            const vertical = rot === 90 || rot === 270;
            c2.width = vertical ? canvas.height : canvas.width;
            c2.height = vertical ? canvas.width : canvas.height;
            const x2 = c2.getContext("2d");
            if (!x2) break;
            x2.translate(c2.width / 2, c2.height / 2);
            x2.rotate((rot * Math.PI) / 180);
            x2.drawImage(canvas, -canvas.width / 2, -canvas.height / 2);
            const d2 = x2.getImageData(0, 0, c2.width, c2.height);
            const l2 = new Uint8ClampedArray(c2.width * c2.height);
            for (let i = 0; i < l2.length; i++) {
              const o = i * 4;
              l2[i] = d2.data[o] * 0.299 + d2.data[o + 1] * 0.587 + d2.data[o + 2] * 0.114;
            }
            try {
              const s2 = new zx.RGBLuminanceSource(l2, c2.width, c2.height);
              text = new zx.MultiFormatReader().decode(new zx.BinaryBitmap(new zx.HybridBinarizer(s2)), hints).getText();
              if (text) break;
            } catch { /* keep trying */ }
          }
        }
        if (!text) throw new Error("مفيش باركود واضح في الصورة — قرّب الكاميرا وصوّر تاني");
        setEngine("zxing");
        await offer(text.trim());
      } finally {
        URL.revokeObjectURL(url);
      }
    } catch (e) {
      setErr((e as Error).message || "مش قادر أقرا الباركود");
    } finally {
      setBusyPhoto(false);
    }
  }

  const box = "min-h-screen bg-[#111112] text-white flex flex-col items-center justify-center gap-3 p-6 text-center";
  if (state === "checking") return <div className={box}><div className="text-lg font-black">بنتأكد من الاتصال باللابتوب…</div></div>;
  if (state === "unreachable") return (
    <div className={box} data-scan-state="unreachable">
      <div className="max-w-sm text-[15px] font-black text-orange-300">
        {installed
          ? "اللابتوب مش واصل — يمكن عنوانه اتغيّر. من الإعدادات على اللابتوب امسح كود السكانر، وافتح الأيقونة دي تاني من اللينك الجديد."
          : "اللابتوب مش واصل — اتأكد إن الموبايل على نفس الواي فاي، وافتح اللينك اللي على شاشة اللابتوب تاني."}
      </div>
    </div>);
  if (state === "badtoken") return (
    <div className={box} data-scan-state="badtoken">
      <div className="max-w-sm text-[15px] font-black text-orange-300">
        مفيش كود ربط على الموبايل — افتح اللينك اللي على شاشة اللابتوب (الإعدادات ← سكانر الموبايل) مرة واحدة، وبعدها الأيقونة هتشتغل لوحدها.
      </div>
    </div>);
  if (state === "off") return (
    <div className={box} data-scan-state="off">
      <div className="max-w-sm text-[15px] font-black text-orange-300" data-scan-off-reason>
        {pingReason || "سكانر الموبايل مقفول على اللابتوب — افتحه من الإعدادات."}</div>
    </div>);

  // Everything below is one screen: the camera when it opens, the photo button, the typed code,
  // and the same result card whichever of the three produced the barcode.
  return (
    <div className="min-h-screen bg-black text-white" data-scan-state={state} data-ca={caOk ? "1" : "0"} data-scan-engine={engine} data-scan-live={live ? "1" : "0"}>
      <div className="flex flex-col items-center gap-2 p-4">
        <div className="flex w-full max-w-sm items-center justify-between rounded-xl bg-white/10 px-3 py-2 text-[13px] font-bold">
          <span>إرسال تلقائي للابتوب</span>
          <button type="button" data-scan-auto onClick={toggleAuto}
            className={"rounded-lg px-3 py-1 text-[12px] font-black " + (auto ? "bg-emerald-600 text-white" : "bg-white/20 text-white/80")}>
            {auto ? "شغال" : "مقفول"}
          </button>
        </div>

        <div className="flex w-full max-w-sm items-center justify-between rounded-xl bg-white/10 px-3 py-2 text-[13px] font-bold">
          <span>جرد العربيات</span>
          <button type="button" data-scan-cars onClick={() => setCarMode((m) => { const v = !m; try { localStorage.setItem("mahal_car_mode", v ? "1" : "0"); } catch { /* private */ } return v; })}
            className={"rounded-lg px-3 py-1 text-[12px] font-black " + (carMode ? "bg-orange-600 text-white" : "bg-white/20 text-white/80")}>
            {carMode ? "شغال" : "مقفول"}
          </button>
        </div>

        {carMode && (
          <div data-car-count className="w-full max-w-sm rounded-xl bg-white/10 px-3 py-2 text-[13px] font-bold">
            {car?.open === false
              ? <div className="flex flex-col gap-2">
                  <span>{car?.detail || "مفيش جرد عربيات مفتوح"}</span>
                  <button type="button" data-stock-open onClick={() => void stockAction("open")}
                    className="rounded-lg bg-orange-600 px-3 py-2 text-[13px] font-black text-white">افتح جرد عربيات</button>
                </div>
              : <>
                  <div>اتعدّ: <b>{car?.counted ?? 0}</b> من <b>{car?.total ?? 0}</b></div>
                  {Array.isArray(car?.missing) && car.missing.length > 0 && (
                    <div className="mt-2 border-t border-white/15 pt-2" data-car-missing>
                      <div className="mb-1 text-white/70">لسه ما اتعدّش ({car.missing.length})</div>
                      <ul className="max-h-40 overflow-y-auto pe-1 text-[12px] font-bold">
                        {car.missing.map((m: any, i: number) => (
                          <li key={i} className="truncate">• {m?.name}{m?.plate ? ` · ${m.plate}` : ""}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {car?.found === false && <div className="mt-1 text-orange-300">الكود ده مش عربية في الجرد</div>}
                  {car?.found && <div className="mt-1">{car?.name}{car?.plate ? ` · ${car.plate}` : ""}{car?.already ? " — كانت معدودة قبل كده" : " ✓"}</div>}
                  <button type="button" data-stock-close
                    onClick={() => { if (window.confirm("تقفل الجرد وتشوف الفرق؟")) void stockAction("close"); }}
                    className="mt-2 w-full rounded-lg bg-white/15 px-3 py-2 text-[13px] font-black">اقفل الجرد واعرض الفرق</button>
                </>}
            {stockMsg && <div data-stock-msg className="mt-2 border-t border-white/15 pt-2 text-[12.5px] text-orange-200">{stockMsg}</div>}
          </div>
        )}

        {state === "ready" && !caOk && (
          <div data-scan-trust className="w-full max-w-sm rounded-2xl border border-emerald-500/60 bg-emerald-500/10 p-3 text-start text-[12.5px] font-bold leading-6">
            <div className="text-[15px] font-black text-emerald-300">خطوة مرة واحدة: خلّي الآيفون يثق في اللابتوب</div>
            <div className="mt-1 text-white/85">بعدها الكاميرا بتفتح على طول ومش هتتكرر تاني على الموبايل ده.</div>
            <a href={caLink} data-scan-ca-link target="_blank" rel="noreferrer"
              className="mt-2 block rounded-xl bg-white px-3 py-3 text-center text-[15px] font-black text-black">
              ١) افتح اللينك ده
            </a>
            <div className="mt-2 text-white/85">٢) هيسألك «تنزيل ملف الإعداد»؟ اختار «السماح».</div>
            <div className="mt-1 text-white/85">٣) الإعدادات ← عام ← VPN وإدارة الأجهزة ← ثبّت الملف.</div>
            <div className="mt-1 text-white/85">٤) الإعدادات ← عام ← حول ← ثقة الشهادات ← شغّل المفتاح.</div>
            <button type="button" data-scan-ca-done
              onClick={() => { try { localStorage.setItem("mahal_ca_ok", "1"); } catch { /* private mode */ } setCaOk(true); void startCamera(); }}
              className="mt-2 w-full rounded-xl bg-emerald-600 px-4 py-3 text-[15px] font-black text-white active:brightness-90">
              خلصت، افتح الكاميرا
            </button>
          </div>
        )}

        {caOk && (state !== "ready" || (!live && camNote !== "")) && (
          <div className="w-full max-w-sm rounded-2xl border border-orange-500/60 bg-orange-500/10 p-3 text-start text-[12.5px] font-bold leading-6" data-scan-nocamera>
            <div className="text-[14px] font-black text-orange-300">الكاميرا المباشرة مش متاحة على الصفحة دي</div>
            <div className="mt-1 text-white/85">الكاميرا المباشرة بتفتح على لينك آمن بس. لو اللينك اللي فاتحه مش آمن، استخدم التصوير تحت — بيقرا نفس الباركود من صورة.</div>
            <div className="mt-2 text-white/60">أو كمّل بالتصوير: بيقرا الباركود من صورة، ومحتاجش كاميرا مباشرة.</div>
          </div>
        )}

        {state === "ready" && (
          <div className="relative w-full max-w-sm overflow-hidden rounded-2xl bg-black" data-scan-view>
            <video ref={videoRef} playsInline muted autoPlay onClick={() => { void videoRef.current?.play().catch(() => { /* nothing to do */ }); }}
              className={"w-full " + (live ? "block" : "hidden")} data-scan-video />
            {!live && (
              <div className="p-3 text-center text-[12.5px] font-bold text-white/80" data-scan-camnote>
                <div>{camNote || "بفتح الكاميرا…"}</div>
                <button type="button" data-scan-start onClick={() => { void startCamera(); }}
                  className="mt-2 w-full rounded-xl bg-emerald-600 px-4 py-4 text-lg font-black text-white active:brightness-90">
                  ابدأ السكانر
                </button>
                <button type="button" data-scan-camera onClick={() => { void startCamera(); }}
                  className="mt-2 rounded-lg bg-white/15 px-3 py-1 text-[12px] font-black text-white">
                  كاميرا
                </button>
              </div>
            )}
          </div>
        )}

        <label data-scan-capture className={"mt-1 block w-full max-w-sm cursor-pointer rounded-2xl px-4 text-center text-white active:brightness-90 " + (live ? "bg-white/15 py-3 text-[15px] font-black" : "bg-emerald-600 py-6 text-xl font-black")}>
          {live ? "أو صوّر الباركود"
            : (typeof window !== "undefined" && !window.isSecureContext)
              ? "صوّر اللوحة / الشاسيه"
              : "افتح الكاميرا وصوّر الباركود"}
          <input type="file" accept="image/*" capture="environment" className="hidden" data-scan-file
            onChange={(e) => { const f = e.target.files && e.target.files[0]; if (f) void decodeFile(f); e.currentTarget.value = ""; }} />
        </label>
        {busyPhoto && <div className="text-sm text-white/80">بقرا الباركود من الصورة…</div>}
        {err && <div className="max-w-sm text-sm text-orange-300" data-scan-error>{err}</div>}
        {sendErr && <div className="max-w-sm text-sm text-orange-300" data-scan-senderror>{sendErr}</div>}

        <ResultCard card={card} sentCode={sentCode} onPush={push} onRescan={() => setCard(null)} />

        <div className="rounded-xl bg-white/10 px-3 py-2 text-sm font-bold" data-scan-last>
          {last
            ? <span>آخر باركود: <span className="num" dir="ltr">{last}</span> · قرأت {reads} · اتبعت {sent}{lastAt ? " · " + lastAt : ""}</span>
            : "لسه مفيش باركود"}
        </div>
        <ManualInput onSend={manualSend} />
      </div>
    </div>
  );
}

function ManualInput({ onSend }: { onSend: (code: string) => void | Promise<void> }) {
  const [v, setV] = useState("");
  return (
    <div className="mt-1 flex w-full max-w-xs items-center gap-2">
      <input value={v} onChange={(e) => setV(e.target.value)} dir="ltr" placeholder="الباركود" inputMode="numeric"
        className="flex-1 rounded-xl border border-white/20 bg-white/10 px-3 py-2 text-center font-bold" data-scan-manual />
      <button type="button" data-scan-manual-send
        onClick={() => { const code = v.trim(); if (code) { setV(""); void onSend(code); } }}
        className="rounded-xl bg-orange-500 px-4 py-2 font-black text-white">ابعت</button>
    </div>
  );
}
