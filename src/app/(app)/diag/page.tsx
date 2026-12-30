"use client";
import { useCallback, useEffect, useState } from "react";
import { BUILD } from "@/lib/build";

function rect(el: Element | null) { if (!el) return null; const r = el.getBoundingClientRect(); return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }; }
function cs(el: Element | null, keys: string[]) { if (!el) return null; const c = getComputedStyle(el); const o: Record<string, string> = {}; for (const k of keys) o[k] = (c as any)[k]; return o; }
function storageOk(s: "sessionStorage" | "localStorage") { try { const w = window[s]; w.setItem("mam_probe", "1"); const v = w.getItem("mam_probe"); w.removeItem("mam_probe"); return v === "1" ? "ok" : "read-mismatch"; } catch (e) { return "BLOCKED: " + String((e as Error).message); } }

export default function Diag() {
  const [txt, setTxt] = useState("...");
  const collect = useCallback(() => {
    const bar = document.querySelector("[data-tabbar]"); const row = document.querySelector("[data-tab-row]");
    const tabs = [...document.querySelectorAll("[data-tab]")];
    let store: unknown = null; try { store = JSON.parse(sessionStorage.getItem("mam_tabs") || "null"); } catch (e) { store = "unreadable: " + String((e as Error).message); }
    let errs: unknown = []; try { errs = JSON.parse(sessionStorage.getItem("mam_errlog") || "[]"); } catch {}
    const rep = {
      build: BUILD, time: new Date().toISOString(), url: location.href, ua: navigator.userAgent,
      window: { w: innerWidth, h: innerHeight, dpr: devicePixelRatio }, dir: document.documentElement.dir, lang: document.documentElement.lang,
      storage: { session: storageOk("sessionStorage"), local: storageOk("localStorage") },
      css: { gap: typeof CSS !== "undefined" && CSS.supports("gap", "4px"), flexGap: typeof CSS !== "undefined" && CSS.supports("display", "flex"), inset: typeof CSS !== "undefined" && CSS.supports("inset", "0") },
      tabBar: { found: !!bar, rect: rect(bar), style: cs(bar, ["display", "flexDirection", "overflowX", "position", "height"]) },
      tabRow: { found: !!row, rect: rect(row), style: cs(row, ["display", "flexDirection", "flexWrap", "overflowX", "overflowY", "direction"]) },
      tabCount: tabs.length,
      tabs: tabs.map((t) => ({ text: (t.textContent || "").trim().slice(0, 30), active: t.getAttribute("data-active"), rect: rect(t), style: cs(t, ["display", "flexDirection"]) })),
      plusButton: rect(document.querySelector("[data-new-tab]")),
      storedTabs: store, errors: errs,
    };
    setTxt(JSON.stringify(rep, null, 1));
  }, []);
  useEffect(() => { const t = setTimeout(collect, 600); return () => clearTimeout(t); }, [collect]);
  return (
    <div className="space-y-3 p-4" dir="ltr">
      <div className="text-xl font-black">Diagnostics / تشخيص — build {BUILD}</div>
      <div className="text-sm text-mute">Take a photo or screenshot of this whole screen and send it. Nothing here changes your data. / صوّر الشاشة دي كلها وابعتها. مفيش حاجة هنا بتغيّر بياناتك.</div>
      <div className="flex gap-2">
        <button onClick={collect} className="rounded-lg bg-accent px-4 py-2 font-bold text-accentink">Refresh</button>
        <button onClick={() => { try { navigator.clipboard.writeText(txt); } catch {} }} className="rounded-lg border border-line px-4 py-2 font-bold">Copy</button>
        <button onClick={() => { try { sessionStorage.removeItem("mam_errlog"); } catch {} collect(); }} className="rounded-lg border border-line px-4 py-2 font-bold">Clear error log</button></div>
      <pre data-diag-report className="max-h-[70vh] overflow-auto whitespace-pre-wrap break-all rounded-xl border border-line bg-panel p-3 text-[11px] leading-snug">{txt}</pre>
    </div>);
}
