"use client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { today } from "@/lib/format";
import { Page, useAsync, Btn } from "@/components/ui";
import { Auto, Form } from "@/components/Auto";

export default function Assets() {
  const { t, err } = useApp();
  const a = useAsync<any[]>(() => api("assets"), []);
  return (
    <Page title={t("الأصول", "Assets")} sub={t("الأصول الثابتة وقيمتها الدفترية.", "Fixed assets and book value.")}>
      <Form button={t("إضافة أصل", "Add asset")} onDone={a.reload} fields={[{ k: "name", label: t("الاسم", "Name"), req: true }, { k: "category", label: t("التصنيف", "Category") }, { k: "purchase_date", label: t("تاريخ الشراء", "Purchase date"), type: "date", req: true }, { k: "cost", label: t("التكلفة", "Cost"), type: "number", req: true }, { k: "salvage_value", label: t("قيمة الخردة", "Salvage"), type: "number" }, { k: "useful_life_months", label: t("العمر (شهور)", "Life (months)"), type: "number", req: true }]} submit={(v) => api("assets", { method: "POST", body: { ...v, useful_life_months: Number(v.useful_life_months) } })} />
      <div className="mt-6"><Auto data={a.data} /></div>
      <div className="mt-6"><div className="mb-2 font-bold">{t("تعديل أصل", "Edit asset")}</div><Form button={t("حفظ", "Save")} onDone={a.reload} fields={[{ k: "id", label: t("الأصل", "Asset"), type: "select", options: (a.data ?? []).map((x) => [String(x.id), `${x.code} ${x.name}`] as [string, string]), req: true }, { k: "name", label: t("الاسم", "Name") }, { k: "category", label: t("التصنيف", "Category") }, { k: "notes", label: t("ملاحظات", "Notes") }]} submit={(v) => { const { id, ...rest } = v; return api(`assets/${id}`, { method: "PATCH", body: rest }); }} /></div>
      <div className="mt-4 flex flex-wrap gap-2">{(a.data ?? []).filter((x) => x.status !== "disposed").map((x) => <Btn key={x.id} size="sm" kind="danger" onClick={async () => { if (!confirm(t("تأكيد استبعاد الأصل؟", "Dispose this asset?"))) return; try { await api(`assets/${x.id}/dispose`, { method: "POST", body: { disposed_at: today(), proceeds: 0 } }); a.reload(); } catch (e) { err(e); } }}>{t("استبعاد", "Dispose")} {x.code}</Btn>)}</div>
    </Page>);
}
