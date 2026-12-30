"use client";
import { useEffect, useState } from "react";
import { api, download } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { PRESETS } from "@/lib/theme";
import { DevCredit, loadBrand, setBrandCache, useBrand } from "@/components/Brand";
import { Btn, Card, Field, Input, Page, Table, Td, cx, useAsync } from "@/components/ui";
import { CompanyResetCard, OffsiteCard, RestoreLatestCard } from "@/components/BackupExtra";
import { BackgroundCard } from "@/components/BackgroundCard";
import { GlassCard } from "@/components/GlassCard";
import LanShareCard from "@/components/LanShareCard";

export default function Settings() {
  const { t, theme, setTheme, can, toast, err, company, me, reloadMe } = useApp();
  const [cur, setCur] = useState(""); const [nw, setNw] = useState("");
  const [cname, setCname] = useState(""); const [wname, setWname] = useState("");
  // Same rule as the till: storage is read after mount so the first client render matches the server.
  const [pl, setPl] = useState<"retail" | "wholesale">("retail");
  const [pc, setPc] = useState<boolean>(true);
  useEffect(() => { try {
    if (localStorage.getItem("mam_price_tier") === "wholesale") setPl("wholesale");
    if (localStorage.getItem("mam_print_cashier") === "0") setPc(false);
  } catch {} }, []);
  const brand = useBrand(); const [dev, setDev] = useState<string | null>(null);
  const users = useAsync<any[]>(() => (can("users.view") ? api("users") : Promise.resolve([])), [me?.id]);
  const whs = useAsync<any[]>(() => api("organization/warehouses"), []);
  const [u, setU] = useState({ username: "", full_name: "", password: "" });
  async function pw() {
    const r = await fetch("/api/session/change-password", { method: "POST", headers: { "Content-Type": "application/json", "x-mam-client": "web" }, body: JSON.stringify({ current_password: cur, new_password: nw }) });
    if (r.ok) { toast(t("تم تغيير كلمة المرور", "Password changed")); setCur(""); setNw(""); } else err(new Error((await r.json().catch(() => ({}))).detail || "error"));
  }
  return (
    <Page title={t("الإعدادات", "Settings")}>
      <div className="grid gap-4 lg:grid-cols-2">
          
        <Card title={t("قائمة الأسعار الافتراضية", "Default price list")}>
          <div className="flex gap-2">
            <button data-price-tier="retail" onClick={() => { localStorage.setItem("mam_price_tier", "retail"); setPl("retail"); toast(t("شاشة البيع هتبيع بالتجزئة", "Sales will use retail prices")); }} className={cx("rounded-lg px-4 py-2 text-sm font-black", pl === "retail" ? "bg-accent text-white" : "bg-panel2 text-ink")}>{t("تجزئة", "Retail")}</button>
            <button data-price-tier="wholesale" onClick={() => { localStorage.setItem("mam_price_tier", "wholesale"); setPl("wholesale"); toast(t("شاشة البيع هتبيع بالجملة", "Sales will use wholesale prices")); }} className={cx("rounded-lg px-4 py-2 text-sm font-black", pl === "wholesale" ? "bg-accent text-white" : "bg-panel2 text-ink")}>{t("جملة", "Wholesale")}</button>
          </div>
          <p className="mt-2 pb-0.5 text-xs leading-relaxed text-mute">{t("ده الافتراضي لأي فاتورة جديدة على هذا الجهاز، وتقدر تغيّره لكل سطر من شاشة البيع.", "This is the default for new invoices on this machine; each line can still be changed on the sales screen.")}</p>
        </Card>
        <Card title={t("اسم الكاشير على الفاتورة المطبوعة", "Cashier name on printed invoices")}>
          <div className="flex gap-2">
            <button data-print-cashier="1" onClick={() => { localStorage.setItem("mam_print_cashier", "1"); setPc(true); toast(t("اسم الكاشير هيطلع في الطباعة", "The cashier name will print")); }} className={cx("rounded-lg px-4 py-2 text-sm font-black", pc ? "bg-accent text-white" : "bg-panel2 text-ink")}>{t("يتطبع", "Print it")}</button>
            <button data-print-cashier="0" onClick={() => { localStorage.setItem("mam_print_cashier", "0"); setPc(false); toast(t("اسم الكاشير مش هيطلع في الطباعة", "The cashier name will not print")); }} className={cx("rounded-lg px-4 py-2 text-sm font-black", !pc ? "bg-accent text-white" : "bg-panel2 text-ink")}>{t("ميتطبعش", "Do not print")}</button>
          </div>
          <p className="mt-2 pb-0.5 text-xs leading-relaxed text-mute">{t("الافتراضي إن الاسم بيتطبع. الفاتورة نفسها بتسجل مين باعها في كل الأحوال.", "Default is to print it. The invoice always records who sold it either way.")}</p>
        </Card>
        <Card title={t("ألوان البرنامج", "Colours")}>
          <div className="mb-3 flex flex-wrap gap-2">{PRESETS.map((p) => <button key={p.name} onClick={() => setTheme(p.theme)} className="flex items-center gap-2 rounded-xl border border-line px-3 py-2 text-sm font-bold hover:border-accent"><span className="h-5 w-5 rounded-full border border-line" style={{ background: p.theme.bg }} /><span className="h-5 w-5 rounded-full" style={{ background: p.theme.accent }} />{p.name}</button>)}</div>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("لون الخلفية", "Background")}><input type="color" value={theme.bg} onChange={(e) => setTheme({ ...theme, bg: e.target.value })} className="h-11 w-full cursor-pointer rounded-xl border border-line bg-bg" /></Field>
            <Field label={t("لون التمييز", "Accent")}><input type="color" value={theme.accent} onChange={(e) => setTheme({ ...theme, accent: e.target.value })} className="h-11 w-full cursor-pointer rounded-xl border border-line bg-bg" /></Field></div>
          <p className="mt-2 pb-0.5 text-xs leading-relaxed text-mute">{t("الألوان تتحفظ على هذا الجهاز وتتغير فورًا.", "Colours are saved on this device and change instantly.")}</p>
        </Card>
        <HardwareCard />
        <div className="self-start"><LanShareCard /></div>
        <GlassCard />
        <BackgroundCard />
        <Card title={t("شكل الفاتورة", "Invoice design")}><p className="mb-3 text-sm text-mute">{t("اللوجو، وإيه اللي يظهر في الفاتورة، والنصوص الإضافية.", "Logo, what shows on the invoice, and extra texts.")}</p><a href="/settings/invoice" data-invoice-design-link className="inline-block rounded-xl bg-accent px-4 py-2 text-sm font-black text-white">{t("تعديل شكل الفاتورة", "Edit invoice design")}</a></Card>
        <Card title={t("عن البرنامج", "About")}>
          <div className="space-y-3"><div className="text-lg font-black">Mahal</div>
            {can("organization.update") ? <Field label={t("اسم المطوّر", "Developer name")}><div className="flex gap-2"><Input data-dev-input dir="ltr" value={dev ?? brand.developer} onChange={(e) => setDev(e.target.value)} /><Btn disabled={dev === null || !dev.trim()} onClick={async () => {
              try { const r = await api<any>("settings/about", { method: "PUT", body: { developer: dev } }); setBrandCache({ name: r.name, developer: r.developer }); await loadBrand(true); setDev(null); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); } }}>{t("حفظ", "Save")}</Btn></div></Field> : null}
            <DevCredit className="text-sm font-semibold text-mute" /></div></Card>
        <Card title={t("تغيير كلمة المرور", "Change password")}>
          <div className="space-y-3"><Field label={t("الحالية", "Current")}><Input type="password" value={cur} onChange={(e) => setCur(e.target.value)} dir="ltr" /></Field>
            <Field label={t("الجديدة", "New")}><Input type="password" value={nw} onChange={(e) => setNw(e.target.value)} dir="ltr" /></Field>
            <Btn disabled={!cur || nw.length < 8} onClick={pw}>{t("حفظ", "Save")}</Btn></div></Card>
        {can("organization.update") && <Card title={t("الشركة والمخازن", "Company & warehouses")}>
          <div className="space-y-3"><Field label={t("اسم الشركة", "Company name")}><div className="flex gap-2"><Input value={cname} placeholder={company?.name} onChange={(e) => setCname(e.target.value)} /><Btn disabled={!cname} onClick={async () => { try { await api("organization/company", { method: "PATCH", body: { name: cname, display_name: cname } }); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); } }}>{t("حفظ", "Save")}</Btn></div></Field>
            <div className="text-sm text-mute">{(whs.data ?? []).map((w) => w.name).join(" · ")}</div>
            <Field label={t("إضافة مخزن", "Add warehouse")}><div className="flex gap-2"><Input value={wname} onChange={(e) => setWname(e.target.value)} /><Btn disabled={!wname} onClick={async () => { try { await api("organization/warehouses", { method: "POST", body: { code: "W" + Date.now().toString(36).toUpperCase().slice(-5), name: wname, warehouse_type: "main" } }); setWname(""); whs.reload(); toast(t("تمت الإضافة، حدّث الصفحة لتظهر في القائمة", "Added, reload to see it in the list")); } catch (e) { err(e); } }}>{t("إضافة", "Add")}</Btn></div></Field></div></Card>}
        {can("organization.update") && <ListCard title={t("المقاسات", "Sizes")} hint={t("المقاسات اللي بتختار منها في المشتريات والمنتجات.", "The sizes you pick from in purchases and products.")} path="products/sizes" nameKey="name" />}
        {can("organization.update") && <ListCard title={t("تصنيفات المنتجات", "Product categories")} hint={t("التصنيفات اللي بتختار منها للصنف.", "The categories you can put an item in.")} path="products/categories" nameKey="name" />}
        {can("organization.update") && <ReasonsCard />}
        {can("organization.update") && <MethodsCard />}
        {can("users.create") && <Card title={t("المستخدمون", "Users")}>
          <Table head={[t("الاسم", "Name"), t("المستخدم", "Username")]}>{(users.data ?? []).map((x) => <tr key={x.id}><Td><div className="flex items-center gap-2"><span>{x.full_name}</span>{can("users.update") && <button data-rename={x.id} className="rounded-lg border border-line px-2 py-0.5 text-xs font-bold hover:border-accent" onClick={async () => { const v = window.prompt(t("الاسم الجديد", "New name"), x.full_name); if (v && v.trim() && v.trim() !== x.full_name) { try { await api(`users/${x.id}`, { method: "PATCH", body: { full_name: v.trim() } }); await users.reload?.(); await reloadMe?.(); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); } } }}>{t("تعديل", "Edit")}</button>}</div></Td><Td><span className="num">{x.username}</span></Td></tr>)}</Table>
          <div className="mt-3 grid gap-2 sm:grid-cols-3"><Input placeholder={t("الاسم", "Name")} value={u.full_name} onChange={(e) => setU({ ...u, full_name: e.target.value })} /><Input placeholder={t("اسم المستخدم", "Username")} dir="ltr" value={u.username} onChange={(e) => setU({ ...u, username: e.target.value })} /><Input type="password" placeholder={t("كلمة المرور (8+)", "Password (8+)")} dir="ltr" value={u.password} onChange={(e) => setU({ ...u, password: e.target.value })} /></div>
          <Btn className="mt-2" disabled={!u.username || !u.full_name || u.password.length < 8} onClick={async () => { try { await api("users", { method: "POST", body: { ...u, email: `${u.username}@local.invalid` } }); setU({ username: "", full_name: "", password: "" }); users.reload(); toast(t("تمت الإضافة (الصلاحيات من شاشة الأدوار لاحقًا)", "Added")); } catch (e) { err(e); } }}>{t("إضافة مستخدم", "Add user")}</Btn></Card>}
        {/* النسخ الاحتياطي في الإعدادات: شاشة النشاط ما بيعرضش «الإدارة»، فالمكان اللي بيوصله
            دايمًا هو الإعدادات. الكروت التلاتة (استرجاع آخر نسخة، نسخة بره الجهاز، تصفير شركة)
            موجودة كمان في تبويب النسخ الاحتياطي في شاشة الإدارة للنشاطات اللي بتعرضها. */}
        {(can("admin.backup") || me?.is_superuser) && <Card title={t("نسخة احتياطية", "Backup")}>
          <p className="mb-2 text-xs text-mute">{t("نسخة كاملة من بيانات المحل بضغطة واحدة. البرنامج بيعمل نسخة لوحده كمان كل يوم.", "A full copy of the shop's data in one click. The program also makes one on its own every day.")}</p>
          <Btn data-settings-backup-now onClick={async () => { try { await api("admin/backup", { method: "POST", body: {} }); toast(t("تم إنشاء نسخة احتياطية", "Backup created")); } catch (e) { err(e); } }}>{t("إنشاء نسخة الآن", "Back up now")}</Btn></Card>}
        {(can("admin.backup") || me?.is_superuser) && <RestoreLatestCard />}
        {(can("admin.backup") || me?.is_superuser) && <OffsiteCard />}
        {(can("admin.backup") || me?.is_superuser) && <CompanyResetCard />}
      </div>
    </Page>);
}

