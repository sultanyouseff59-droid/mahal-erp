"use client";
import { useState } from "react";
import { api, download } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, money, n } from "@/lib/format";
import { Btn, Card, Input, Page, Table, Td, useAsync } from "@/components/ui";

export default function HR() {
  const { t, can, toast, err } = useApp();
  const list = useAsync<any[]>(() => api("employees"), []);
  const [f, setF] = useState({ full_name: "", job_title: "", phone: "", base_salary: "" });
  async function add() { try { await api("employees", { method: "POST", body: { full_name: f.full_name.trim(), job_title: f.job_title || null, phone: f.phone || null, base_salary: n(f.base_salary).toFixed(2) } }); setF({ full_name: "", job_title: "", phone: "", base_salary: "" }); list.reload(); toast(t("تمت الإضافة", "Added")); } catch (e) { err(e); } }
  return (
    <Page title={t("الموارد البشرية", "HR")} sub={t("الموظفون وملف Excel. الحضور والرواتب والإجازات في تحديث قادم.", "Employees and Excel export. Attendance, payroll and leave come in a later update.")}
      action={<Btn kind="ghost" onClick={() => download("hr/exports/employees.xlsx", "employees.xlsx").catch(err)}>{t("تصدير Excel", "Export Excel")}</Btn>}>
      {can("employees.create") && <Card className="mb-4"><div className="grid gap-2 sm:grid-cols-5"><Input className="sm:col-span-2" placeholder={t("الاسم", "Name")} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /><Input placeholder={t("الوظيفة", "Job title")} value={f.job_title} onChange={(e) => setF({ ...f, job_title: e.target.value })} /><Input placeholder={t("الموبايل", "Phone")} dir="ltr" value={f.phone} onChange={(e) => setF({ ...f, phone: latinDigits(e.target.value) })} /><Input placeholder={t("الراتب", "Salary")} dir="ltr" inputMode="decimal" value={f.base_salary} onChange={(e) => setF({ ...f, base_salary: latinDigits(e.target.value) })} /></div><Btn className="mt-2" disabled={!f.full_name.trim()} onClick={add}>＋ {t("إضافة موظف", "Add employee")}</Btn></Card>}
      <Table head={[t("الكود", "Code"), t("الاسم", "Name"), t("الوظيفة", "Job"), t("الراتب", "Salary")]}>{(list.data ?? []).map((e) => <tr key={e.id}><Td><span className="num">{e.code}</span></Td><Td className="font-bold">{e.full_name}</Td><Td>{e.job_title}</Td><Td>{e.base_salary != null ? <span className="num">{money(e.base_salary)}</span> : ""}</Td></tr>)}</Table>
    </Page>);
}
