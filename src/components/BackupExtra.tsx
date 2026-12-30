"use client";
/** النسخ الاحتياطي المتقدم: استرجاع آخر نسخة بزر واحد، نسخة تانية بره الجهاز، وتصفير شركة واحدة.
 *  كل الحمايات على السيرفر؛ الشاشة بتعرض الأرقام قبل أي حاجة وبعدين تطلب التأكيد. */
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { friendly } from "@/lib/api";
import { Btn, Card, Field, Input, useAsync } from "@/components/ui";

const fmtSize = (n?: number | null) => (!n ? "-" : n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB");
const fmtWhen = (iso?: string | null) => { if (!iso) return "-"; const d = new Date(iso); return isNaN(d.getTime()) ? "-" : d.toLocaleString("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }); };
const fmtAge = (s?: number | null) => {
  if (s === null || s === undefined) return "";
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} دقيقة`;
  if (s < 86400) return `${Math.round(s / 3600)} ساعة`;
  return `${Math.round(s / 86400)} يوم`;
};

/** استرجاع آخر نسخة: تاريخها وحجمها ومحتواها قبل ما يرجّع. */
export function RestoreLatestCard() {
  const { t, err, toast } = useApp();
  // مفيش نسخة = حالة عادية مش خطأ: الشاشة ما تفضلش في تحميل/خطأ للأبد
  const latest = useAsync<any>(() => api("admin/restore/latest").catch((e) => ({ available: false, reason: friendly(e) })), []);
  const [pw, setPw] = useState(""); const [word, setWord] = useState("");
  const [busy, setBusy] = useState(false); const [done, setDone] = useState<any>(null);
  const l = latest.data;

  async function go() {
    setBusy(true);
    try {
      const r = await api("admin/restore/latest", { method: "POST",
        body: { name: l.name, current_password: pw, confirm: word } });
      setDone(r); setPw(""); setWord("");
      toast(t("رجعت آخر نسخة", "Restored the latest backup"));
      setTimeout(() => { location.href = "/login"; }, 6000);
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  if (done) return <Card title={t("تم الاسترجاع", "Restore done")}>
    <div data-restore-latest-done className="space-y-1 text-sm">
      <p>{t("رجعت البيانات من:", "Data restored from:")} <span className="num font-bold" dir="ltr">{done.from}</span></p>
      <p className="text-mute">{t("النسخة كانت بتاريخ", "Backup made on")} <span className="num" dir="ltr">{fmtWhen(done.backup_created_at)}</span>{" · "}<span className="num">{fmtSize(done.backup_bytes)}</span></p>
      <p className="text-mute">{t("الوقت اللي خده الاسترجاع:", "Restore took:")} <span className="num font-bold" dir="ltr">{((done.elapsed_ms ?? 0) / 1000).toFixed(1)}s</span></p>
      <p className="text-mute">{t("نسخة أمان من الوضع اللي كان قبل الاسترجاع:", "Safety copy of the state before it:")} <span className="num" dir="ltr">{done.safety_backup}</span></p>
      <p className="text-mute">{t("هيتم تسجيل خروجك خلال ثواني.", "You will be signed out in a few seconds.")}</p>
    </div></Card>;

  return <Card title={t("استرجاع آخر نسخة (بزر واحد)", "Restore the latest backup")}>
    {!l ? <p className="text-sm text-mute">{t("بقرأ النسخ…", "Reading backups…")}</p>
      : !l.available ? <p className="text-sm text-mute">{t("مفيش نسخة احتياطية على الجهاز لسه. اعمل نسخة الأول.", "No backup on this device yet. Make one first.")}</p>
      : <div className="space-y-3">
        <div data-restore-latest-info className="rounded-xl border border-line bg-panel2 px-3 py-2 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold">{t("آخر نسخة", "Latest backup")}</span>
            <span className="num font-bold text-accent" dir="ltr">{fmtWhen(l.created_at)}</span>
          </div>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-mute">
            <span>{t("الحجم:", "Size:")} <span className="num font-bold text-ink">{fmtSize(l.bytes)}</span></span>
            <span>{t("من:", "Age:")} <span className="num font-bold text-ink">{fmtAge(l.age_seconds)}</span></span>
            <span>{t("عدد النسخ:", "Backups:")} <span className="num font-bold text-ink">{l.backups_count}</span></span>
            {l.fingerprint_ok === true && <span className="text-ok">{t("البصمة مطابقة", "Fingerprint matches")}</span>}
            {l.fingerprint_ok === false && <span className="text-bad">{t("البصمة مش مطابقة — مش هتترجع", "Fingerprint mismatch — will be refused")}</span>}
            {l.fingerprint_ok === null && <span className="text-warn" data-restore-latest-nofp>{t("النسخة دي من غير بصمة (نسخة قديمة) — مش هينفع نتأكد إنها ما اتغيرتش", "This backup has no fingerprint (an older one) — its integrity cannot be checked")}</span>}
          </div>
          {l.inside && <div className="mt-1 text-[12px] text-mute" data-restore-latest-inside>
            {t("جوّه النسخة:", "Inside the backup:")}{" "}
            <span className="num font-bold text-ink">{l.inside.sales_invoices}</span> {t("فاتورة", "invoices")}{" · "}
            <span className="num font-bold text-ink">{l.inside.products}</span> {t("صنف", "items")}{" · "}
            <span className="num font-bold text-ink">{l.inside.customers}</span> {t("عميل", "customers")}
          </div>}
        </div>
        <p className="text-xs text-mute">{t("أي شغل اتعمل بعد النسخة دي هيتمسح. البرنامج بيحفظ نسخة أمان من الوضع الحالي الأول، وبعدها بيسجل خروجك.",
          "Anything done after this backup is erased. A safety copy of the current state is saved first, then you are signed out.")}</p>
        <Field label={t("كلمة سر حسابك", "Your account password")}><Input type="password" aria-label="restore-latest-password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <Field label={t("اكتب RESTORE للتأكيد", "Type RESTORE to confirm")}><Input dir="ltr" aria-label="restore-latest-word" value={word} onChange={(e) => setWord(e.target.value)} placeholder="RESTORE" /></Field>
        <Btn kind="danger" data-restore-latest-go disabled={busy || !pw || word !== "RESTORE" || l.fingerprint_ok === false} onClick={go}>
          {busy ? t("بسترجع…", "Restoring…") : t("استرجع النسخة دي الآن", "Restore this backup now")}
        </Btn>
      </div>}
  </Card>;
}

/** نسخة تانية بره الجهاز: مجلد Google Drive/OneDrive اللي على الجهاز. */
export function OffsiteCard() {
  const { t, err, toast } = useApp();
  const st = useAsync<any>(() => api("admin/offsite").catch((e) => ({ enabled: false, reason: friendly(e) })), []);
  const [busy, setBusy] = useState(false);
  const s = st.data;
  const [folder, setFolder] = useState<string>("");

  async function save(path: string | null, enabled: boolean) {
    setBusy(true);
    try {
      await api("admin/offsite", { method: "POST", body: { enabled, folder: path } });
      toast(enabled ? t("اتفعّلت النسخة التانية", "Off-site copy is on") : t("اتقفلت النسخة التانية", "Off-site copy is off"));
      st.reload();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function pick() {
    const desk = (window as any).mamDesktop;
    if (desk?.pickFolder) {
      const picked = await desk.pickFolder();
      if (picked?.ok && picked.path) await save(picked.path, true);
      return;
    }
    const typed = window.prompt(t("اكتب مسار مجلد Google Drive على الجهاز", "Type the path of your Google Drive folder"), folder || s?.folder || "");
    if (typed) await save(typed, true);
  }
  async function syncNow() {
    setBusy(true);
    try { const r = await api("admin/offsite/now", { method: "POST" }); toast(t("اتنقل اللي كان مستحق", "Pending copies sent")); st.reload(); return r; }
    catch (e) { err(e); } finally { setBusy(false); }
  }

  return <Card title={t("نسخة تانية بره الجهاز (Google Drive)", "A second copy off this device (Google Drive)")}>
    {!s ? <p className="text-sm text-mute">…</p> : <div className="space-y-2">
      <p className="text-xs text-mute">{t("كل نسخة بتتحط كمان في مجلد Google Drive اللي على جهازك، وDrive بيطلعها للسحابة لوحده. لو النت قطع النسخة بتستنى وترجع لوحدها. مفيش حاجة بتروح لأي حد تاني.",
        "Every backup is also written into the Google Drive folder on your machine, and Drive uploads it by itself. If the internet drops the copy waits and resumes. Nothing goes anywhere else.")}</p>
      <div data-offsite-status className="rounded-xl border border-line bg-panel2 px-3 py-2 text-[12px]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-bold">{s.enabled ? <span className="text-ok">{t("مفعّلة", "On")}</span> : <span className="text-mute">{t("مقفولة", "Off")}</span>}</span>
          <span className="num break-all text-mute" dir="ltr">{s.folder || "-"}</span>
        </div>
        {s.enabled && <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-mute">
          <span>{t("آخر نسخة وصلت:", "Last copy sent:")} <span className="num font-bold text-ink" dir="ltr">{fmtWhen(s.last_ok_at)}</span></span>
          <span>{t("في الانتظار:", "Waiting:")} <span className="num font-bold text-ink">{s.pending}</span></span>
          {s.last_error && <span className="text-bad">{t("آخر محاولة فشلت — هتعيد لوحدها", "Last attempt failed — will retry")}</span>}
        </div>}
      </div>
      {Array.isArray(s.detected) && s.detected.length > 0 && <div className="flex flex-wrap gap-2" data-offsite-detected>
        {s.detected.slice(0, 4).map((d: any) => <button key={d.path} type="button" onClick={() => save(d.path, true)} disabled={busy}
          className="rounded-lg border border-line bg-panel px-3 py-1 text-xs font-bold text-ink hover:border-accent disabled:opacity-50">{d.label}</button>)}
      </div>}
      <div className="flex flex-wrap gap-2">
        <Btn data-offsite-pick disabled={busy} onClick={pick}>{t("اختار مجلد الدرايف", "Choose the Drive folder")}</Btn>
        {s.enabled && <Btn kind="ghost" data-offsite-sync disabled={busy} onClick={syncNow}>{t("انقل اللي مستحق دلوقتي", "Send pending now")}</Btn>}
        {s.enabled && <Btn kind="soft" data-offsite-off disabled={busy} onClick={() => save(null, false)}>{t("اقفلها", "Turn off")}</Btn>}
      </div>
    </div>}
  </Card>;
}

const GROUP_AR: Record<string, string> = { products: "المنتجات والأصناف", inventory: "المخزون", sales: "المبيعات والعملاء", purchases: "المشتريات والموردين", accounting: "الحسابات والمصروفات", hr: "الموارد البشرية", assets: "الأصول", expenses: "المصروفات", structure: "الفروع والماركات والمخازن", cars: "العربيات", restaurants: "المطعم", treasury: "الشيكات والبنك", shifts: "الورديات", custom_fields: "حقول مخصصة", other: "بيانات تانية" };

/** تصفير شركة واحدة: بيوري اللي هيتمسح واللي هيفضل، ويطلب كود الشركة + RESET + كلمة السر. */
export function CompanyResetCard() {
  const { t, err } = useApp();
  const [pv, setPv] = useState<any>(null);
  const [pw, setPw] = useState(""); const [code, setCode] = useState(""); const [word, setWord] = useState("");
  const [busy, setBusy] = useState(false); const [done, setDone] = useState<any>(null);

  async function start() { try { setPv(await api("admin/company-reset/preview")); setPw(""); setCode(""); setWord(""); } catch (e) { err(e); } }
  async function go() {
    setBusy(true);
    try {
      const r = await api("admin/company-reset", { method: "POST", body: { company_id: pv.company.id,
        confirm: code, word, current_password: pw, preview_token: pv.preview_token } });
      setDone(r); setPv(null); setTimeout(() => { location.href = "/login"; }, 5000);
    } catch (e) { err(e); } finally { setBusy(false); setPw(""); }
  }

  if (done) return <Card title={t("اتصفرت الشركة", "Company reset done")}>
    <div data-company-reset-done className="space-y-1 text-sm">
      <p>{t("بيانات الشركة اتمسحت، وباقي الشركات زي ما هي. النسخة الأمان:", "This company's data was cleared; other companies untouched. Safety backup:")} <span className="num font-bold" dir="ltr">{done.backup_file}</span></p>
      <p className="text-mute">{t("هيتم تسجيل خروجك خلال ثواني.", "You will be signed out in a few seconds.")}</p>
    </div></Card>;

  return <Card title={t("تصفير شركة واحدة", "Reset one company")}>
    {!pv ? <div className="space-y-2">
      <p className="text-sm text-mute">{t("بيمسح بيانات شركة واحدة بس ويسيب أي شركة تانية على حالها، وحساب المدير بيفضل. بيتعمل نسخة أمان إجبارية قبل أي مسح.",
        "Erases one company's data and leaves any other company untouched; the admin account stays. A mandatory safety backup is written first.")}</p>
      <Btn kind="danger" data-company-reset-start onClick={start}>{t("اعرض اللي هيتمسح", "Show what will be erased")}</Btn>
    </div>
    : <div className="space-y-3">
      <div className="rounded-xl bg-bad/10 p-3 text-sm font-bold text-bad">
        {t("هيتمسح نهائيا من:", "Will be erased from:")} <span className="num">{pv.company.name}</span>
      </div>
      <ul className="grid gap-1 text-sm sm:grid-cols-2">{Object.entries(pv.will_clear as Record<string, number>).map(([k, v]) =>
        <li key={k} className="flex justify-between rounded-lg bg-panel2 px-3 py-2"><span>{GROUP_AR[k] ?? k}</span><span className="num font-bold">{v}</span></li>)}
      </ul>
      {Array.isArray(pv.will_keep?.other_companies) && pv.will_keep.other_companies.length > 0 &&
        <div className="rounded-xl bg-ok/10 px-3 py-2 text-sm text-ok" data-company-reset-others>
          {t("هيفضل زي ما هو:", "Left untouched:")} {pv.will_keep.other_companies.map((c: any) => c.name).join("، ")}
        </div>}
      <Field label={t("كلمة سر حسابك", "Your account password")}><Input type="password" aria-label="company-reset-password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
      <Field label={t(`اكتب كود الشركة (${pv.company.code})`, `Type the company code (${pv.company.code})`)}><Input dir="ltr" aria-label="company-reset-code" value={code} onChange={(e) => setCode(e.target.value)} placeholder={pv.company.code} /></Field>
      <Field label={t("واكتب الكلمة RESET كتأكيد تاني", "And type RESET as a second confirmation")}><Input dir="ltr" aria-label="company-reset-word" value={word} onChange={(e) => setWord(e.target.value)} placeholder="RESET" /></Field>
      <div className="flex gap-2">
        <Btn kind="danger" data-company-reset-go disabled={busy || !pw || code !== pv.company.code || word !== "RESET"} onClick={go}>{t("امسح بيانات الشركة دي", "Erase this company's data")}</Btn>
        <Btn kind="ghost" onClick={() => setPv(null)}>{t("إلغاء", "Cancel")}</Btn>
      </div>
    </div>}
  </Card>;
}