/** A list he owns: read it, rename a row, add a row. Used for sizes, categories and the
 *  adjustment reasons — the same shape as the brand and warehouse cards above. */
function ListCard({ title, hint, path, nameKey, reloadKey }: { title: string; hint: string; path: string; nameKey: string; reloadKey?: string }) {
  const { t, toast, err } = useApp();
  const list = useAsync<any[]>(() => api(path), []);
  const [nw, setNw] = useState("");
  async function add() {
    const name = nw.trim(); if (!name) return;
    try { await api(path, { method: "POST", body: { name } }); setNw(""); list.reload(); toast(t("تمت الإضافة", "Added")); } catch (e) { err(e); }
  }
  async function rename(row: any, v: string) {
    const name = v.trim(); if (!name || name === row[nameKey]) return;
    try { await api(`${path}/${row.id}`, { method: "PATCH", body: { name } }); list.reload(); toast(t("تم التعديل", "Updated")); } catch (e) { err(e); }
  }
  return <Card title={title}>
    <p className="mb-2 text-xs text-mute">{hint}</p>
    <div className="mb-2 flex flex-wrap gap-1.5">
      {(list.data ?? []).map((row) => <span key={row.id} className="flex items-center gap-1 rounded-xl border border-line bg-bg px-2 py-1 text-sm font-bold">
        <input defaultValue={row[nameKey]} aria-label={`${path}-${row.id}`} onBlur={(e) => rename(row, e.target.value)}
          className="num w-24 bg-transparent text-center font-bold outline-none focus:text-accent" />
      </span>)}
      {list.data && list.data.length === 0 && <span className="text-sm text-mute">{t("مفيش حاجة لسه", "Nothing yet")}</span>}
    </div>
    <div className="flex gap-2"><Input value={nw} onChange={(e) => setNw(e.target.value)} placeholder={t("اسم جديد", "New name")} /><Btn disabled={!nw.trim()} onClick={add}>{t("إضافة", "Add")}</Btn></div>
    {reloadKey && <p className="mt-1 text-[11px] text-mute">{reloadKey}</p>}
  </Card>;
}

