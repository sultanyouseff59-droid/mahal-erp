"use client";
// أدوات المعرض اللي مش شاشة لوحدها: طباعة تقرير ربح كل عربية، سجل حركة العربيات،
// وتثبيت فوايد الشهر. كانت في «أدوات المعرض» القديمة، وبقت أزرار في تقرير المعرض.
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money } from "@/lib/format";
import { Btn, Field, Input, Modal, Table, Td } from "@/components/ui";

export default function CarsAdminActions() {
  const { t, toast, err } = useApp();
  const [auditOpen, setAuditOpen] = useState(false);
  const [auditRows, setAuditRows] = useState<any[]>([]);
  const [intRec, setIntRec] = useState<any>(null);
  const [intBusy, setIntBusy] = useState(false);

  async function openAudit() {
    setAuditOpen(true);
    try { const r = await api<any[]>("cars/audit", { query: { limit: 100 } }); setAuditRows(Array.isArray(r) ? r : []); }
    catch (e) { err(new Error(friendly(e))); }
  }

  async function previewInterest() {
    if (!intRec) return;
    setIntBusy(true);
    try {
      const r = await api<any>("cars/interest/recognise", { method: "POST", body: { year: intRec.year, month: intRec.month, confirm: false } });
      setIntRec({ ...intRec, rows: r.rows ?? [], total: r.total ?? 0, previewed: true });
    } catch (e) { err(new Error(friendly(e))); } finally { setIntBusy(false); }
  }

  async function postInterest() {
    if (!intRec) return;
    setIntBusy(true);
    try {
      const r = await api<any>("cars/interest/recognise", { method: "POST", body: { year: intRec.year, month: intRec.month, confirm: true } });
      setIntRec(null);
      toast(t(`اتثبتت فوايد الشهر: ${(r.entries ?? []).length} قيد`, `Posted ${(r.entries ?? []).length} interest entries`), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setIntBusy(false); }
  }

  return (<>
    <button type="button" data-cars-profit onClick={() => window.open("/print/cars-profit", "_blank")}
      className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
      {t("تقرير ربح كل عربية", "Profit report")}</button>
    <button type="button" data-cars-audit onClick={openAudit}
      className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
      {t("سجل حركة العربيات", "Car activity log")}</button>
    <button type="button" data-cars-interest
      onClick={() => setIntRec({ year: new Date().getFullYear(), month: new Date().getMonth() + 1, rows: [], total: 0, previewed: false })}
      className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
      {t("تثبيت فوايد الشهر", "Recognise monthly interest")}</button>

    <Modal open={auditOpen} onClose={() => setAuditOpen(false)} title={t("سجل حركة العربيات", "Car activity log")} wide>
      <div className="space-y-3" data-car-audit>
        {auditRows.length === 0
          ? <div className="text-[12.5px] font-bold text-mute">{t("مفيش حركات مسجلة لسه.", "No activity recorded yet.")}</div>
          : <Table head={[t("الوقت", "When"), t("مين", "Who"), t("الحركة", "Action"), t("التفاصيل", "Details")]}>
              {auditRows.map((r) => (
                <tr key={r.id}>
                  <Td className="num"><span dir="ltr">{(r.when || "").slice(0, 16).replace("T", " ")}</span></Td>
                  <Td>{r.who || "—"}</Td>
                  <Td>{({ update: t("تعديل بيانات", "Details changed"), reserve: t("حجز", "Reserved"), release: t("إلغاء حجز", "Reservation released"),
                          expense: t("مصروف", "Expense"), expense_cancel: t("إلغاء مصروف", "Expense cancelled"),
                          document: t("مستند", "Document"), document_cancel: t("إلغاء مستند", "Document removed"),
                          stocktake_open: t("فتح جرد", "Count opened"), stocktake_close: t("إغلاق جرد", "Count closed"),
                          contract: t("عقد بيع", "Sales contract"), interest_recognised: t("تثبيت فوايد", "Interest posted") } as Record<string, string>)[r.action] ?? r.action}</Td>
                  <Td className="text-[11.5px] text-mute">{r.after ? Object.entries(r.after).map(([k, v]) => `${k}: ${v}`).join(" · ").slice(0, 90) : (r.before ? Object.entries(r.before).map(([k, v]) => `${k}: ${v}`).join(" · ").slice(0, 90) : "—")}</Td>
                </tr>))}
            </Table>}
        <div className="flex justify-end"><Btn kind="ghost" onClick={() => setAuditOpen(false)}>{t("إغلاق", "Close")}</Btn></div>
      </div>
    </Modal>

    <Modal open={!!intRec} onClose={() => setIntRec(null)} title={t("تثبيت فوايد الشهر", "Recognise monthly interest")} wide>
      {intRec && <div className="space-y-3" data-interest-modal>
        <div className="text-[12.5px] font-bold">
          {t("فوايد الأقساط اللي استحقت في الشهر ده ولسه ما اتحصلتش بتتنقل من «فوايد غير مكتسبة» لإيراد فوايد. معاينة الأول، وبعدين تثبيت.",
             "Interest on installments due this month and not yet collected moves from unearned interest to interest income. Preview first, then post.")}
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <Field label={t("السنة", "Year")}><Input data-int-year value={intRec.year} onChange={(e) => setIntRec({ ...intRec, year: Number(e.target.value || 0), previewed: false })} className="w-[110px]" /></Field>
          <Field label={t("الشهر", "Month")}><Input data-int-month value={intRec.month} onChange={(e) => setIntRec({ ...intRec, month: Number(e.target.value || 0), previewed: false })} className="w-[90px]" /></Field>
          <Btn kind="soft" data-int-preview onClick={previewInterest}>{t("معاينة", "Preview")}</Btn>
        </div>
        {intRec.previewed && ((intRec.rows ?? []).length === 0
          ? <div className="text-[12.5px] font-black text-ok">{t("مفيش فوايد مستحقة في الشهر ده.", "No interest is due this month.")}</div>
          : <Table head={[t("العميل", "Customer"), t("الأقساط", "Installments"), t("الفايدة", "Interest")]}>
              {(intRec.rows ?? []).map((r: any) => (
                <tr key={r.plan_id}><Td>{r.customer_name}</Td><Td className="num">{r.parts}</Td>
                  <Td className="num">{r.already ? t("اتثبتت قبل كده", "already posted") : money(r.amount)}</Td></tr>))}
            </Table>)}
        <div className="text-[13px] font-black" data-int-total>
          {t("الإجمالي", "Total")}: <span className="num">{money(intRec.total ?? 0)}</span>
        </div>
        <div className="flex justify-end gap-2">
          <Btn kind="ghost" onClick={() => setIntRec(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn data-int-confirm disabled={!intRec.previewed || intBusy} onClick={postInterest}>{t("ثبّت وارحّل", "Post")}</Btn>
        </div>
      </div>}
    </Modal>
  </>);
}
