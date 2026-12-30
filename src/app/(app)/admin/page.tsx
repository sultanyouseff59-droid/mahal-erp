"use client";
import { api, download, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useState } from "react";
import { Page, useAsync, Btn, Card, Field, Input } from "@/components/ui";
import { Auto, Form, Report, Tabs } from "@/components/Auto";
import RoleForm, { NewUserCard } from "@/components/RoleForm";
import { CompanyResetCard, OffsiteCard, RestoreLatestCard } from "@/components/BackupExtra";


const GROUP_AR: Record<string, string> = { products: "المنتجات والأصناف", inventory: "المخزون", sales: "المبيعات والعملاء", purchases: "المشتريات والموردين", accounting: "الحسابات والمصروفات", hr: "الموارد البشرية", assets: "الأصول", structure: "الفروع والماركات والمخازن", other_users: "مستخدمين آخرين", other: "بيانات تانية" };
/** Full reset: admin only (enforced by the server). Shows what will be erased, needs the account password, the typed word RESET and a tick. A backup file is written first. */
function ResetCard() {
  const { t, err } = useApp();
  const [pv, setPv] = useState<any>(null); const [pw, setPw] = useState(""); const [word, setWord] = useState(""); const [ok, setOk] = useState(false); const [busy, setBusy] = useState(false); const [done, setDone] = useState<string | null>(null);
  async function start() { try { setPv(await api("admin/reset/preview")); setPw(""); setWord(""); setOk(false); } catch (e) { err(e); } }
  async function go() {
    setBusy(true);
    try { const r = await api("admin/reset", { method: "POST", body: { confirm: word, current_password: pw, preview_token: pv.preview_token, clear_audit_history: false } }); setDone(r.backup_file); setPv(null); setTimeout(() => { location.href = "/login"; }, 5000); }
    catch (e) { err(e); } finally { setBusy(false); setPw(""); }
  }
  if (done) return <Card title={t("تمت إعادة الضبط", "Reset done")}><p className="text-sm">{t("اتمسحت كل البيانات. اتحفظت نسخة احتياطية قبل المسح باسم:", "All data was erased. A backup was saved first as:")} <span className="num font-bold" dir="ltr">{done}</span></p><p className="mt-2 text-sm text-mute">{t("هيتم تسجيل خروجك خلال ثواني. ادخل تاني بنفس حساب المدير.", "You will be signed out in a few seconds. Sign in again with the same admin account.")}</p></Card>;
  return (
    <Card title={t("إعادة ضبط البرنامج بالكامل (مسح كل البيانات)", "Reset the whole program (erase all data)")}>
      {!pv ? <div className="space-y-3"><p className="text-sm text-mute">{t("بيمسح كل بيانات الشغل ويبدأ من الصفر. حساب المدير بيفضل. بيتعمل نسخة احتياطية قبل أي مسح. للمدير بس.", "Erases all business data and starts clean. The admin account stays. A backup is written before anything is erased. Administrators only.")}</p>
        <Btn kind="danger" onClick={start}>{t("ابدأ إعادة الضبط", "Start reset")}</Btn></div>
      : <div className="space-y-3">
        <div className="rounded-xl bg-bad/10 p-3 text-sm font-bold text-bad">{t("هيتمسح نهائيا من البرنامج (النسخة الاحتياطية بس هتفضل):", "Will be erased from the program (only the backup remains):")}</div>
        <ul className="grid gap-1 text-sm sm:grid-cols-2">{Object.entries(pv.will_clear as Record<string, number>).map(([k, v]) => <li key={k} className="flex justify-between rounded-lg bg-panel2 px-3 py-2"><span>{GROUP_AR[k] ?? k}</span><span className="num font-bold">{v}</span></li>)}</ul>
        <Field label={t("كلمة سر حسابك", "Your account password")}><Input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <Field label={t("اكتب الكلمة RESET بالإنجليزي للتأكيد", "Type RESET to confirm")}><Input dir="ltr" value={word} onChange={(e) => setWord(e.target.value)} placeholder="RESET" /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} />{t("فاهم إن ده هيمسح كل البيانات", "I understand this erases all data")}</label>
        <div className="flex gap-2"><Btn kind="danger" disabled={busy || !pw || word !== "RESET" || !ok} onClick={go}>{t("امسح كل شيء الآن", "Erase everything now")}</Btn><Btn kind="ghost" onClick={() => { setPv(null); setPw(""); }}>{t("إلغاء", "Cancel")}</Btn></div></div>}
    </Card>);
}