/** Reasons list backed by the server list (app_settings), so he can extend it. */
function ReasonsCard() {
  const { t, toast, err } = useApp();
  const items = useAsync<string[]>(() => api("lists/adjust-reasons"), []);
  const [nw, setNw] = useState("");
  async function save(next: string[]) {
    try { await api("lists/adjust-reasons", { method: "PUT", body: { items: next } }); items.reload(); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); }
  }
  return <Card title={t("أسباب تسوية المخزن", "Stock adjustment reasons")}>
    <p className="mb-2 text-xs text-mute">{t("الأسباب اللي بتظهر في شاشة تسوية المخزن.", "The reasons offered on the stock adjustment screen.")}</p>
    <div className="mb-2 flex flex-wrap gap-1.5">{(items.data ?? []).map((r) => <span key={r} className="flex items-center gap-1 rounded-xl border border-line bg-bg px-2 py-1 text-sm font-bold">
      <input defaultValue={r} aria-label={`reason-${r}`} onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== r) save((items.data ?? []).map((x) => x === r ? v : x)); }} className="w-28 bg-transparent text-center font-bold outline-none focus:text-accent" />
      <button aria-label={`del-${r}`} onClick={() => save((items.data ?? []).filter((x) => x !== r))} className="text-bad">×</button></span>)}</div>
    <div className="flex gap-2"><Input value={nw} onChange={(e) => setNw(e.target.value)} placeholder={t("سبب جديد", "New reason")} /><Btn disabled={!nw.trim()} onClick={() => { const v = nw.trim(); if (v) { save([...(items.data ?? []), v]); setNw(""); } }}>{t("إضافة", "Add")}</Btn></div>
  </Card>;
}

