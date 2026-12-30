"use client";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Field, Input, useAsync } from "@/components/ui";

const MOD_AR: Record<string, string> = {
  dashboard: "الرئيسية", sales: "المبيعات", inventory: "المخزون", warehouses: "المخازن", products: "المنتجات",
  purchases: "المشتريات", suppliers: "الموردون", customers: "العملاء", accounting: "الحسابات", expenses: "المصروفات",
  assets: "الأصول", pnl: "الأرباح والخسائر", financial_statements: "القوائم المالية", cogs: "تكلفة الأصناف والهامش",
  hr: "الموارد البشرية", employees: "الموظفون", attendance: "الحضور والانصراف", payroll: "الرواتب", loans: "السلف",
  leave: "الأجازات", performance: "التقييم", users: "المستخدمون", roles: "الأدوار", reports: "التقارير",
  audit: "سجل التدقيق", settings: "الإعدادات", organization: "الفروع والماركات", wallets: "محافظ فودافون كاش",
  // مفاتيح أنواع النشاط: نفس الوحدات اللي في «إدارة الوحدات»
  clothing: "وحدة الملابس", cars: "وحدة السيارات", electronics: "وحدة الإلكترونيات", mobiles: "وحدة الموبايلات",
  appliances: "وحدة الأجهزة الكهربائية", homegoods: "وحدة الأدوات المنزلية", restaurants: "وحدة المطاعم",
  furniture: "وحدة الأثاث", pharmacy: "وحدة الصيدلية", phone: "صفحة الموبايل واللينك", modules: "إدارة الوحدات",
};
const ACT_AR: Record<string, string> = {
  view: "عرض", create: "إضافة", update: "تعديل", delete: "حذف", approve: "اعتماد", refund: "مرتجع",
  adjust: "تسوية", transfer: "تحويل", post: "ترحيل", close_period: "إغلاق الفترة", export: "تصدير", pay: "صرف",
};
const ORDER = ["dashboard", "sales", "customers", "products", "inventory", "warehouses", "purchases", "suppliers", "wallets",
  "accounting", "expenses", "cogs", "financial_statements", "pnl", "reports", "assets", "hr", "employees", "attendance",
  "payroll", "loans", "leave", "performance", "users", "roles", "organization", "settings", "audit",
  "clothing", "cars", "electronics", "mobiles", "appliances", "homegoods", "restaurants", "furniture", "pharmacy",
  "phone", "modules"];

type Perm = { code: string; module: string; action: string };

/** Roles in Arabic: a name, an optional description and tick boxes grouped by screen. */
export default function RoleForm({ onDone }: { onDone?: () => void }) {
  const { t, toast, err } = useApp();
  const perms = useAsync<Perm[]>(() => api("permissions"), []);
  const [name, setName] = useState(""); const [desc, setDesc] = useState("");
  const [on, setOn] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const groups = useMemo(() => {
    const by: Record<string, Perm[]> = {};
    for (const p of perms.data ?? []) (by[p.module] ??= []).push(p);
    return ORDER.filter((m) => by[m]).map((m) => [m, by[m]] as [string, Perm[]]);
  }, [perms.data]);
  const toggle = (code: string) => setOn((s) => { const n = new Set(s); n.has(code) ? n.delete(code) : n.add(code); return n; });
  const toggleAll = (list: Perm[]) => setOn((s) => { const n = new Set(s); const all = list.every((p) => n.has(p.code)); list.forEach((p) => (all ? n.delete(p.code) : n.add(p.code))); return n; });
  async function save() {
    if (!name.trim()) { toast(t("اكتب اسم الدور", "Enter the role name"), "bad"); return; }
    setBusy(true);
    try {
      await api("roles", { method: "POST", body: { code: ("r" + Date.now().toString(36) + Math.floor(Math.random() * 99)).toLowerCase(), name: name.trim(), description: desc.trim() || null, permission_codes: [...on] } });
      toast(t("تم حفظ الدور", "Role saved"), "ok"); setName(""); setDesc(""); setOn(new Set()); onDone?.();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  return <Card title={t("دور جديد", "New role")}>
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("اسم الدور", "Role name")}><Input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("مثال: كاشير", "e.g. Cashier")} aria-label="role-name" /></Field>
        <Field label={t("الوصف (اختياري)", "Description (optional)")}><Input value={desc} onChange={(e) => setDesc(e.target.value)} aria-label="role-desc" /></Field>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-bold text-mute">{t("الصلاحيات: علّم على اللي الدور ده مسموح له بيه", "Permissions: tick what this role may do")} <span className="num text-accent">({on.size})</span></div>
        {/* دور «كل حاجة»: زرار واحد بدل ما يعلّم كل وحدة لوحدها */}
        <div className="flex flex-wrap gap-1">
          {/* مفتاح واحد للأرقام المالية: بيشغّل/يقفل صلاحيات الأرقام كلها مع بعض.
              افتراضيًا مقفول لأدوار الموظفين — صاحب المعرض هو اللي بيفتحه للدور اللي يختاره. */}
          <button type="button" data-perm-money
            onClick={() => {
              const money = (perms.data ?? []).filter((p) => ["financial_statements", "pnl", "cogs"].includes(p.module)).map((p) => p.code);
              const allOn = money.every((c) => on.has(c));
              setOn((s) => { const n = new Set(s); money.forEach((c) => (allOn ? n.delete(c) : n.add(c))); return n; });
            }}
            className="rounded-full border border-warn/60 bg-warn/10 px-2.5 py-1 text-[11px] font-black text-warn">
            {t("يشوف الأرقام المالية", "Sees financial figures")}
          </button>
          <button type="button" data-perm-all
            onClick={() => setOn(new Set((perms.data ?? []).map((p) => p.code)))}
            className="rounded-full border border-accent/60 bg-accent/10 px-2.5 py-1 text-[11px] font-black text-accent">
            {t("كل الصلاحيات", "All permissions")}
          </button>
          <button type="button" data-perm-none onClick={() => setOn(new Set())}
            className="rounded-full border border-line px-2.5 py-1 text-[11px] font-black text-mute">
            {t("مسح الكل", "Clear")}
          </button>
        </div>
      </div>
      <div className="grid max-h-[26rem] gap-2 overflow-y-auto pe-1 sm:grid-cols-2" data-perm-groups>
        {groups.map(([m, list]) => <div key={m} className="rounded-xl border border-line bg-panel2 p-2">
          <button type="button" onClick={() => toggleAll(list)} className="mb-1 flex w-full items-center justify-between text-sm font-black" data-perm-module={m}>
            <span>{MOD_AR[m] ?? m}</span><span className="text-[11px] font-bold text-accent">{list.every((p) => on.has(p.code)) ? t("إلغاء الكل", "Clear") : t("الكل", "All")}</span></button>
          <div className="grid grid-cols-2 gap-1">
            {list.map((p) => <label key={p.code} className="flex items-center gap-1.5 rounded-lg px-1 py-0.5 text-xs font-semibold hover:bg-panel">
              <input type="checkbox" data-perm={p.code} checked={on.has(p.code)} onChange={() => toggle(p.code)} />
              <span>{ACT_AR[p.action] ?? p.action}</span></label>)}
          </div>
        </div>)}
      </div>
      <Btn disabled={busy} onClick={save} data-save-role>{busy ? "..." : t("حفظ الدور", "Save role")}</Btn>
    </div>
  </Card>;
}

