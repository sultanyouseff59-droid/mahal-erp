"use client";
import { api, download } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { today } from "@/lib/format";
import { Page, useAsync, Btn } from "@/components/ui";
import { Auto, Form, Report, Tabs } from "@/components/Auto";

export default function HrOps() {
  const { t, err, toast } = useApp();
  const emps = useAsync<any[]>(() => api("employees"), []);
  const eo: [string, string][] = (emps.data ?? []).map((e) => [String(e.id), e.full_name]);
  const month = new Date().toISOString().slice(0, 7);
  const att = useAsync<any[]>(() => api("attendance", { query: { limit: 100 } }), []);
  const leave = useAsync<any[]>(() => api("leave"), []);
  const pay = useAsync<any[]>(() => api("payroll"), []);
  const perf = useAsync<any[]>(() => api("hr/performance"), []);
  const statusOpts: [string, string][] = [["present", t("حاضر", "Present")], ["absent", t("غائب", "Absent")], ["late", t("متأخر", "Late")], ["leave", t("إجازة", "Leave")]];
  return (
    <Page title={t("الحضور والإجازات والمرتبات", "Attendance, leave & payroll")} sub={t("متابعة الموظفين.", "Staff follow-up.")}>
      <Tabs tabs={[["emp", t("تعديل موظف", "Edit employee")], ["att", t("الحضور", "Attendance")], ["leave", t("الإجازات", "Leave")], ["pay", t("المرتبات", "Payroll")], ["perf", t("التقييم", "Performance")], ["rep", t("تقارير", "Reports")]]}>
        {(k) => k === "emp" ? <div className="space-y-4"><p className="text-sm text-mute">{t("اختار الموظف واكتب بس اللي عايز تغيره.", "Pick an employee and fill only what you want to change.")}</p><Form button={t("حفظ", "Save")} onDone={emps.reload} fields={[{ k: "id", label: t("الموظف", "Employee"), type: "select", options: eo, req: true }, { k: "full_name", label: t("الاسم", "Name") }, { k: "phone", label: t("التليفون", "Phone") }, { k: "job_title", label: t("الوظيفة", "Job title") }, { k: "department", label: t("القسم", "Department") }, { k: "base_salary", label: t("المرتب الأساسي", "Base salary"), type: "number" }, { k: "is_active", label: t("نشط؟ (لإيقاف الموظف اكتب false)", "Active? type false to deactivate"), type: "select", options: [["true", t("نشط", "Active")], ["false", t("موقوف", "Inactive")]] }]} submit={(v) => { const { id, is_active, ...rest } = v; return api(`employees/${id}`, { method: "PATCH", body: { ...rest, ...(is_active ? { is_active: is_active === "true" } : {}) } }); }} /><Auto data={emps.data} /></div>
          : k === "att" ? <div className="space-y-4"><Form button={t("سجّل", "Record")} onDone={att.reload} fields={[{ k: "employee_id", label: t("الموظف", "Employee"), type: "select", options: eo, req: true }, { k: "day", label: t("اليوم", "Day"), type: "date", req: true, def: today() }, { k: "status", label: t("الحالة", "Status"), type: "select", options: statusOpts, req: true, def: "present" }, { k: "check_in", label: t("وقت الحضور (HH:MM)", "Check-in (HH:MM)") }, { k: "note", label: t("ملاحظة", "Note") }]} submit={(v) => api("attendance", { method: "POST", body: { ...v, employee_id: Number(v.employee_id) } })} /><Auto data={att.data} /></div>
          : k === "leave" ? <div className="space-y-4"><Form button={t("طلب إجازة", "Request leave")} onDone={leave.reload} fields={[{ k: "employee_id", label: t("الموظف", "Employee"), type: "select", options: eo, req: true }, { k: "from_date", label: t("من", "From"), type: "date", req: true }, { k: "to_date", label: t("إلى", "To"), type: "date", req: true }, { k: "kind", label: t("النوع", "Kind") }, { k: "note", label: t("ملاحظة", "Note") }]} submit={(v) => api("leave", { method: "POST", body: { ...v, employee_id: Number(v.employee_id) } })} />
            {(leave.data ?? []).filter((l) => l.status === "pending").map((l) => <div key={l.id} className="flex items-center gap-2 rounded-xl bg-panel2 p-3 text-sm"><span>#{l.id} {l.from_date} → {l.to_date}</span><Btn size="sm" onClick={async () => { try { await api(`leave/${l.id}/decision`, { method: "POST", query: { approve: "true" } }); leave.reload(); } catch (e) { err(e); } }}>{t("موافقة", "Approve")}</Btn><Btn size="sm" kind="danger" onClick={async () => { try { await api(`leave/${l.id}/decision`, { method: "POST", query: { approve: "false" } }); leave.reload(); } catch (e) { err(e); } }}>{t("رفض", "Reject")}</Btn></div>)}
            <Auto data={leave.data} /></div>
          : k === "pay" ? <div className="space-y-4"><Form button={t("احسب المرتب", "Generate payroll")} onDone={pay.reload} fields={[{ k: "employee_id", label: t("الموظف", "Employee"), type: "select", options: eo, req: true }, { k: "month", label: t("الشهر", "Month"), type: "month", req: true, def: month }, { k: "bonus", label: t("مكافأة", "Bonus"), type: "number" }, { k: "deduction", label: t("خصم", "Deduction"), type: "number" }, { k: "advance_deduction", label: t("خصم سلفة", "Advance deduction"), type: "number" }]} submit={(v) => api("payroll/generate", { method: "POST", body: { ...v, employee_id: Number(v.employee_id) } })} />
            <div className="flex flex-wrap gap-2">{(pay.data ?? []).filter((p) => p.status !== "paid").map((p) => <Btn key={p.id} size="sm" kind="soft" onClick={async () => { try { await api(`payroll/${p.id}/pay`, { method: "POST", query: { method_code: "cash" } }); toast(t("تم صرف المرتب نقدا", "Paid in cash")); pay.reload(); } catch (e) { err(e); } }}>{t("صرف نقدي", "Pay cash")} #{p.id}</Btn>)}<Btn size="sm" kind="ghost" onClick={() => download("hr/exports/payroll.xlsx", "payroll.xlsx", { month }).catch(err)}>Excel</Btn></div>
            <Auto data={pay.data} /></div>
          : k === "perf" ? <div className="space-y-4"><Form button={t("سجّل تقييم", "Save review")} onDone={perf.reload} fields={[{ k: "employee_id", label: t("الموظف", "Employee"), type: "select", options: eo, req: true }, { k: "period", label: t("الفترة", "Period"), type: "month", req: true, def: month }, { k: "rating", label: t("التقييم (1-5)", "Rating (1-5)"), type: "number", req: true }, { k: "notes", label: t("ملاحظات", "Notes") }]} submit={(v) => api("hr/performance", { method: "POST", body: { ...v, employee_id: Number(v.employee_id), rating: Number(v.rating) } })} /><Auto data={perf.data} /></div>
          : <div className="space-y-4"><Report title={t("الحضور الشهري", "Monthly attendance")} path="hr/reports/attendance" query={{ month }} /><Report title={t("حسب القسم", "By department")} path="hr/reports/by-department" query={{ month }} /><Report title={t("رصيد الإجازات", "Leave balance")} path="hr/reports/leave-balance" query={{ year: month.slice(0, 4) }} /></div>}
      </Tabs>
    </Page>);
}