/** Payment methods. Every new method gets its own account under "طرق الدفع" so its money never
 *  mixes with cash or with another method; he can point it at an account he already has instead. */
function MethodsCard() {
  const { t, toast, err } = useApp();
  const list = useAsync<any[]>(() => api("payment-methods"), []);
  const accts = useAsync<any[]>(() => api("accounts"), []);
  const [nw, setNw] = useState(""); const [acc, setAcc] = useState("");
  const cash = (accts.data ?? []).filter((a) => a.is_cash_like);
  async function add() {
    const name_ar = nw.trim(); if (!name_ar) return;
    try {
      await api("payment-methods", { method: "POST", body: acc ? { name_ar, account_id: Number(acc) } : { name_ar } });
      setNw(""); setAcc(""); list.reload(); accts.reload(); toast(t("تمت الإضافة، لها حسابها الخاص", "Added, with its own account"));
    } catch (e) { err(e); }
  }
  async function save(row: any, patch: any) {
    try { await api(`payment-methods/${row.id}`, { method: "PATCH", body: patch }); list.reload(); accts.reload(); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); }
  }
  return <Card title={t("طرق الدفع", "Payment methods")}>
    <p className="mb-2 text-xs text-mute">{t("كل طريقة جديدة تاخد حساب محاسبي خاص بيها في مجموعة «طرق الدفع»، أو اربطها بحساب عندك.", "Each new method gets its own account in «Payment methods», or link it to an account you already have.")}</p>
    <div className="mb-2 space-y-1.5">
      {(list.data ?? []).map((row) => <div key={row.id} className="flex items-center gap-2 rounded-xl border border-line bg-bg px-2 py-1">
        <input defaultValue={row.name_ar} data-method-name={row.code} aria-label={`method-${row.code}`} onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== row.name_ar) save(row, { name_ar: v }); }}
          className="min-w-0 flex-1 bg-transparent text-sm font-bold outline-none focus:text-accent" />
        <select data-method-account={row.code} value={row.account_id ?? ""} onChange={(e) => save(row, { account_id: Number(e.target.value) })}
          className="max-w-[9.5rem] shrink-0 rounded-lg border border-line bg-card px-1.5 py-1 text-[11px] font-bold">
          {cash.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.name_ar}</option>)}
        </select>
      </div>)}
      {list.data && list.data.length === 0 && <span className="text-sm text-mute">{t("مفيش حاجة لسه", "Nothing yet")}</span>}
    </div>
    <div className="flex items-center gap-2">
      <Input data-method-new className="min-w-0 flex-1" value={nw} onChange={(e) => setNw(e.target.value)} placeholder={t("طريقة دفع جديدة", "New payment method")} />
      <select data-method-new-account value={acc} onChange={(e) => setAcc(e.target.value)} className="max-w-[9rem] shrink-0 rounded-xl border border-line bg-bg px-2 py-2.5 text-[11px] font-bold">
        <option value="">{t("حساب جديد", "New account")}</option>
        {cash.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.name_ar}</option>)}
      </select>
      <Btn data-method-add className="shrink-0" disabled={!nw.trim()} onClick={add}>{t("إضافة", "Add")}</Btn>
    </div>
  </Card>;
}

