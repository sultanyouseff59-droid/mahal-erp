"use client";
// ملحق داخلي للعقد — تقرير محاسبي منفصل تماماً عن ورقة العقد اللي بتتسلّم للعميل.
// فيه القيمة العادلة للعربية المستعملة وخسارة فرق الاستبدال وكل سطور القيود.
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/components/ui";
import { money } from "@/lib/format";
import { PrintBrand } from "@/components/PrintBrand";

export default function PrintCarContractInternal() {
  const { id } = useParams<{ id: string }>();
  const d = useAsync<any>(() => api(`cars/contracts/${id}`), [id]);
  const x = d.data;
  if (!x) return <div style={{ padding: 40, textAlign: "center", fontFamily: "sans-serif" }}>…</div>;
  const p = x.plan, car = x.car;
  const debit = x.lines.reduce((s: number, l: any) => s + Number(l.debit || 0), 0);
  const credit = x.lines.reduce((s: number, l: any) => s + Number(l.credit || 0), 0);
  const fair = Number(p.tradein || 0);
  const agreed = Math.max(Number(p.sale_price || 0) - Number(p.deposit || 0) - Number(p.down_payment || 0) - Number(p.financed || 0), 0);

  return (
    <div style={{ background: "#fff", color: "#111", minHeight: "100vh", fontFamily: "'Segoe UI', Tahoma, sans-serif" }}>
      <style>{`@page { size: A4; margin: 14mm; } @media print { .noprint { display: none } }`}</style>
      <div style={{ maxWidth: 780, margin: "0 auto", padding: "18px 12px" }} dir="rtl">
        <div className="noprint" style={{ marginBottom: 10, display: "flex", gap: 8 }}>
          <button onClick={() => window.print()} style={{ background: "#e8730c", color: "#fff", border: 0, borderRadius: 10, padding: "8px 16px", fontWeight: 800, cursor: "pointer" }}>
            طباعة الملحق
          </button>
          <button onClick={() => window.open(`/print/cars-contract/${p.id}`, "_blank")} style={{ background: "#fff", color: "#111", border: "1px solid #ccc", borderRadius: 10, padding: "8px 16px", fontWeight: 800, cursor: "pointer" }}>
            ورقة العقد للعميل
          </button>
        </div>

        <PrintBrand height={44} />
        <div style={{ background: "#fff4e5", border: "1px solid #e8730c", borderRadius: 8, padding: "8px 12px", marginBottom: 12, fontSize: 12.5, fontWeight: 800 }}>
          ملحق داخلي — لا يُسلَّم للعميل. ورقة العقد المنفصلة فيها أرقام العميل فقط.
        </div>

        <h1 style={{ fontSize: 20, fontWeight: 900, margin: "0 0 4px" }}>ملحق العقد رقم {p.id} — القيود والأرقام الداخلية</h1>
        <div style={{ fontSize: 12, color: "#555", marginBottom: 12 }}>العميل: {p.customer_name} · العربية: {car.name} · {car.chassis_no || "—"}</div>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "10px 0 6px" }}>أرقام الاستبدال (داخلية)</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>
            <tr><th style={{ textAlign: "right", padding: "6px 8px", border: "1px solid #cfd4dc", background: "#f7f8fa" }}>قيمة الاتفاق مع العميل</th>
              <td style={{ padding: "6px 8px", border: "1px solid #cfd4dc" }}>{money(agreed)}</td></tr>
            <tr><th style={{ textAlign: "right", padding: "6px 8px", border: "1px solid #cfd4dc", background: "#f7f8fa" }}>القيمة العادلة (تدخل المخزون 1320)</th>
              <td style={{ padding: "6px 8px", border: "1px solid #cfd4dc" }}>{money(fair)}</td></tr>
            <tr><th style={{ textAlign: "right", padding: "6px 8px", border: "1px solid #cfd4dc", background: "#f7f8fa" }}>فرق الاستبدال (خسارة على المعرض 6390)</th>
              <td style={{ padding: "6px 8px", border: "1px solid #cfd4dc", fontWeight: 900 }}>{money(Math.max(agreed - fair, 0))}</td></tr>
          </tbody>
        </table>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px" }}>القيود المرحّلة</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11.5 }}>
          <thead><tr>{["القيد", "الحساب", "مدين", "دائن"].map((h) => (
            <th key={h} style={{ border: "1px solid #cfd4dc", padding: "5px 8px", background: "#f7f8fa" }}>{h}</th>))}</tr></thead>
          <tbody>
            {x.lines.map((l: any, i: number) => (
              <tr key={i}><td style={{ border: "1px solid #cfd4dc", padding: "4px 8px" }}>{l.entry}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 8px" }}>{l.code} — {l.name}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 8px", textAlign: "center" }}>{l.debit ? money(l.debit) : ""}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 8px", textAlign: "center" }}>{l.credit ? money(l.credit) : ""}</td></tr>))}
            <tr>
              <td colSpan={2} style={{ border: "1px solid #cfd4dc", padding: "5px 8px", fontWeight: 900, background: "#f7f8fa" }}>الإجمالي (لازم يتساوى)</td>
              <td style={{ border: "1px solid #cfd4dc", padding: "5px 8px", textAlign: "center", fontWeight: 900, background: "#f7f8fa" }}>{money(debit)}</td>
              <td style={{ border: "1px solid #cfd4dc", padding: "5px 8px", textAlign: "center", fontWeight: 900, background: "#f7f8fa" }}>{money(credit)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