/** A new user and the role (and branch) in one step. */
export function NewUserCard({ onDone }: { onDone?: () => void }) {
  const { t, toast, err } = useApp();
  const roles = useAsync<any[]>(() => api("roles"), []);
  const branches = useAsync<any[]>(() => api("organization/branches"), []);
  const [v, setV] = useState({ username: "", full_name: "", email: "", password: "", role_id: "", branch_id: "" });
  const [busy, setBusy] = useState(false);
  const set = (k: string, x: string) => setV((s) => ({ ...s, [k]: x }));
  async function save() {
    if (!v.username.trim() || !v.full_name.trim() || !v.email.trim() || v.password.length < 8) { toast(t("املأ الاسم واسم المستخدم والإيميل وكلمة مرور 8 حروف على الأقل", "Fill the name, username, email and a password of 8+ characters"), "bad"); return; }
    setBusy(true);
    try {
      const u = await api<any>("users", { method: "POST", body: { username: v.username.trim(), full_name: v.full_name.trim(), email: v.email.trim(), password: v.password } });
      if (v.role_id) await api(`users/${u.id}/roles`, { method: "POST", body: { role_id: Number(v.role_id), brand_id: null, branch_id: v.branch_id ? Number(v.branch_id) : null } });
      toast(t("تم إنشاء المستخدم وتعيين الدور", "User created and role assigned"), "ok");
      setV({ username: "", full_name: "", email: "", password: "", role_id: "", branch_id: "" }); onDone?.();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  return <Card title={t("مستخدم جديد (مع الدور في خطوة واحدة)", "New user (with the role, in one step)")}>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <Field label={t("اسم المستخدم", "Username")}><Input value={v.username} onChange={(e) => set("username", e.target.value)} aria-label="new-username" /></Field>
      <Field label={t("الاسم", "Full name")}><Input value={v.full_name} onChange={(e) => set("full_name", e.target.value)} aria-label="new-fullname" /></Field>
      <Field label="Email"><Input value={v.email} onChange={(e) => set("email", e.target.value)} aria-label="new-email" /></Field>
      <Field label={t("كلمة المرور (8+ حروف)", "Password (8+)")}><Input type="password" value={v.password} onChange={(e) => set("password", e.target.value)} aria-label="new-password" /></Field>
      <Field label={t("الدور", "Role")}><select value={v.role_id} onChange={(e) => set("role_id", e.target.value)} aria-label="new-role" className="w-full rounded-xl border border-line bg-bg px-3 py-2 text-sm font-bold">
        <option value="">{t("بدون دور الآن", "No role yet")}</option>{(roles.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></Field>
      <Field label={t("الفرع (اختياري)", "Branch (optional)")}><select value={v.branch_id} onChange={(e) => set("branch_id", e.target.value)} aria-label="new-branch" className="w-full rounded-xl border border-line bg-bg px-3 py-2 text-sm font-bold">
        <option value="">{t("كل الفروع", "All branches")}</option>{(branches.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
    </div>
    <div className="mt-3"><Btn disabled={busy} onClick={save} data-save-user>{busy ? "..." : t("إنشاء المستخدم", "Create user")}</Btn></div>
  </Card>;
}