const fmtSize = (n: number) => (n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB");
const fmtWhen = (iso?: string | null) => { if (!iso) return "-"; const d = new Date(iso); return isNaN(d.getTime()) ? "-" : d.toLocaleString("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }); };
const KIND_AR: Record<string, string> = { manual: "نسخة يدوية", auto: "نسخة تلقائية", "pre-reset": "قبل إعادة ضبط" };

/** Backup tab: make a backup now and list the ones already on this device (name, date, size). */
function BackupCard({ backups }: { backups: { data: any; reload: () => void } }) {
  const { t, err, toast } = useApp();
  const [busy, setBusy] = useState(false);
  const [busyOpen, setBusyOpen] = useState(false);
  const folder = useAsync<any>(() => api("admin/backup-folder"), []);
  const status = useAsync<any>(() => api("admin/backup-status"), []);
  const rows: any[] = Array.isArray(backups.data) ? backups.data : [];
  const st = status.data;
  const every = Number(st?.every_minutes ?? 1440);
  async function setEvery(mins: number) {
    try {
      await api("admin/backup-schedule", { method: "POST", body: { enabled: true, every_minutes: mins } });
      toast(t("اتحفظ موعد النسخ التلقائي", "Automatic backup schedule saved"));
      status.reload();
    } catch (e) { err(e); }
  }
  async function openFolder() {
    setBusyOpen(true);
    try {
      const desk = (window as any).mamDesktop;
      const r = desk?.openFolder ? await desk.openFolder(folder.data?.folder ?? "") : await api("admin/backup-folder/open", { method: "POST" });
      const ok = desk?.openFolder ? !!r?.ok : !!r?.opened;
      if (!ok) toast(t("مقدرتش افتح المجلد. افتحه من المسار المكتوب فوق.", "Could not open the folder. Open it from the path above."));
    } catch (e) { err(e); } finally { setBusyOpen(false); }
  }
  async function changeFolder() {
    setBusyOpen(true);
    try {
      const desk = (window as any).mamDesktop;
      if (desk?.pickFolder) {
        const picked = await desk.pickFolder();
        if (!picked?.ok || !picked.path) return;
        await api("admin/backup-folder", { method: "POST", body: { folder: picked.path } });
      } else {
        const typed = window.prompt(t("اكتب مسار المجلد", "Type the folder path"), folder.data?.folder ?? "");
        if (!typed) return;
        await api("admin/backup-folder", { method: "POST", body: { folder: typed } });
      }
      toast(t("اتغير مجلد النسخ", "Backups folder changed"));
      folder.reload(); backups.reload();
    } catch (e) { err(e); } finally { setBusyOpen(false); }
  }
  async function now() {
    setBusy(true);
    try { await api("admin/backup", { method: "POST", body: {} }); toast(t("تم عمل نسخة احتياطية", "Backup created")); backups.reload(); status.reload(); }
    catch (e) { err(e); status.reload(); } finally { setBusy(false); }
  }
  return <Card title={t("نسخة احتياطية", "Backup")}>
    <div className="flex flex-wrap items-center gap-3">
      <Btn disabled={busy} onClick={now}>{t("اعمل نسخة الآن", "Back up now")}</Btn>
      <Btn kind="ghost" onClick={backups.reload}>{t("تحديث القائمة", "Refresh list")}</Btn>
    </div>
    <div className="mt-3 rounded-xl border border-line px-3 py-2" data-backup-status>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12px] font-bold text-mute">{t("النسخ التلقائي", "Automatic backup")}</span>
        <span className="flex gap-2">
          <button type="button" data-backup-daily onClick={() => setEvery(1440)} className={`rounded-lg border px-3 py-1 text-xs font-bold ${every === 1440 ? "border-accent bg-accent/10 text-accent" : "border-line bg-panel text-ink"}`}>{t("كل يوم", "Daily")}</button>
          <button type="button" data-backup-hourly onClick={() => setEvery(60)} className={`rounded-lg border px-3 py-1 text-xs font-bold ${every === 60 ? "border-accent bg-accent/10 text-accent" : "border-line bg-panel text-ink"}`}>{t("كل ساعة", "Hourly")}</button>
        </span>
      </div>
      <div className="mt-1 text-[12px] font-bold" data-backup-last-ok>
        {st?.last_ok_at
          ? <span className="text-ok">{t("آخر نسخة نجحت:", "Last successful backup:")} <span className="num" dir="ltr">{fmtWhen(st.last_ok_at)}</span></span>
          : <span className="text-mute">{t("لسه مفيش نسخة ناجحة.", "No successful backup yet.")}</span>}
      </div>
      {st?.last_sha256 && <div className="mt-1 text-[11.5px] font-bold text-mute" data-backup-hash>
        {t("بصمة آخر نسخة (sha256):", "Last backup fingerprint (sha256):")}{" "}
        <span className="select-all break-all" dir="ltr">{st.last_sha256}</span>
        {st?.last_bytes ? <span> · <span className="num">{fmtSize(Number(st.last_bytes))}</span></span> : null}
      </div>}
      {st?.last_error
        ? <div className="mt-1 text-[12px] font-bold text-bad" data-backup-last-error>
            {t("آخر محاولة فشلت:", "Last attempt failed:")} <span className="num" dir="ltr">{fmtWhen(st.last_error_at)}</span>
            <span className="block text-[11px] font-normal" dir="ltr">{String(st.last_error).slice(0, 160)}</span>
          </div>
        : null}
    </div>
    <p className="mt-2 text-xs text-mute">{t("النسخ بتتحفظ على الجهاز جوه مجلد بيانات البرنامج، ومفيش نسخة بتتمسح لوحدها.", "Backups stay on this device in the program's data folder, and none is deleted on its own.")}</p>
    {st?.db_file ? <div className="mt-1 rounded-xl bg-panel2 px-3 py-2" data-db-file>
      <div className="text-[11px] font-bold text-mute">{t("ملف بيانات البرنامج (انسخه بعد إغلاق البرنامج):", "The program's data file (copy it with the program closed):")}</div>
      <div className="num break-all text-[12px] font-bold text-ink" dir="ltr">{st.db_file}</div>
    </div> : null}
    <div className="mt-2 rounded-xl bg-panel2 px-3 py-2" data-backup-folder>
      <div className="text-[11px] font-bold text-mute">{t("مكان النسخ على الجهاز:", "Backups folder on this device:")}</div>
      <div className="num break-all text-[12px] font-bold text-ink" dir="ltr">{folder.data?.folder ?? "..."}</div>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" data-open-backup-folder onClick={openFolder} disabled={busyOpen} className="rounded-lg border border-line bg-panel px-3 py-1.5 text-xs font-bold text-accent hover:border-accent disabled:opacity-50">{t("افتح مجلد النسخ", "Open backups folder")}</button>
        <button type="button" data-change-backup-folder onClick={changeFolder} disabled={busyOpen} className="rounded-lg border border-line bg-panel px-3 py-1.5 text-xs font-bold text-ink hover:border-accent disabled:opacity-50">{t("تغيير المجلد", "Change folder")}</button>
      </div>
    </div>
    <div className="mt-3" data-backup-list>
      {rows.length === 0
        ? <p className="text-sm text-mute">{t("مفيش نسخ احتياطية لسه.", "No backups yet.")}</p>
        : <ul className="max-h-72 divide-y divide-line overflow-auto rounded-xl border border-line">{rows.map((b) => <li key={b.name} data-backup-row className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2 text-sm">
            <span className="num font-bold" dir="ltr">{fmtWhen(b.created_at)}</span>
            <span className="text-xs text-mute">{KIND_AR[b.kind] ?? b.kind}</span>
            <span className="num text-xs text-mute" dir="ltr">{b.name}</span>
            <span className="num font-bold" dir="ltr">{fmtSize(b.bytes)}</span>
            {b.has_fingerprint === false && <span data-no-fingerprint className="rounded-md bg-warn/15 px-2 py-0.5 text-[11px] font-bold text-warn">{t("من غير بصمة", "no fingerprint")}</span>}
          </li>)}</ul>}
    </div>
  </Card>;
}

/** Restore: pick a backup, the admin password and the typed word RESTORE. The server saves a safety copy of the current state first. */
function RestoreCard({ backups }: { backups: { data: any; reload: () => void } }) {
  const { t, err, toast } = useApp();
  const rows: any[] = Array.isArray(backups.data) ? backups.data : [];
  const [fileInput, setFileInput] = useState("");
  const [pick, setPick] = useState(""); const [pw, setPw] = useState(""); const [word, setWord] = useState(""); const [busy, setBusy] = useState(false); const [done, setDone] = useState<any>(null);
  async function go() {
    setBusy(true);
    try { const r = await api("admin/restore", { method: "POST", body: { name: pick, confirm: word, current_password: pw } }); setDone(r); setPw(""); setWord(""); setTimeout(() => { location.href = "/login"; }, 6000); }
    catch (e) { err(e); } finally { setBusy(false); setPw(""); }
  }
  async function importFile(f: File | null | undefined) {
    if (!f) return;
    if (!/\.json$/i.test(f.name)) { toast(t("اختار ملف نسخة احتياطية بصيغة json", "Pick a .json backup file")); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("current_password", pw);
      fd.append("confirm", word);
      fd.append("file", f, f.name);
      const res = await fetch("/api/proxy/admin/restore-file", { method: "POST", body: fd, headers: { "x-mam-client": "web" }, credentials: "same-origin", cache: "no-store" });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body?.detail ? String(body.detail) : t("الملف مرفوض", "File rejected"));
      setDone(body); setPw(""); setWord(""); setTimeout(() => { location.href = "/login"; }, 6000);
    } catch (e) { err(e); } finally { setBusy(false); setPw(""); setFileInput(""); }
  }
  if (done) return <Card title={t("تم الاسترجاع", "Restore done")}><div data-restore-done className="space-y-2 text-sm">
    <p>{t("رجعت البيانات من النسخة:", "Data was restored from:")} <span className="num font-bold" dir="ltr">{done.from}</span></p>
    <p className="text-mute">{t("واتحفظت نسخة أمان من الوضع اللي كان قبل الاسترجاع باسم:", "A safety copy of the state before the restore was saved as:")} <span className="num" dir="ltr">{done.safety_backup}</span></p>
    <p className="text-mute">{t("هيتم تسجيل خروجك خلال ثواني. ادخل تاني بنفس حساب المدير.", "You will be signed out in a few seconds. Sign in again with the same admin account.")}</p>
  </div></Card>;
  return <Card title={t("استرجاع نسخة احتياطية", "Restore a backup")}>
    <p className="text-sm text-mute">{t("بيرجع بيانات البرنامج زي ما كانت وقت النسخة دي. أي شغل اتعمل بعدها هيتمسح. البرنامج بيحفظ نسخة أمان من الوضع الحالي الأول، وبعدها بيسجل خروجك.", "Puts the data back to how it was at that backup. Anything done after it is erased. A safety copy of the current state is saved first, and you are signed out afterwards.")}</p>
    <div className="mt-3" data-restore-list>
      {rows.length === 0
        ? <p className="text-sm text-mute">{t("مفيش نسخ احتياطية تختار منها.", "No backups to choose from.")}</p>
        : <div className="max-h-60 space-y-1 overflow-auto pe-1">{rows.map((b) => <button key={b.name} type="button" data-restore-pick onClick={() => setPick(b.name)} className={"flex w-full flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl px-3 py-2 text-start text-sm " + (pick === b.name ? "bg-accent/15 ring-2 ring-accent" : "bg-panel2 hover:bg-panel2/70")}>
            <span className="num font-bold" dir="ltr">{fmtWhen(b.created_at)}</span>
            <span className="num text-xs text-mute" dir="ltr">{b.name}</span>
            <span className="num text-xs font-bold" dir="ltr">{fmtSize(b.bytes)}</span>
          </button>)}</div>}
    </div>
    <div className="mt-3 grid gap-3 sm:grid-cols-2">
      <Field label={t("كلمة سر حسابك", "Your account password")}><Input type="password" aria-label="restore-password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
      <Field label={t("اكتب الكلمة RESTORE بالإنجليزي للتأكيد", "Type RESTORE to confirm")}><Input dir="ltr" aria-label="restore-word" value={word} onChange={(e) => setWord(e.target.value)} placeholder="RESTORE" /></Field>
    </div>
    <div className="mt-3 flex flex-wrap gap-2">
      <Btn kind="danger" disabled={busy || !pick || !pw || word !== "RESTORE"} onClick={go}>{t("استرجع النسخة المختارة", "Restore the selected backup")}</Btn>
      <Btn kind="soft" disabled={busy || !pw || word !== "RESTORE"} onClick={() => document.getElementById("restore-file-input")?.click()}>{t("استيراد نسخة", "Import a backup file")}</Btn>
      <input id="restore-file-input" data-restore-file type="file" accept=".json,application/json" className="hidden" value={fileInput} onChange={(e) => { const f = e.target.files?.[0]; setFileInput(e.target.value); importFile(f); }} />
      {pick ? <Btn kind="ghost" onClick={() => { setPick(""); setPw(""); setWord(""); }}>{t("إلغاء", "Cancel")}</Btn> : null}
    </div>
    <p className="mt-2 text-xs text-mute">{t("لو مش متأكد من النسخة، اعمل نسخة جديدة الأول قبل الاسترجاع.", "If you are not sure about the backup, make a fresh one before restoring.")}</p>
    <p className="mt-1 text-xs text-mute">{t("«استيراد نسخة» بياخد ملف نسخة احتياطية من أي مكان على الجهاز (json) بعد كلمة السر وكتابة RESTORE.", "Import takes a .json backup file from anywhere on this device, after your password and the word RESTORE.")}</p>
  </Card>;
}

export default function Admin() {
  const { t, err, toast } = useApp();
  const users = useAsync<any[]>(() => api("users"), []);
  const roles = useAsync<any[]>(() => api("roles"), []);
  const perms = useAsync<any[]>(() => api("permissions"), []);
  const branches = useAsync<any[]>(() => api("organization/branches"), []);
  const brands = useAsync<any[]>(() => api("organization/brands"), []);
  const whs = useAsync<any[]>(() => api("organization/warehouses"), []);
  const backups = useAsync<any>(() => api("admin/backups"), []);
  const roleOpts: [string, string][] = (roles.data ?? []).map((r) => [String(r.id), r.name]);
  const userOpts: [string, string][] = (users.data ?? []).map((u) => [String(u.id), u.username]);
  const brandOpts: [string, string][] = (brands.data ?? []).map((b) => [String(b.id), b.name]);
  const branchOpts: [string, string][] = (branches.data ?? []).map((b) => [String(b.id), b.name]);
  const code = (p: string) => (p + Date.now().toString(36).toUpperCase().slice(-5)).toLowerCase();
  return (
    <Page title={t("الإدارة", "Administration")} sub={t("المستخدمون والأدوار والفروع والنسخ الاحتياطي وسجل التدقيق.", "Users, roles, branches, backup and audit log.")}>
      <Tabs tabs={[["u", t("المستخدمون", "Users")], ["r", t("الأدوار", "Roles")], ["o", t("الفروع والماركات والمخازن", "Branches, brands, warehouses")], ["a", t("سجل التدقيق", "Audit log")], ["b", t("النسخ الاحتياطي", "Backup")]]}>
        {(k) => k === "u" ? <div className="space-y-4"><NewUserCard onDone={users.reload} />
            {(branches.data ?? []).some((b: any) => !(b.brand_ids ?? []).length) && <div className="rounded-xl bg-panel2 p-3 text-xs font-bold text-bad">{t("فيه فرع من غير ماركات: الموظف اللي هتربطه بالفرع ده مش هيقدر يبيع أي صنف. اربط الماركة بالفرع من تاب «الفروع والماركات والمخازن» الأول.", "A branch has no brands: staff linked to it cannot sell anything. Link a brand to that branch under Branches, brands, warehouses first.")}</div>}
            <Card title={t("تعيين دور", "Assign role")}><Form button={t("تعيين", "Assign")} onDone={users.reload} fields={[{ k: "user_id", label: t("المستخدم", "User"), type: "select", options: userOpts, req: true }, { k: "role_id", label: t("الدور", "Role"), type: "select", options: roleOpts, req: true }, { k: "brand_id", label: t("ماركة (اختياري)", "Brand (optional)"), type: "select", options: brandOpts }, { k: "branch_id", label: t("فرع (اختياري)", "Branch (optional)"), type: "select", options: branchOpts }]} submit={(v) => api(`users/${v.user_id}/roles`, { method: "POST", body: { role_id: Number(v.role_id), brand_id: v.brand_id ? Number(v.brand_id) : null, branch_id: v.branch_id ? Number(v.branch_id) : null } })} /></Card>
            <Card title={t("تغيير كلمة مرور مستخدم", "Reset a user's password")}><Form button={t("تغيير", "Reset")} fields={[{ k: "user_id", label: t("المستخدم", "User"), type: "select", options: userOpts, req: true }, { k: "new_password", label: t("كلمة المرور الجديدة", "New password"), req: true }]} submit={(v) => api(`users/${v.user_id}/reset-password`, { method: "POST", body: { new_password: v.new_password } })} /></Card>
            <Auto data={(users.data ?? []).map((u) => ({ id: u.id, username: u.username, full_name: u.full_name, active: u.is_active, admin: u.is_superuser, roles: (u.role_assignments ?? []).length }))} /></div>
          : k === "r" ? <div className="space-y-4"><RoleForm onDone={roles.reload} />
            <Auto data={(roles.data ?? []).map((r) => ({ id: r.id, name: r.name, system: r.is_system, permissions: (r.permission_codes ?? []).length }))} /><details className="text-xs text-mute"><summary>{t("كل الصلاحيات المتاحة", "All permission codes")}</summary>{(perms.data ?? []).map((p) => p.code).join(" · ")}</details></div>
          : k === "o" ? <div className="space-y-4"><Card title={t("فرع جديد", "New branch")}><Form button={t("إضافة", "Add")} onDone={branches.reload} fields={[{ k: "name", label: t("الاسم", "Name"), req: true }, { k: "address", label: t("العنوان", "Address") }, { k: "phone", label: t("التليفون", "Phone") }]} submit={(v) => api("organization/branches", { method: "POST", body: { code: code("B"), ...v } })} /></Card>
            <Card title={t("ماركة جديدة", "New brand")}><Form button={t("إضافة", "Add")} onDone={brands.reload} fields={[{ k: "name", label: t("الاسم", "Name"), req: true }]} submit={(v) => api("organization/brands", { method: "POST", body: { code: code("M"), name: v.name } })} /></Card>
            <Card title={t("مخزن جديد", "New warehouse")}><Form button={t("إضافة", "Add")} onDone={whs.reload} fields={[{ k: "name", label: t("الاسم", "Name"), req: true }, { k: "branch_id", label: t("الفرع", "Branch"), type: "select", options: branchOpts }]} submit={(v) => api("organization/warehouses", { method: "POST", body: { code: code("W"), name: v.name, branch_id: v.branch_id ? Number(v.branch_id) : null, warehouse_type: "main" } }).then(() => toast(t("حدّث الصفحة لتظهر في القائمة", "Reload to see it in the top list")))} /></Card>
            <Card title={t("ماركات كل فرع", "Each branch's brands")}><div className="space-y-2">{(branches.data ?? []).map((b: any) => {
              const ids: number[] = b.brand_ids ?? [];
              return <div key={b.id} className="rounded-xl bg-panel2 p-3"><div className="mb-2 text-sm font-bold">{b.name}{ids.length === 0 && <span className="ms-2 text-xs text-bad">{t("مالوش ماركات — أي موظف عليه مش هيقدر يبيع", "No brands - its staff cannot sell")}</span>}</div>
                <div className="flex flex-wrap gap-2">{(brands.data ?? []).map((br: any) => { const on = ids.includes(br.id);
                  return <button key={br.id} onClick={async () => { const next = on ? ids.filter((x) => x !== br.id) : [...ids, br.id];
                    try { await api(`organization/branches/${b.id}`, { method: "PATCH", body: { brand_ids: next } }); toast(t("تم الحفظ", "Saved")); branches.reload(); } catch (e) { toast(friendly(e), "bad"); } }}
                    className={"rounded-lg px-3 py-1 text-xs font-bold " + (on ? "bg-accent text-accentink" : "bg-panel text-ink")}>{br.name}</button>; })}</div></div>; })}</div></Card>
            <Auto data={{ branches: branches.data ?? [], brands: brands.data ?? [], warehouses: whs.data ?? [] }} /></div>
          : k === "a" ? <Report title={t("سجل التدقيق", "Audit log")} path="audit-logs" query={{ limit: "100" }} />
          : <div className="space-y-4"><RestoreLatestCard /><BackupCard backups={backups} /><OffsiteCard /><RestoreCard backups={backups} /><CompanyResetCard /><ResetCard /></div>}
      </Tabs>
    </Page>);
}
