"use client";
// The phone card: one link, one switch.
//
// Tailscale gives this machine one name, so there is one address — «خاص» keeps it for his own
// devices, «عام» opens the same address to any phone with no app and no account. The fallback
// (a temporary Cloudflare tunnel) stays folded at the bottom.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card } from "@/components/ui";

type Info = {
  enabled: boolean; token: string; port: number;
  link_mode?: string; link_url?: string; link_scan_url?: string; link_error?: string;
  link_error_raw?: string; link_copy_block?: string;
  link_fail?: { stage?: string; cmd?: string; code?: number; stderr?: string; at?: string };
  ts_state?: string; ts_url?: string; ts_error?: string; ts_installed?: boolean; ts_self_ok?: boolean | null;
  funnel_state?: string; funnel_url?: string; funnel_error?: string; funnel_enable_url?: string;
  public_url?: string; tunnel_enabled?: boolean; tunnel_state?: string;
  amt?: { present?: boolean };
};

type Qr = { url: string; svg: string };

export default function PhoneScannerCard() {
  const { t, toast, err } = useApp();
  const [info, setInfo] = useState<Info | null>(null);
  const [busy, setBusy] = useState(false);
  const [qrLink, setQrLink] = useState<Qr | null>(null);
  const [qrNet, setQrNet] = useState<Qr | null>(null);
  // كود الشبكة المحلية: بيشتغل على نفس الواي فاي من غير Tailscale ومن غير إنترنت.
  const [qrLan, setQrLan] = useState<Qr | null>(null);
  const [openFallback, setOpenFallback] = useState(false);
  // The failure of the last switch press, kept here as well as in info: a refusal must never be
  // invisible just because the next poll came back clean.
  const [fail, setFail] = useState<{ error: string; raw: string; cmd: string; code: number; enable: string; block?: string } | null>(null);
  // Which control is waiting on a background command. Only that control shows «بشتغل…»; nothing
  // else on the page blocks and no spinner covers the screen.
  const [pending, setPending] = useState<string>("");

  const here = () => {
    try { return Number(window.location.port || (window.location.protocol === "https:" ? 443 : 80)); }
    catch { return 0; }
  };

  const load = async () => {
    const p = here();
    try { setInfo(await api<Info>("scan-bridge/info" + (p ? "?port=" + p : ""))); } catch { /* backend asleep */ }
  };

  useEffect(() => { void load(); }, []);
  useEffect(() => {
    if (!info?.enabled || info?.link_url) return;
    const id = setInterval(() => { void load(); }, 5000);
    return () => clearInterval(id);
  }, [info?.enabled, info?.link_url]);

  const grab = (what: string) =>
    fetch("/api/scan/qr?what=" + what + (here() ? "&port=" + here() : ""), { cache: "no-store" })
      .then((r) => r.json())
      .then((j) => ({ url: String(j.url || ""), svg: String(j.svg || "") }))
      .catch(() => null);

  useEffect(() => {
    if (!info?.enabled) { setQrLink(null); setQrNet(null); return; }
    let live = true;
    if (info?.link_url) {
      void grab(info?.link_mode === "public" ? "funnel" : "ts").then((r) => { if (live) setQrLink(r); });
    } else setQrLink(null);
    if (info?.public_url) void grab("net").then((r) => { if (live) setQrNet(r); }); else setQrNet(null);
    if (info?.enabled) void grab("lan").then((r) => { if (live) setQrLan(r); }); else setQrLan(null);
    return () => { live = false; };
  }, [info?.enabled, info?.link_url, info?.link_mode, info?.public_url]);

  async function copyText(v: string) {
    if (!v) return;
    try {
      await navigator.clipboard.writeText(v);
      toast(t("اللينك اتنسخ", "Link copied"), "ok");
    } catch {
      try { window.prompt(t("انسخ اللينك", "Copy the link"), v); } catch { /* nothing else */ }
    }
  }

  async function call(path: string, body?: unknown, key = "") {
    // The press is acknowledged immediately: the control itself shows «بشتغل…» and the rest of
    // the page stays live. The command runs on the server in the background; we ask for the real
    // state until it lands, and «عام» only appears set when Tailscale says it is.
    setPending(key);
    setBusy(true);
    try {
      const r = await api<{ ok?: boolean; state?: string; working?: boolean; enable_url?: string;
                            error?: string; copy_block?: string;
                            fail?: { cmd?: string; code?: number; stderr?: string } }>(path, { method: "POST", body });
      if (r?.working) {
        for (let i = 0; i < 25; i++) {
          await new Promise((res) => setTimeout(res, 1200));
          const fresh = await api<Info>("scan-bridge/info" + (here() ? "?port=" + here() : "")).catch(() => null);
          if (!fresh) continue;
          setInfo(fresh);
          if (fresh.link_error) {
            setFail({ error: fresh.link_error, raw: fresh.link_error_raw || "",
                      cmd: fresh.link_fail?.cmd || "", code: fresh.link_fail?.code ?? -1,
                      enable: fresh.funnel_enable_url || "", block: fresh.link_copy_block });
            break;
          }
          const settled = fresh.link_mode === (body as { mode?: string } | undefined)?.mode
            || (path.includes("open-mobile") && !!fresh.public_url)
            || (path.includes("close-mobile") && !fresh.public_url);
          if (settled) { setFail(null); break; }
        }
      } else if (r && r.ok === false) {
        setFail({ error: r.error || "الطلب ما تمّش", raw: (r.fail?.stderr || "").trim(),
                  cmd: r.fail?.cmd || "", code: typeof r.fail?.code === "number" ? r.fail.code : -1,
                  enable: r.enable_url || "", block: r.copy_block });
      } else if (r && r.ok !== false) {
        setFail(null);
      }
      await load();
      return r;
    } catch (e) {
      setFail({ error: "الطلب ما وصلش للسيرفر", raw: String(e), cmd: "", code: -1, enable: "" });
      err(new Error(String(e)));
      return null;
    } finally { setBusy(false); setPending(""); }
  }

  async function copyProblem() {
    // The block is built on the server, already stripped of the pairing token, the tailnet name,
    // every link and every path under his user folder. If the server did not send one, only the
    // short Arabic line is copied - never a raw line we cannot vouch for.
    const block = fail?.block || info?.link_copy_block
      || ("Mahal phone-link problem\nmessage: " + (fail?.error || info?.link_error || ""));
    try {
      await navigator.clipboard.writeText(block);
      toast(t("اتنسخت — الصقها في الرسالة", "Copied - paste it in the message"), "ok");
    } catch {
      try { window.prompt(t("انسخ التفاصيل", "Copy the details"), block); } catch { /* nothing else */ }
    }
  }

  const mode = info?.link_mode || "off";
  const url = info?.link_url || "";

  const stateWord = mode === "public" ? t("عام", "public") : mode === "private" ? t("خاص", "private") : t("مقفول", "off");
  const stateOk = mode === "public" || mode === "private";

  const hint = !info?.ts_installed
    ? t("نزّل Tailscale على اللاب والموبايل", "Install Tailscale on the laptop and the phone")
    : /مسؤول|Administrator|admin/i.test(info?.ts_error || "")
      ? t("محتاج صلاحية مسؤول", "Needs administrator")
      : (info?.funnel_error || info?.ts_error || t("بيفحص…", "Checking…"));

  return (
    <Card
      title={t("سكانر الموبايل", "Phone scanner")}
      action={
        <div className="flex items-center gap-1">
          <Btn size="sm" kind={info?.enabled ? "primary" : "ghost"} data-phone-toggle
            onClick={() => call("scan-bridge/toggle", { enabled: !info?.enabled })} disabled={busy}>
            {info?.enabled ? t("مفتوح", "On") : t("مقفول", "Off")}
          </Btn>
        </div>
      }
    >
      {info?.enabled && (
        <div className="space-y-2 text-[12px] font-bold">
          {/* one link, one switch */}
          <div className="rounded-xl border border-line bg-panel2 p-2" data-phone-link-block>
            <div className="flex items-center justify-between gap-1">
              <span className="font-black">{t("لينك الموبايل", "Phone link")}</span>
              <div className="flex items-center gap-1">
                <span data-phone-link-chip
                  className={"rounded-full px-2 py-0.5 text-[11px] font-black " + (stateOk ? "bg-good/15 text-good" : "bg-bad/15 text-bad")}>
                  {stateWord}
                </span>
                {stateOk && (
                  <Btn size="sm" kind="ghost" data-phone-link-off disabled={busy}
                    onClick={() => call("scan-bridge/link-mode", { mode: "off" }, "off")}>
                    {pending === "off" ? t("بشتغل…", "Working…") : t("اقفل اللينك", "Close link")}
                  </Btn>
                )}
              </div>
            </div>

            <div className="mt-1 grid grid-cols-2 gap-1 rounded-xl bg-panel p-0.5" data-phone-link-switch>
              <button type="button" data-phone-mode="private" disabled={busy}
                onClick={() => call("scan-bridge/link-mode", { mode: "private" }, "private")}
                className={"rounded-lg px-2 py-1 text-[12px] font-black " + (mode === "private" ? "bg-accent text-white" : "text-mute")}>
                {pending === "private" ? t("بشتغل…", "Working…") : t("خاص", "Private")}
              </button>
              <button type="button" data-phone-mode="public" disabled={busy}
                onClick={() => call("scan-bridge/link-mode", { mode: "public" }, "public")}
                className={"rounded-lg px-2 py-1 text-[12px] font-black " + (mode === "public" ? "bg-accent text-white" : "text-mute")}>
                {pending === "public" ? t("بشتغل…", "Working…") : t("عام", "Public")}
              </button>
            </div>

            {(fail || info?.link_error) && (
              <div className="mt-1 rounded-lg border border-bad/60 bg-bad/10 p-2" data-phone-link-error>
                <div className="text-[12px] font-black text-bad">
                  {fail?.error || info?.link_error}
                </div>
                <div dir="ltr" className="mt-1 max-h-24 overflow-auto text-left text-[10.5px] font-bold text-bad/90" data-phone-link-error-raw>
                  {(fail?.raw || info?.link_error_raw || "").slice(0, 800)}
                </div>
                <div className="mt-1 flex gap-1">
                  <Btn size="sm" kind="ghost" className="flex-1" data-phone-copy-problem onClick={() => void copyProblem()}>
                    {t("انسخ تفاصيل المشكلة", "Copy the problem details")}
                  </Btn>
                  {(fail?.enable || info?.funnel_enable_url) && (
                    <a href={fail?.enable || info?.funnel_enable_url || "#"} target="_blank" rel="noreferrer"
                      data-phone-enable-funnel
                      className="flex-1 rounded-lg bg-accent px-2 py-1 text-center text-[11px] font-black text-white">
                      {t("افتح صفحة التفعيل", "Open the enable page")}
                    </a>
                  )}
                </div>
                {(fail?.enable || info?.funnel_enable_url) && (
                  <div className="mt-1 text-[11px] font-bold text-mute">
                    {t("فعّل الـFunnel من الصفحة، وبعدين دوس «عام» تاني", "Turn the funnel on in that page, then press «عام» again")}
                  </div>
                )}
              </div>
            )}

            {url ? (
              <>
                <div dir="ltr" className="num mt-1 select-all break-all rounded-lg bg-panel px-2 py-2 text-center text-[15px] font-black" data-phone-link-url>
                  {url}
                </div>
                <div className="mt-1 flex gap-1">
                  <Btn size="sm" kind="soft" className="flex-1" data-phone-copy="link" onClick={() => copyText(url)}>
                    {t("انسخ اللينك", "Copy link")}
                  </Btn>
                  <a href={info?.link_scan_url || "#"} target="_blank" rel="noreferrer" data-phone-link-open
                    className="flex-1 rounded-lg border border-line bg-card px-2 py-1 text-center text-[11px] font-black text-ink">
                    {t("افتح السكانر", "Open scanner")}
                  </a>
                </div>
                {qrLink?.svg && <div className="mx-auto mt-1 w-fit rounded-lg bg-white p-1" data-phone-qr-link dangerouslySetInnerHTML={{ __html: qrLink.svg }} />}
              </>
            ) : (
              <div className="mt-1 text-[11px] text-mute" data-phone-link-hint>{hint}</div>
            )}
          </div>

          {/* لينك الشبكة: ده اللي بيفتح من أي موبايل على نفس الواي فاي من غير أي تركيب */}
          {info?.enabled && qrLan?.url && (
            <div className="mt-2 rounded-xl border border-line bg-panel2 p-2" data-phone-lan>
              <div className="flex items-center justify-between">
                <span className="text-[11.5px] font-black">{t("لينك الشبكة (نفس الواي فاي)", "Shop network link (same Wi-Fi)")}</span>
                <span className="rounded-full bg-good/15 px-2 py-0.5 text-[10.5px] font-black text-good">{t("شغال", "on")}</span>
              </div>
              <div dir="ltr" className="num mt-1 select-all break-all rounded-lg bg-panel px-2 py-1.5 text-center text-[11.5px] font-bold" data-phone-lan-url>
                {qrLan.url}
              </div>
              {qrLan.svg && <div className="mx-auto mt-1 w-fit rounded-lg bg-white p-1" data-phone-qr-lan dangerouslySetInnerHTML={{ __html: qrLan.svg }} />}
              <div className="mt-1 text-[10.5px] font-bold text-mute">
                {t("افتح الكاميرا على الموبايل وصوّر الكود — بيفتح السكانر على طول.", "Point the phone camera at the code — it opens the scanner.")}
              </div>
            </div>
          )}

          {/* the fallback stays folded */}
          <div className="rounded-xl border border-line bg-panel2 p-2">
            <button type="button" data-phone-net-toggle onClick={() => setOpenFallback((v) => !v)}
              className="flex w-full items-center justify-between gap-1">
              <span className="font-black">{t("لينك احتياطي", "Fallback link")}</span>
              <span className="flex items-center gap-1">
                <span data-phone-net-chip className={"rounded-full px-2 py-0.5 text-[11px] font-black " + (info?.public_url ? "bg-good/15 text-good" : "bg-bad/15 text-bad")}>
                  {info?.public_url ? t("شغال", "on") : t("مقفول", "off")}
                </span>
                <span className="text-[11px] text-mute">{openFallback ? "▲" : "▼"}</span>
              </span>
            </button>
            {openFallback && (
              <div className="mt-1" data-phone-net-body>
                {info?.public_url ? (
                  <>
                    <div dir="ltr" className="num select-all break-all rounded-lg bg-panel px-2 py-2 text-center text-[14px] font-black" data-phone-public-url>
                      {info.public_url}
                    </div>
                    <div className="mt-1 flex gap-1">
                      <Btn size="sm" kind="soft" className="flex-1" data-phone-copy="net" onClick={() => copyText(info?.public_url || "")}>
                        {t("انسخ اللينك", "Copy link")}
                      </Btn>
                      <Btn size="sm" kind="ghost" className="flex-1" data-phone-close-mobile disabled={busy}
                        onClick={() => call("scan-bridge/close-mobile", undefined, "closenet")}>
                        {pending === "closenet" ? t("بشتغل…", "Working…") : t("اقفل اللينك", "Close link")}
                      </Btn>
                    </div>
                    {qrNet?.svg && <div className="mx-auto mt-1 w-fit rounded-lg bg-white p-1" data-phone-qr-net dangerouslySetInnerHTML={{ __html: qrNet.svg }} />}
                  </>
                ) : (
                  <Btn size="sm" className="w-full" data-phone-open-mobile disabled={busy}
                    onClick={() => call("scan-bridge/open-mobile", undefined, "net")}>
                    {pending === "net" ? t("بشتغل…", "Working…") : info?.tunnel_enabled ? t("بيجهز…", "Preparing…") : t("فتح من الموبايل", "Open on the phone")}
                  </Btn>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
