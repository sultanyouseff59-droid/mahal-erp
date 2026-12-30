"use client";
import { MahalMark, DevCredit } from "@/components/Brand";
import { useEffect, useState } from "react";
import { useApp } from "@/lib/ctx";
import { Btn, Field, Input } from "@/components/ui";

export default function Login() {
  const { t, lang, setLang } = useApp();
  const [u, setU] = useState(""); const [p, setP] = useState(""); const [remember, setRemember] = useState(true);
  // النشاط: بيتختار على شاشة الدخول، والبرنامج بيفتح عليه. لو النسخة محدّد لها نشاط (activity.txt
  // جنب البرنامج) بيبان كنشاط ثابت مش بيتغيّر — ومفيش أي مكان جوه البرنامج بيغيّره.
  const [act, setAct] = useState(""); const [actOpts, setActOpts] = useState<{ key: string; name_ar: string; name_en: string }[]>([]);
  const [actFixed, setActFixed] = useState(false);
  const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false); const [brand, setBrand] = useState(""); const [logo, setLogo] = useState("");
  useEffect(() => { try { const s = localStorage.getItem("mam_user"); if (s) setU(s); } catch {} fetch("/api/branding").then((r) => r.json()).then((d) => { setBrand(d.name || ""); setLogo(d.logo || ""); }).catch(() => {}); }, []);
  useEffect(() => {
    fetch("/api/session/activity").then((r) => r.json()).then((d) => {
      setActOpts(Array.isArray(d?.options) ? d.options : []);
      setAct(String(d?.current || d?.build || ""));
      setActFixed(Boolean(d?.build));
    }).catch(() => {});
  }, []);
  async function go(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setMsg("");
    try {
      const r = await fetch("/api/session/login", { method: "POST", headers: { "Content-Type": "application/json", "x-mam-client": "web" }, body: JSON.stringify({ username: u.trim(), password: p, remember, activity: act }) });
      if (r.ok) { try { localStorage.setItem("mam_user", u.trim()); } catch {} location.href = "/"; return; }
      const d = await r.json().catch(() => ({}));
      setMsg(r.status === 502 ? t("النظام لسه بيجهز، جرّب بعد ثواني.", "The system is still starting, try again in a few seconds.") : r.status === 401 || r.status === 400 ? t("اسم المستخدم أو كلمة المرور غير صحيحة.", "Wrong username or password.") : (d.detail || t("تعذر تسجيل الدخول", "Could not sign in")));
    } catch { setMsg(t("تعذر الاتصال بالنظام", "Could not reach the system")); } finally { setBusy(false); }
  }
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-5 bg-bg p-4"
      style={{ backgroundImage: "radial-gradient(1100px 620px at 74% -14%, rgb(var(--accent) / .28), transparent 62%), radial-gradient(820px 520px at 16% 104%, rgb(var(--accent) / .16), transparent 62%)" }}>
      <div className="flex flex-col items-center gap-1.5">
        {logo
          ? <img src={logo} alt={brand || "logo"} draggable={false} style={{ height: 92, width: "auto", maxWidth: 260, objectFit: "contain" }} />
          : <><MahalMark height={84} />
            <img src="/brand/brand_wordmark_orange.png" alt="MAHAL" draggable={false} style={{ height: 42, width: "auto" }} /></>}
        <div className="text-[10px] font-bold tracking-[0.42em] text-white/70" dir="ltr">BUSINESS MANAGEMENT SYSTEM</div>
        <div className="mt-1.5 flex items-center gap-3">
          <span className="h-px w-10 bg-white/25" />
          <span className="rounded-full px-4 py-1 text-[12px] font-bold text-white shadow" style={{ background: "linear-gradient(180deg,rgb(var(--accent)),rgb(var(--accent)))" }}>Your Business. One Place.</span>
          <span className="h-px w-10 bg-white/25" />
        </div>
      </div>
      <form onSubmit={go} className="w-full max-w-sm space-y-4 rounded-3xl border border-line bg-panel p-7 shadow-card">
        {brand ? <div className="text-center text-sm font-bold text-mute">{brand}</div> : null}
        {actOpts.length > 0 && (
          actFixed ? (
            <div data-login-activity-fixed className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel2 px-3 py-2.5 text-[13px]">
              <span className="font-bold text-mute">{t("نشاط البرنامج", "Program activity")}</span>
              <b className="font-black text-ink">{t((actOpts.find((o) => o.key === act) || {}).name_ar || "", (actOpts.find((o) => o.key === act) || {}).name_en || "")}</b>
            </div>
          ) : (
            <label className="block">
              <span className="mb-1 block text-[11.5px] font-bold text-mute">{t("نشاط البرنامج", "Program activity")}</span>
              <select data-login-activity value={act} onChange={(e) => setAct(e.target.value)} dir="rtl"
                className="w-full rounded-xl border border-line bg-panel2 px-3 py-2.5 text-[13.5px] font-bold text-ink outline-none focus:border-accent">
                {actOpts.map((o) => <option key={o.key} value={o.key}>{t(o.name_ar, o.name_en)}</option>)}
              </select>
              <span className="mt-1 block text-[10.5px] text-mute">{t("البرنامج بيفتح على النشاط اللي تختاره هنا — ومفيش تغيير ليه من جوه البرنامج.",
                "The program opens on the activity chosen here — it is not changed from inside the program.")}</span>
            </label>
          )
        )}
        <Field label={t("اسم المستخدم", "Username")}><Input value={u} onChange={(e) => setU(e.target.value)} autoFocus autoComplete="username" dir="ltr" /></Field>
        <Field label={t("كلمة المرور", "Password")}><Input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" dir="ltr" /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="h-4 w-4 accent-[rgb(var(--accent))]" />{t("تذكرني على هذا الجهاز", "Remember me on this device")}</label>
        {msg && <div className="rounded-xl bg-bad/15 p-3 text-sm font-semibold text-bad">{msg}</div>}
        <button disabled={busy || !u || !p} className="w-full rounded-xl bg-accent py-3 font-extrabold text-accentink disabled:opacity-40">{busy ? "..." : t("دخول", "Sign in")}</button>
        <button type="button" onClick={() => setLang(lang === "ar" ? "en" : "ar")} className="w-full text-center text-xs text-mute hover:text-ink">{lang === "ar" ? "English" : "عربي"}</button>
      </form>
      <DevCredit className="text-center text-xs font-semibold text-white/55" />
    </div>);
}
