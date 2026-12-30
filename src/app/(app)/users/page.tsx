"use client";
/* المستخدمون والصلاحيات: كل موظف بحسابه، وكل دور بصلاحياته.
   الشاشة دي مكانها في القايمة مباشرة (مش مدفونة في «الإدارة») لأن دي أول حاجة المعرض بيعملها
   لما يبقى فيه أكتر من جهاز: كل واحد يدخل بحسابه، وصاحب المعرض يحدد كل واحد يشوف إيه. */
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Field, Input, Modal, Page, useAsync } from "@/components/ui";
import RoleForm from "@/components/RoleForm";

type Role = { id: number; code: string; name: string; description: string | null; permission_codes?: string[] };
type User = { id: number; username: string; email: string; full_name: string; is_active: boolean;
  is_superuser: boolean; roles?: { role_id: number; name?: string }[];
  role_assignments?: { id: number; role_id: number; role?: { name?: string } }[] };

export default function UsersPage() {
  const { t, toast, err, can } = useApp();
  const users = useAsync<User[]>(() => api("users"), []);
  const roles = useAsync<Role[]>(() => api("roles"), []);
  const [add, setAdd] = useState(false);
  const [pw, setPw] = useState<User | null>(null);
  const [newPw, setNewPw] = useState("");
  const [busy, setBusy] = useState(0);
  const [f, setF] = useState({ full_name: "", username: "", email: "", password: "", role_id: "", superuser: false });

  const roleName = (u: User) => {
    const list = (u.roles ?? u.role_assignments ?? []).map((r: any) =>
      r.name || r.role?.name || roles.data?.find((x) => x.id === (r.role_id ?? r.id))?.name || "");
    return list.filter(Boolean).join("، ") || (u.is_superuser ? t("مدير عام", "Superuser") : "—");
  };

  async function create() {
    if (!f.full_name.trim() || !f.username.trim() || !f.email.trim() || f.password.length < 6) {
      toast(t("كمّل الاسم واسم المستخدم والإيميل وكلمة سر 6 حروف على الأقل", "Fill name, username, email and a password of 6+ characters"), "bad");
      return;
    }
    setBusy(1);
    try {
      await api("users", { method: "POST", body: {
        full_name: f.full_name.trim(), username: f.username.trim().toLowerCase(), email: f.email.trim().toLowerCase(),
        password: f.password, is_superuser: f.superuser,
        role_ids: f.role_id ? [Number(f.role_id)] : [] } });
      toast(t("اتضاف المستخدم", "User added"), "ok");
      setAdd(false); setF({ full_name: "", username: "", email: "", password: "", role_id: "", superuser: false });
      users.reload();
    } catch (e) { err(new Error(String((e as Error)?.message || e))); } finally { setBusy(0); }
  }

  async function toggleActive(u: User) {
    setBusy(u.id);
    try {
      await api(`users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } });
      toast(u.is_active ? t("اتوقف الحساب", "Account stopped") : t("اتفعّل الحساب", "Account enabled"), "ok");
      users.reload();
    } catch (e) { err(new Error(String((e as Error)?.message || e))); } finally { setBusy(0); }
  }

  async function resetPw() {
    if (!pw || newPw.length < 6) { toast(t("كلمة السر 6 حروف على الأقل", "Password needs 6+ characters"), "bad"); return; }
    setBusy(pw.id);
    try {
      await api(`users/${pw.id}/reset-password`, { method: "POST", body: { new_password: newPw } });
      toast(t("اتغيرت كلمة السر", "Password changed"), "ok");
      setPw(null); setNewPw("");
    } catch (e) { err(new Error(String((e as Error)?.message || e))); } finally { setBusy(0); }
  }

  if (!can("users.view")) {
    return <Card title={t("المستخدمون والصلاحيات", "Users & permissions")}>
      <div className="text-sm font-bold text-bad" data-users-denied>{t("الشاشة دي للمدير بس.", "This screen is for the manager only.")}</div>
    </Card>;
  }

  return <Page title={t("المستخدمون والصلاحيات", "Users & permissions")}
    sub={t("كل موظف بحسابه، وكل دور بتشوف إيه وبتعمل إيه.", "One account per employee; each role decides what it sees and does.")}
    action={<Btn data-user-add onClick={() => setAdd(true)}>{t("+ مستخدم جديد", "+ New user")}</Btn>}>
    <Card title={t("المستخدمون", "Users")}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-users-table>
          <thead><tr className="text-[11.5px] font-black text-mute">
            <th className="px-2 py-2 text-start">{t("الاسم", "Name")}</th>
            <th className="px-2 py-2 text-center">{t("اسم الدخول", "Username")}</th>
            <th className="px-2 py-2 text-center">{t("الدور", "Role")}</th>
            <th className="px-2 py-2 text-center">{t("الحالة", "Status")}</th>
            <th className="px-2 py-2 text-center">{t("إجراءات", "Actions")}</th>
          </tr></thead>
          <tbody>
            {(users.data ?? []).map((u) => (
              <tr key={u.id} className="border-t border-line/60" data-user-row={u.id}>
                <td className="px-2 py-2 font-bold">{u.full_name}</td>
                <td className="num px-2 py-2 text-center" dir="ltr">{u.username}</td>
                <td className="px-2 py-2 text-center text-[12px] font-bold">{roleName(u)}</td>
                <td className="px-2 py-2 text-center">
                  <span className={"rounded-full px-2 py-0.5 text-[11px] font-black " + (u.is_active ? "bg-good/15 text-good" : "bg-bad/15 text-bad")}>
                    {u.is_active ? t("شغال", "Active") : t("موقوف", "Stopped")}
                  </span>
                </td>
                <td className="px-2 py-2">
                  <div className="flex justify-center gap-1">
                    <Btn size="sm" kind="ghost" data-user-reset={u.id} onClick={() => { setPw(u); setNewPw(""); }}>{t("كلمة سر", "Password")}</Btn>
                    <Btn size="sm" kind={u.is_active ? "danger" : "soft"} disabled={busy === u.id} data-user-toggle={u.id} onClick={() => toggleActive(u)}>
                      {u.is_active ? t("إيقاف", "Stop") : t("تفعيل", "Enable")}
                    </Btn>
                  </div>
                </td>
              </tr>
            ))}
            {(users.data ?? []).length === 0 && (
              <tr><td colSpan={5} className="px-2 py-6 text-center text-[12px] font-bold text-mute">{t("مفيش مستخدمين لسه", "No users yet")}</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </Card>

    <div className="mt-3">
      <RoleForm onDone={() => roles.reload()} />
    </div>

    <Card title={t("الأدوار الموجودة", "Existing roles")} className="mt-3">
      <div className="flex flex-wrap gap-1.5" data-roles-list>
        {(roles.data ?? []).map((r) => (
          <span key={r.id} className="rounded-full border border-line px-2.5 py-1 text-[11.5px] font-bold">
            {r.name} <span className="num text-mute">({(r.permission_codes ?? []).length})</span>
          </span>
        ))}
        {(roles.data ?? []).length === 0 && <span className="text-[12px] font-bold text-mute">{t("مفيش أدوار لسه — اعمل دور من فوق.", "No roles yet — create one above.")}</span>}
      </div>
    </Card>

    <Modal open={add} onClose={() => setAdd(false)} title={t("مستخدم جديد", "New user")}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("الاسم", "Name")}><Input data-user-name value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
        <Field label={t("اسم الدخول", "Username")}><Input data-user-username value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
        <Field label={t("الإيميل", "Email")}><Input data-user-email dir="ltr" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label={t("كلمة السر", "Password")}><Input data-user-password type="password" dir="ltr" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
        <Field label={t("الدور", "Role")}>
          <select data-user-role className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-sm" value={f.role_id} onChange={(e) => setF({ ...f, role_id: e.target.value })}>
            <option value="">{t("من غير دور", "No role")}</option>
            {(roles.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </Field>
        <Field label={t("مدير عام (كل الصلاحيات)", "Superuser (everything)")}>
          <label className="flex h-[42px] items-center gap-2 text-sm font-bold">
            <input type="checkbox" data-user-super checked={f.superuser} onChange={(e) => setF({ ...f, superuser: e.target.checked })} />
            {t("يدخل على كل حاجة", "Full access")}
          </label>
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Btn kind="ghost" onClick={() => setAdd(false)}>{t("إلغاء", "Cancel")}</Btn>
        <Btn data-user-save disabled={busy === 1} onClick={create}>{t("احفظ", "Save")}</Btn>
      </div>
    </Modal>

    <Modal open={!!pw} onClose={() => setPw(null)} title={t("كلمة سر جديدة", "New password")}>
      <div className="text-sm font-bold">{pw?.full_name} <span className="num text-mute" dir="ltr">({pw?.username})</span></div>
      <Field label={t("كلمة السر الجديدة", "New password")} className="mt-2">
        <Input data-user-newpw dir="ltr" type="text" value={newPw} onChange={(e) => setNewPw(e.target.value)} />
      </Field>
      <div className="mt-4 flex justify-end gap-2">
        <Btn kind="ghost" onClick={() => setPw(null)}>{t("إلغاء", "Cancel")}</Btn>
        <Btn data-user-reset-save disabled={busy === pw?.id} onClick={resetPw}>{t("احفظ", "Save")}</Btn>
      </div>
    </Modal>
  </Page>;
}
