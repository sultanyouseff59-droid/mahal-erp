"use client";
// عقد بيع عربية — صفحة طباعة مستقلة (A4). بتقرأ نفس أرقام العقد اللي اترحلت، مش نسخة تانية.
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/components/ui";
import { money } from "@/lib/format";
import { PrintBrand } from "@/components/PrintBrand";

export default function PrintCarContract() {
  const { id } = useParams<{ id: string }>();
  const d = useAsync<any>(() => api(`cars/contracts/${id}`), [id]);
  const x = d.data;
  if (!x) return <div style={{ padding: 40, textAlign: "center", fontFamily: "sans-serif" }}>…</div>;
  const p = x.plan, car = x.car;
  const paid = Number(p.down_payment || 0);
  const financed = Number(p.financed || 0);
  const interest = Number(p.interest || 0);
  const total = paid + financed + interest;

  const row = (k: string, v: string) => (
    <tr><th style={{ textAlign: "right", padding: "6px 8px", border: "1px solid #cfd4dc", width: "38%", background: "#f7f8fa" }}>{k}</th>
      <td style={{ padding: "6px 8px", border: "1px solid #cfd4dc" }}>{v}</td></tr>
  );

  return (
    <div style={{ background: "#fff", color: "#111", minHeight: "100vh", fontFamily: "'Segoe UI', Tahoma, sans-serif" }}>
      <style>{`@page { size: A4; margin: 14mm; } @media print { .noprint { display: none } }`}</style>
      <div style={{ maxWidth: 780, margin: "0 auto", padding: "18px 12px" }} dir="rtl">
        <div className="noprint" style={{ marginBottom: 12 }}>
          <button onClick={() => window.print()} style={{ background: "#e8730c", color: "#fff", border: 0, borderRadius: 10, padding: "8px 16px", fontWeight: 800, cursor: "pointer" }}>
            طباعة العقد
          </button>
        </div>

        <PrintBrand height={52} />
        <h1 style={{ fontSize: 22, fontWeight: 900, margin: "0 0 4px" }}>عقد بيع عربية</h1>
        <div style={{ fontSize: 12, color: "#555", marginBottom: 14 }}>
          رقم العقد: <b>{p.id}</b> · التاريخ: <b>{p.date || "—"}</b>
        </div>

        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5, marginBottom: 14 }}>
          <tbody>
            {row("المشتري", p.customer_name || "—")}
            {row("الهاتف", p.customer_phone || "—")}
            {row("العربية", `${car.name || ""}${car.code ? " · " + car.code : ""}`)}
            {row("الشاسيه", car.chassis_no || "—")}
            {row("الموتور", car.engine_no || "—")}
            {car.plate_no ? row("اللوحة", car.plate_no) : null}
            {row("سنة الموديل", car.model_year ? String(car.model_year) : "—")}
          </tbody>
        </table>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "12px 0 6px" }}>الأرقام</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>
            {row("سعر البيع", money(p.sale_price))}
            {row("العربون المدفوع قبل العقد", money(p.deposit ?? 0))}
            {row("قيمة الاستبدال", money(Math.max((p.sale_price ?? 0) - (p.deposit ?? 0) - paid - financed, 0)))}
            {row("المقدم المدفوع", money(paid))}
            {row("المتبقي بالتقسيط", money(financed))}
            {row("فوايد التقسيط", money(interest))}
            {row("إجمالي المستحق على المشتري", money(total))}
          </tbody>
        </table>

        {x.parts?.length > 0 && <>
          <h2 style={{ fontSize: 14, fontWeight: 900, margin: "12px 0 6px" }}>جدول الأقساط</h2>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
            <thead><tr><th style={{ border: "1px solid #cfd4dc", padding: "5px 8px", background: "#f7f8fa" }}>#</th>
              <th style={{ border: "1px solid #cfd4dc", padding: "5px 8px", background: "#f7f8fa" }}>تاريخ الاستحقاق</th>
              <th style={{ border: "1px solid #cfd4dc", padding: "5px 8px", background: "#f7f8fa" }}>المبلغ</th></tr></thead>
            <tbody>{x.parts.map((q: any, i: number) => (
              <tr key={i}><td style={{ border: "1px solid #cfd4dc", padding: "5px 8px", textAlign: "center" }}>{i + 1}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "5px 8px", textAlign: "center" }}>{q.due_on}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "5px 8px", textAlign: "center" }}>{money(q.amount)}</td></tr>))}
            </tbody>
          </table></>}

        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 34, fontSize: 12 }}>
          <div>توقيع المشتري: ..............................</div>
          <div>توقيع المعرض: ..............................</div>
        </div>
      </div>
    </div>
  );
}