/* تسريع كارت الشاشة: مقفول افتراضيًا لأن كروت كتير بتطلع أخطاء GLES3 والشاشة بترعش.
   المفتاح بيتكتب في ملف على الجهاز، والشِل بيقراه قبل ما يفتح النافذة — يعني محتاج يقفل البرنامج ويفتحه. */
function HardwareCard() {
  const { t, toast, err } = useApp();
  const hw = useAsync<any>(() => api("desktop/hardware").catch(() => null), []);
  const [busy, setBusy] = useState(false);
  const on = !!hw.data?.hardware_acceleration;
  async function set(v: boolean) {
    setBusy(true);
    try {
      const r = await api<any>("desktop/hardware", { method: "PUT", body: { hardware_acceleration: v } });
      if (!r?.available) { toast(t("الإعداد ده للنسخة المثبتة على الجهاز بس", "This setting applies to the installed app only")); return; }
      toast(t("اتحفظ — اقفل البرنامج وافتحه عشان يسري", "Saved - close and reopen the app to apply"), "ok");
      hw.reload();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  if (!hw.data?.available) return null;
  return (
    <Card title={t("سرعة الرسم على الجهاز", "Graphics on this device")}>
      <div className="flex gap-2">
        <button data-hw="off" disabled={busy} onClick={() => set(false)} className={cx("rounded-lg px-4 py-2 text-sm font-black", !on ? "bg-accent text-white" : "bg-panel2 text-ink")}>{t("مقفول (الأنسب)", "Off (recommended)")}</button>
        <button data-hw="on" disabled={busy} onClick={() => set(true)} className={cx("rounded-lg px-4 py-2 text-sm font-black", on ? "bg-accent text-white" : "bg-panel2 text-ink")}>{t("مفتوح", "On")}</button>
      </div>
      <p className="mt-2 pb-0.5 text-xs leading-relaxed text-mute">{t("تسريع كارت الشاشة مقفول افتراضيًا: ده بيمنع أخطاء GLES3 والرعشة في الشاشات على الأجهزة اللي كارت الشاشة فيها ضعيف. لو جهازك سريع وعايز تشغّله، افتحه — وبيسري بعد ما تقفل البرنامج وتفتحه.", "Hardware acceleration is off by default: that stops GLES3 errors and screen flicker on machines with weak graphics. Turn it on if your machine handles it; it applies after you close and reopen the app.")}</p>
    </Card>
  );
}
