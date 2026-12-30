"use client";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useModules } from "@/lib/modules";
import { Card, Page, cx, useAsync } from "@/components/ui";
import { DateInput } from "@/components/DateInput";

type Unit = {
  id: number; variant_id: number; serial_no: string; status: string; warranty_months: number | null;
  sold_at: string | null; warranty_until: string | null; notes: string | null;
  product: string | null; size: string | null; colour: string | null;
};
type Variant = { variant_id: number; product_name: string; size_name: string | null; color_name: string | null };

const STATUS: [string, string][] = [["in_stock", "في المخزن"], ["sold", "متباع"], ["service", "في الصيانة"], ["returned", "مرتجع"]];
const label = (s: string) => STATUS.find(([k]) => k === s)?.[1] ?? s;

/** وحدة الإلكترونيات: سيريال وضمان وصيانة. البيع والمخزون والحسابات في الأساس. */
export default function ElectronicsModule() {
  const { t, can, toast, err } = useApp();
  const { enabled, loading } = useModules();
  const on = enabled("electronics");
  const units = useAsync<{ units: Unit[] }>(() => (on ? api("electronics/units") : Promise.resolve({ units: [] })), [on]);
  const due = useAsync<{ units: Unit[] }>(() => (on ? api("electronics/warranty-due", { query: { days: 60 } }) : Promise.resolve({ units: [] })), [on]);
  const ov = useAsync<any[]>(() => (on ? api("products/overview", { query: { limit: 500 } }).catch(() => []) : Promise.resolve([])), [on]);
  const [serial, setSerial] = useState("");
  const [months, setMonths] = useState("12");
  const [pick, setPick] = useState("");
  const [openUnit, setOpenUnit] = useState<number | null>(null);
  const [svc, setSvc] = useState({ opened_at: new Date().toISOString().slice(0, 10), fault: "", action: "", cost: "" });
  const svcLog = useAsync<{ service: any[] }>(() => (openUnit && on ? api(`electronics/units/${openUnit}/service`) : Promise.resolve({ service: [] })), [openUnit, on]);
  const mayEdit = can("electronics.update");

  const variants: Variant[] = [];
  (ov.data ?? []).forEach((p: any) => (p.variants ?? []).forEach((v: any) => variants.push({
    variant_id: v.variant_id, product_name: p.name, size_name: v.size_name ?? null, color_name: v.color_name ?? null,
  })));

  async function addUnit() {
    if (!mayEdit) { toast(t("محتاج صلاحية تعديل وحدة الإلكترونيات", "You need electronics.update"), "bad"); return; }
    if (!pick || !serial.trim()) { toast(t("اختار الصنف واكتب السيريال", "Pick the item and type the serial"), "bad"); return; }
    try {
      await api("electronics/units", { method: "POST", body: { variant_id: Number(pick), serial_no: serial.trim(), warranty_months: months ? Number(months) : null } });
      setSerial("");
      units.reload();
      toast(t("اتسجل السيريال", "Serial saved"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function patch(id: number, body: Record<string, unknown>) {
    if (!mayEdit) { toast(t("محتاج صلاحية تعديل وحدة الإلكترونيات", "You need electronics.update"), "bad"); return; }
    try { await api(`electronics/units/${id}`, { method: "PATCH", body }); units.reload(); due.reload(); }
    catch (e) { err(new Error(friendly(e))); }
  }

  async function addService(id: number) {
    try {
      await api(`electronics/units/${id}/service`, { method: "POST", body: {
        opened_at: svc.opened_at, fault: svc.fault || null, action: svc.action || null,
        cost: svc.cost ? Number(svc.cost) : null,
      } });
      setSvc({ ...svc, fault: "", action: "", cost: "" });
      svcLog.reload();
      toast(t("اتسجلت الصيانة", "Service saved"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  return (
    <Page title={t("الإلكترونيات — سيريال وضمان وصيانة", "Electronics — serial, warranty & service")}>
      {!loading && !on && (
        <Card>
          <div className="text-[13px] font-bold text-ink">{t("وحدة الإلكترونيات مقفولة.", "The electronics module is off.")}</div>
          <div className="mt-1 text-[12px] font-bold text-mute">{t("فعّلها من إدارة الوحدات والأنشطة التجارية.", "Turn it on from module management.")}</div>
        </Card>
      )}

      {on && (
        <div className="space-y-3">
          <div className="rounded-2xl border border-line bg-panel p-3" data-el-add>
            <div className="mb-2 text-[13px] font-black">{t("سجّل جهاز بسيرياله", "Register a unit with its serial")}</div>
            <div className="flex flex-wrap items-end gap-2">
              <select value={pick} onChange={(e) => setPick(e.target.value)} aria-label="pick-variant" className="min-w-[260px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink">
                <option value="">{t("اختار الصنف والمقاس", "Pick item & size")}</option>
                {variants.slice(0, 400).map((v) => <option key={v.variant_id} value={v.variant_id}>{v.product_name} · {v.size_name ?? "—"} · {v.color_name ?? "—"}</option>)}
              </select>
              <input value={serial} onChange={(e) => setSerial(e.target.value)} placeholder={t("رقم السيريال", "Serial no.")} aria-label="serial" className="num w-[180px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <input value={months} onChange={(e) => setMonths(e.target.value)} placeholder={t("ضمان (شهور)", "Warranty (months)")} aria-label="months" className="num w-[120px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <button data-el-save onClick={addUnit} className="rounded-xl bg-accent px-3 py-1.5 text-[12px] font-black text-accentink">{t("حفظ", "Save")}</button>
              {(due.data?.units ?? []).length > 0 && <span className="rounded-lg px-2 py-[3px] text-[11px] font-black" style={{ background: "rgb(var(--warnbg))", color: "rgb(var(--warntx))" }} data-warranty-due>{t(`${num((due.data?.units ?? []).length)} جهاز ضمانه قرب يخلص`, `${num((due.data?.units ?? []).length)} warranties ending soon`)}</span>}
            </div>
          </div>

          <div className="overflow-hidden rounded-2xl border border-line bg-panel">
            <table className="w-full text-[11.5px]">
              <thead className="sticky top-0 z-10" style={{ background: "rgb(var(--panel))" }}>
                <tr className="text-[11px] font-black text-mute">
                  <th className="px-2 py-1.5 text-start">{t("الجهاز", "Unit")}</th>
                  <th className="px-2 py-1.5">{t("السيريال", "Serial")}</th>
                  <th className="px-2 py-1.5">{t("الضمان", "Warranty")}</th>
                  <th className="px-2 py-1.5">{t("الحالة", "Status")}</th>
                  <th className="px-2 py-1.5">{t("تاريخ البيع", "Sold")}</th>
                  <th className="px-2 py-1.5">{t("الصيانة", "Service")}</th>
                </tr>
              </thead>
              <tbody>
                {(units.data?.units ?? []).length === 0 && <tr><td colSpan={6} className="py-6 text-center text-[12px] font-bold text-mute">{t("مفيش أجهزة مسجّلة بعد.", "No units yet.")}</td></tr>}
                {(units.data?.units ?? []).map((u) => (
                  <tr key={u.id} className="border-t border-line" data-el-row={u.id}>
                    <td className="px-2 py-1 text-start font-black">{u.product ?? "—"}<span className="ms-1 text-[10px] font-bold text-mute">{u.size ?? ""} {u.colour ?? ""}</span></td>
                    <td className="num px-2 py-1 text-center font-bold">{u.serial_no}</td>
                    <td className="num px-2 py-1 text-center">{u.warranty_until ?? (u.warranty_months ? `${u.warranty_months} ${t("شهر", "mo")}` : "—")}</td>
                    <td className="px-2 py-1 text-center">
                      <select value={u.status} onChange={(e) => patch(u.id, { status: e.target.value })} aria-label="unit-status" className={cx("rounded-lg border border-line bg-field px-1.5 py-[2px] text-[10.5px] font-black", u.status === "service" ? "text-warn" : u.status === "sold" ? "text-mute" : "text-ink")}>
                        {STATUS.map(([k, ar]) => <option key={k} value={k}>{t(ar, k)}</option>)}
                      </select>
                    </td>
                    <td className="num px-2 py-1 text-center">{u.sold_at ? u.sold_at.slice(0, 10) : "—"}</td>
                    <td className="px-2 py-1 text-center">
                      <button onClick={() => setOpenUnit(openUnit === u.id ? null : u.id)} className="rounded-lg border border-line bg-field px-2 py-[2px] text-[10.5px] font-black text-accent">
                        {openUnit === u.id ? t("اقفل", "Close") : t("سجل الصيانة", "Service log")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {openUnit !== null && (
            <div className="rounded-2xl border border-line bg-panel p-3" data-el-service={openUnit}>
              <div className="mb-2 text-[13px] font-black">{t("صيانة الجهاز", "Unit service")}</div>
              <div className="flex flex-wrap items-end gap-2">
                <DateInput value={svc.opened_at} onChange={(v) => setSvc({ ...svc, opened_at: v })} aria-label="svc-date" className="rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
                <input value={svc.fault} onChange={(e) => setSvc({ ...svc, fault: e.target.value })} placeholder={t("العطل", "Fault")} className="w-[180px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
                <input value={svc.action} onChange={(e) => setSvc({ ...svc, action: e.target.value })} placeholder={t("الإجراء", "Action")} className="w-[180px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
                <input value={svc.cost} onChange={(e) => setSvc({ ...svc, cost: e.target.value })} placeholder={t("التكلفة", "Cost")} className="num w-[100px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
                <button onClick={() => addService(openUnit)} className="rounded-xl bg-accent px-3 py-1.5 text-[12px] font-black text-accentink">{t("أضف", "Add")}</button>
              </div>
              <div className="mt-2 space-y-1">
                {(svcLog.data?.service ?? []).length === 0 && <div className="text-[11.5px] font-bold text-mute">{t("مفيش صيانات مسجّلة.", "No service entries.")}</div>}
                {(svcLog.data?.service ?? []).map((s: any) => (
                  <div key={s.id} className="flex items-center justify-between gap-2 rounded-lg bg-panel2 px-2 py-1 text-[11.5px] font-bold">
                    <span className="num shrink-0 text-mute">{s.opened_at}</span>
                    <span className="min-w-0 flex-1 truncate">{s.fault ?? "—"} · {s.action ?? "—"}</span>
                    <span className="num shrink-0 font-black">{s.cost != null ? num(s.cost) : "—"}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Page>
  );
}
