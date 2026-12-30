"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { dt, latinDigits, money, n, num } from "@/lib/format";
import { DocActions } from "@/components/Correct";
import { Badge, Btn, Empty, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

// اسم المستخدم عربي واحد في كل الشاشات — الترجمة في lib/names عشان اليومية والفواتير والطباعة تقول نفس الاسم
import { personAr } from "@/lib/names";

export default function Invoices() {
  const { t, toast, err, warehouseId } = useApp();
  const [q, setQ] = useState("");
  // 200 صف مرة واحدة = ~3,800 عنصر في الصفحة ووقت رسم طويل. بنبدأ بـ60 و«عرض المزيد» بيزوّد 60.
  const [limit, setLimit] = useState(60);
  // تعديل طريقة/مبلغ الدفع بعد الحفظ: قيد تصحيح بالفرق، مش عكس الفاتورة
  const [payFor, setPayFor] = useState<any>(null);
  const [payRows, setPayRows] = useState<{ method: string; amount: string }[]>([]);
  const [payBusy, setPayBusy] = useState(false);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  // فلتر الموظف: مين باع. الصفوف القديمة اللي مفيهاش موظف بتتحسب على اللي أنشأها في السيرفر.
  const [emp, setEmp] = useState("");
  const staff = useAsync<any[]>(() => api("users").catch(() => []), []);
  const list = useAsync<any[]>(() => api("sales/invoices", { query: { limit, warehouse_id: warehouseId ?? undefined, salesperson_id: emp ? Number(emp) : undefined } }), [warehouseId, limit, emp]);
  // عربية اتباعت = عقد بيع: شاشة الفواتير بتعيد طباعة العقد مش الفاتورة
  // خريطة فاتورة → عقد من مسار الفواتير نفسه (كان بينادي مسار السيارات وبياخد 403)
  const contracts = useAsync<{ contracts: { id: number; sale_invoice_id: number | null }[] }>(
    () => api("sales/contracts-map").catch(() => ({ contracts: [] })), []);
  const contractOf = (invoiceId: number) =>
    (contracts.data?.contracts ?? []).find((c) => c.sale_invoice_id === invoiceId) ?? null;
  const rows = (list.data ?? []).filter((i) => !q.trim() || String(i.number).toLowerCase().includes(q.trim().toLowerCase()) || (i.customer_name ?? "").toLowerCase().includes(q.trim().toLowerCase()));
  function openPay(inv: any) {
    setPayFor(inv);
    const cur = (inv.payments ?? []).map((p: any) => {
      const m = (methods.data ?? []).find((x) => x.id === p.method_id);
      return { method: m?.code ?? "cash", amount: String(n(p.amount)) };
    });
    setPayRows(cur.length ? cur : [{ method: "cash", amount: String(n(inv.total)) }]);
  }

  async function savePay() {
    if (!payFor) return;
    setPayBusy(true);
    try {
      await api(`sales/invoices/${payFor.id}/payments`, { method: "PUT", body: {
        payments: payRows.filter((r) => n(r.amount) > 0).map((r) => ({ method_code: r.method, amount: n(r.amount).toFixed(2) })) } });
      toast(t("اتعدل الدفع واتعمل قيد التصحيح", "Payment changed and the correction posted"));
      setPayFor(null); list.reload();
    } catch (e) { err(e); } finally { setPayBusy(false); }
  }

  return (
    <Page title={t("الفواتير وإعادة الطباعة", "Invoices & reprint")} sub={t("اطبع أي فاتورة قديمة كام مرة تحب.", "Reprint any past invoice as many times as you like.")}>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="min-w-[240px] flex-1"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("رقم الفاتورة أو اسم العميل...", "Invoice number or customer...")} /></div>
        <label className="flex items-center gap-2 text-xs font-bold text-mute">
          {t("الموظف", "Employee")}
          <Select value={emp} onChange={(e) => setEmp(e.target.value)} data-emp-filter className="w-[200px]">
            <option value="">{t("كل الموظفين", "All employees")}</option>
            {(staff.data ?? []).map((u: any) => <option key={u.id} value={String(u.id)}>{u.full_name || u.username}</option>)}
          </Select>
        </label>
      </div>
      {rows.length === 0 ? <Empty>{t("لا توجد فواتير", "No invoices")}</Empty> :
        <Table head={[t("الفاتورة", "Invoice"), t("التاريخ", "Date"), t("العميل", "Customer"), t("الكاشير", "Cashier"), t("الإجمالي", "Total"), t("الحالة", "Status"), ""]}>
          {rows.map((i) => <tr key={i.id}><Td><span className="num font-bold">{i.number}</span></Td><Td>{dt(i.created_at)}</Td><Td>{i.customer_name ?? "-"}</Td><Td><span className="text-sm font-bold" data-row-emp={i.id}>{personAr(i.salesperson_name || i.sold_by_name) || "-"}</span>{!i.salesperson_name && i.sold_by_role && personAr(i.sold_by_role) !== personAr(i.sold_by_name) ? <span className="text-xs text-mute"> — {personAr(i.sold_by_role)}</span> : null}</Td><Td><span className="num">{money(i.total)}</span></Td>
            <Td>{i.status === "voided" ? <Badge kind="mute">{t("ملغاة", "Cancelled")}</Badge>
              : n(i.refunded) >= n(i.total) ? <Badge kind="mute">{t("مرتجعة", "Returned")}</Badge>
              : n(i.balance_due) > 0 ? <Badge kind="warn">{t("آجل", "Due")} {num(i.balance_due)}</Badge>
              : <Badge kind="ok">{t("مدفوعة", "Paid")}</Badge>}</Td>
            <Td><div className="flex items-center gap-1">
              {contractOf(i.id)
                ? <Btn size="sm" kind="soft" data-print-contract={i.id}
                    onClick={() => window.open(`/print/cars-sale-contract/${contractOf(i.id)!.id}`, "_blank")}>{t("عقد البيع", "Sale contract")}</Btn>
                : <Btn size="sm" kind="soft" onClick={() => window.open(`/print/sales/${i.id}`, "_blank")}>{t("طباعة", "Print")}</Btn>}
              {i.status === "posted" && <Btn size="sm" kind="ghost" data-pay-edit={i.id} onClick={() => openPay(i)}>{t("تعديل الدفع", "Edit payment")}</Btn>}
              <DocActions kind="sales" doc={i} onDone={() => list.reload()} /></div></Td></tr>)}</Table>}

      <Modal open={!!payFor} onClose={() => setPayFor(null)} title={(payFor?.number ?? "") + " — " + t("تعديل الدفع", "Edit payment")}>
        <div className="space-y-3">
          <div className="text-sm text-mute">{t("إجمالي الفاتورة", "Invoice total")}: <b className="num">{money(payFor?.total ?? 0)}</b></div>
          {payRows.map((r, idx) => (
            <div key={idx} className="flex items-end gap-2">
              <Field label={idx === 0 ? t("الطريقة", "Method") : ""} className="flex-1">
                <Select value={r.method} data-pay-method={idx}
                        onChange={(e) => setPayRows(payRows.map((x, j) => j === idx ? { ...x, method: e.target.value } : x))}>
                  {(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{m.name_ar}</option>)}
                </Select>
              </Field>
              <Field label={idx === 0 ? t("المبلغ", "Amount") : ""} className="w-40">
                <Input value={r.amount} dir="ltr" inputMode="decimal" data-pay-amount={idx}
                       onChange={(e) => setPayRows(payRows.map((x, j) => j === idx ? { ...x, amount: latinDigits(e.target.value) } : x))} />
              </Field>
              {payRows.length > 1 && <Btn size="sm" kind="ghost" onClick={() => setPayRows(payRows.filter((_, j) => j !== idx))}>✕</Btn>}
            </div>
          ))}
          <Btn size="sm" kind="soft" onClick={() => setPayRows([...payRows, { method: "cash", amount: "" }])}>＋ {t("طريقة تانية", "Another method")}</Btn>
          <div className="rounded-lg bg-panel2 px-3 py-2 text-xs text-mute">
            {t("التعديل بينزل قيد تصحيح بالفرق بس: الفلوس تتنقل بين الطرق، وأي زيادة أو نقص تتحسب على حساب العميل.",
               "The change posts a correction entry for the difference only.")}
          </div>
          <Btn className="w-full" data-pay-save disabled={payBusy} onClick={savePay}>{t("حفظ التعديل", "Save")}</Btn>
        </div>
      </Modal>
      {rows.length >= limit && <div className="mt-3 text-center"><Btn kind="ghost" onClick={() => setLimit((v) => v + 60)} data-more>{t("عرض المزيد", "Show more")}</Btn></div>}
    </Page>);
}
