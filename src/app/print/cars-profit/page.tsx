"use client";
// تقرير ربح كل عربية — صفحة طباعة مستقلة (A4). نفس أرقام شاشة العربيات من نفس الدالة.
import { api } from "@/lib/api";
import { useAsync } from "@/components/ui";
import { money, num } from "@/lib/format";

export default function PrintCarsProfit() {
  const d = useAsync<{ vehicles: any[] }>(() => api("cars/vehicles"), []);
  const rows = d.data?.vehicles ?? [];
  const sold = rows.filter((v) => v.status === "sold");
  const inStock = rows.filter((v) => v.status !== "sold");
  const sum = (arr: any[], k: string) => arr.reduce((s, v) => s + Number(v[k] || 0), 0);
  const ST: Record<string, string> = { available: "متاحة", reserved: "محجوزة", sold: "متباعة", service: "في الصيانة" };

  return (
    <div style={{ background: "#fff", color: "#111", minHeight: "100vh", fontFamily: "'Segoe UI', Tahoma, sans-serif" }}>
      <style>{`@page { size: A4 landscape; margin: 12mm; } @media print { .noprint { display: none } }`}</style>
      <div style={{ maxWidth: 1000, margin: "0 auto", padding: "16px 12px" }} dir="rtl">
        <div className="noprint" style={{ marginBottom: 10 }}>
          <button onClick={() => window.print()} style={{ background: "#e8730c", color: "#fff", border: 0, borderRadius: 10, padding: "8px 16px", fontWeight: 800, cursor: "pointer" }}>
            طباعة التقرير
          </button>
        </div>
        <h1 style={{ fontSize: 20, fontWeight: 900, margin: "0 0 2px" }}>ربح كل عربية</h1>
        <div style={{ fontSize: 12, color: "#555", marginBottom: 12 }}>
          {num(rows.length)} عربية · متباع {num(sold.length)} · في المعرض {num(inStock.length)}
        </div>

        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11.5 }}>
          <thead>
            <tr>{["العربية", "الشاسيه", "الحالة", "التكلفة", "مصاريف", "تكلفة كلية", "قيمة البيع", "الربح", "أيام في المعرض"].map((h) => (
              <th key={h} style={{ border: "1px solid #cfd4dc", padding: "5px 7px", background: "#f7f8fa", whiteSpace: "nowrap" }}>{h}</th>))}</tr>
          </thead>
          <tbody>
            {rows.map((v, i) => (
              <tr key={i}>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px" }}>{v.name}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center" }}>{v.chassis_no || "—"}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center" }}>{ST[v.status] || v.status}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center" }}>{money(v.cost)}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center" }}>{money(v.expenses_total)}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center" }}>{money(v.total_cost)}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center" }}>{money(v.sold_value)}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center", fontWeight: 900, color: Number(v.profit) < 0 ? "#b91c1c" : "#166534" }}>{money(v.profit)}</td>
                <td style={{ border: "1px solid #cfd4dc", padding: "4px 7px", textAlign: "center", color: v.aging ? "#b91c1c" : undefined, fontWeight: v.aging ? 900 : 600 }}>
                  {v.days_in_showroom != null ? num(v.days_in_showroom) : "—"}{v.aging ? " ⚠" : ""}</td>
              </tr>))}
            <tr>
              <td colSpan={6} style={{ border: "1px solid #cfd4dc", padding: "6px 7px", fontWeight: 900, background: "#f7f8fa" }}>الإجمالي</td>
              <td style={{ border: "1px solid #cfd4dc", padding: "6px 7px", textAlign: "center", fontWeight: 900, background: "#f7f8fa" }}>{money(sum(rows, "sold_value"))}</td>
              <td style={{ border: "1px solid #cfd4dc", padding: "6px 7px", textAlign: "center", fontWeight: 900, background: "#f7f8fa" }}>{money(sum(rows, "profit"))}</td>
              <td style={{ border: "1px solid #cfd4dc", background: "#f7f8fa" }} />
            </tr>
          </tbody>
        </table>
        <div style={{ fontSize: 11, color: "#666", marginTop: 8 }}>
          ⚠ = عدّت مدة الركود المحددة في الإعدادات. الربح = قيمة البيع − التكلفة الكلية (شراء + مصاريف مرسملة) − العمولة.
        </div>
      </div>
    </div>
  );
}
