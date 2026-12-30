"use client";
// محضر تسليم عربية — مستند A4 عربي. بيقرأ الصفقة ومحضر التسليم المسجل، مش نسخة محسوبة تاني.
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/components/ui";
import { money } from "@/lib/format";
import { PrintBrand } from "@/components/PrintBrand";

const B = "1px solid #cfd4dc";
const TH: React.CSSProperties = { textAlign: "right", padding: "6px 9px", border: B, width: "32%", background: "#f7f8fa", fontWeight: 700 };
const TD: React.CSSProperties = { padding: "6px 9px", border: B };

function when(iso?: string | null) {
  if (!iso) return "—";
  const d = iso.slice(0, 10).split("-");
  const t = iso.length > 10 ? iso.slice(11, 16) : "";
  return d.length === 3 ? `${d[2]}/${d[1]}/${d[0]}${t ? " · " + t : ""}` : iso;
}

export default function PrintDeliveryNote() {
  const { id } = useParams<{ id: string }>();
  const d = useAsync<any>(() => api(`cars/deals/${id}`), [id]);
  const x = d.data;
  if (!x) return <div style={{ padding: 40, textAlign: "center", fontFamily: "sans-serif" }}>…</div>;
  const del = x.delivery ?? {};
  const car = x.car ?? {};
  const cust = x.customer ?? {};
  const row = (k: string, v: React.ReactNode) =>
    (v === null || v === undefined || v === "" ? null : <tr key={k}><th style={TH}>{k}</th><td style={TD}>{v}</td></tr>);

  return (
    <div style={{ background: "#fff", color: "#111", minHeight: "100vh", fontFamily: "'Segoe UI', Tahoma, sans-serif" }}>
      <style>{`@page { size: A4; margin: 14mm; } @media print { .noprint { display: none } }`}</style>
      <div style={{ maxWidth: 780, margin: "0 auto", padding: "18px 12px" }} dir="rtl">
        <div className="noprint" style={{ marginBottom: 12 }}>
          <button onClick={() => window.print()} style={{ background: "#e8730c", color: "#fff", border: 0, borderRadius: 10, padding: "8px 16px", fontWeight: 800, cursor: "pointer" }}>
            طباعة محضر التسليم
          </button>
        </div>

        <PrintBrand height={52} />
        <h1 style={{ fontSize: 22, fontWeight: 900, margin: "0 0 4px" }}>محضر تسليم عربية</h1>
        <div style={{ fontSize: 12, color: "#555", marginBottom: 14 }}>
          رقم الصفقة: <b>{x.id}</b> · تاريخ التسليم: <b>{when(del.delivered_at)}</b>
        </div>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "12px 0 6px" }}>بيانات العربية</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>
            {row("العربية", car.name)}
            {row("الكود", car.code)}
            {row("الشاسيه", car.chassis_no)}
            {car.plate_no ? row("اللوحة", car.plate_no) : null}
            {row("سنة الموديل", car.model_year ? String(car.model_year) : "—")}
            {row("قراءة العداد عند التسليم", del.odometer_km != null ? `${del.odometer_km} كم` : "—")}
            {row("حالة العربية", del.car_condition)}
          </tbody>
        </table>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "12px 0 6px" }}>العميل والصفقة</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>
            {row("العميل", cust.name)}
            {row("الهاتف", cust.phone)}
            {row("الرقم القومي", cust.national_id)}
            {row("سعر البيع", money(x.agreed_price))}
            {row("مصاريف إضافية", x.extra_fees ? money(x.extra_fees) : "—")}
            {row("إجمالي الصفقة", money(x.net_total))}
            {row("المحصل", money(x.collected))}
            {row("المتبقي على العميل", money(x.remaining))}
            {row("حالة الدفع", x.payment_status === "paid" ? "مدفوعة بالكامل" : x.payment_status === "partial" ? "مدفوع جزء" : "غير مدفوعة")}
          </tbody>
        </table>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "12px 0 6px" }}>التسليم</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>
            {row("اسم المستلم", del.receiver_name)}
            {row("عدد المفاتيح", del.keys_count != null ? String(del.keys_count) : "—")}
            {row("المستندات المسلمة", del.documents)}
            {row("الملحقات", del.accessories)}
            {row("ملاحظات", del.note)}
          </tbody>
        </table>

        <div style={{ display: "flex", gap: 40, marginTop: 40, fontSize: 12.5 }}>
          <div style={{ flex: 1 }}>
            <div style={{ borderTop: B, paddingTop: 6 }}>توقيع المستلم: <b>{del.customer_signature || "—"}</b></div>
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ borderTop: B, paddingTop: 6 }}>توقيع الموظف المسؤول: <b>{del.staff_signature || "—"}</b></div>
          </div>
        </div>
      </div>
    </div>
  );
}
