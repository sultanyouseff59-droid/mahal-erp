"use client";
// عقد بيع عربية — المستند اللي البيع بيتطبع عليه (A4، عربي، من اليمين).
// بيقرأ العقد نفسه (car_sale_contracts) بأرقامه اللي اتسجلت وقت البيع، مش نسخة محسوبة تاني.
// الخانة الفاضية مش بتظهر خالص، وأي خانة زيادة كتبها المعرض بتظهر زي ما هي.
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/components/ui";
import { money } from "@/lib/format";
import { PrintBrand, useBranding } from "@/components/PrintBrand";

const B = "1px solid #cfd4dc";
const TH: React.CSSProperties = { textAlign: "right", padding: "6px 9px", border: B, width: "30%", background: "#f7f8fa", fontWeight: 700 };
const TD: React.CSSProperties = { padding: "6px 9px", border: B };

function dmy(iso?: string | null) {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  return y && m && d ? `${d}/${m}/${y}` : iso;
}

/** لوجو المعرض باهت ورا المحتوى — علامة مائية، مش صورة تعطّل القراية. */
function Watermark() {
  const b = useBranding();
  if (!b.logo && !b.name) return null;
  return (
    <div aria-hidden style={{ position: "fixed", inset: 0, display: "grid", placeItems: "center", pointerEvents: "none", zIndex: 0 }}>
      {b.logo
        ? <img src={b.logo} alt="" style={{ width: 380, maxHeight: 380, objectFit: "contain", opacity: 0.06 }} />
        : <div style={{ fontSize: 90, fontWeight: 900, color: "#111", opacity: 0.05, transform: "rotate(-18deg)" }}>{b.name}</div>}
    </div>
  );
}

export default function PrintSaleContract() {
  const { id } = useParams<{ id: string }>();
  const d = useAsync<any>(() => api(`cars/sale-contracts/${id}`), [id]);
  const x = d.data;
  if (!x) return <div style={{ padding: 40, textAlign: "center", fontFamily: "sans-serif" }}>…</div>;

  const buyer = x.buyer ?? {};
  const car = x.car ?? {};
  const t = x.terms ?? {};
  const extras: { label: string; value: string }[] = (x.extras ?? []).filter((e: any) => (e?.value ?? "").trim());
  const plan = x.plan;

  const row = (k: string, v: React.ReactNode) =>
    (v === null || v === undefined || v === "" ? null : (
      <tr key={k}><th style={TH}>{k}</th><td style={TD}>{v}</td></tr>
    ));

  const buyerRows = [
    row("اسم المشتري", buyer.name),
    row("الرقم القومي", buyer.national_id),
    row("العنوان", buyer.address),
    row("الهاتف", buyer.phone),
  ].filter(Boolean);

  const carRows = [
    row("الماركة", car.make),
    row("الموديل", car.model),
    row("سنة الموديل", car.year ? String(car.year) : ""),
    row("اللون", car.color),
    row("رقم الشاسيه", car.chassis),
    row("رقم الموتور", car.engine),
    ...(car.plate ? [row("رقم اللوحة", car.plate)] : []),
    row("كود العربية", car.code),
  ].filter(Boolean);

  const terms: string[] = (x.terms_text ?? []).filter((v: string) => (v ?? "").trim());
  // الفلوس من الفاتورة (settlement) مش من العقد: الورقة كانت بتقول «مدفوع نقدًا = السعر كله» في بيعة آجلة
  const s2 = x.settlement ?? null;
  const price = Number(s2?.total ?? t.price ?? 0);
  const cash = Number(s2?.cash_paid ?? Math.max(price - Number(t.tradein_value || 0) - Number(t.deposit || 0), 0));
  const tradein = Number(s2?.tradein ?? t.tradein_value ?? 0);
  const remaining = Number(s2?.remaining ?? 0);
  const methodCode = s2?.method_code ?? t.method_code;
  const termRows = [
    row("سعر البيع", `${money(price)} ج.م`),
    row("قيمة الاستبدال", tradein > 0 ? `${money(tradein)} ج.م` : ""),
    row("المدفوع عند البيع", cash > 0 ? `${money(cash)} ج.م` : ""),
    row("المتبقي (آجل على المشتري)", remaining > 0 ? `${money(remaining)} ج.م` : ""),
    row("طريقة الدفع", methodCode === "credit" ? "آجل" : methodCode === "cash" ? "نقدي" : methodCode === "bank_transfer" ? "تحويل بنكي"
      : methodCode === "card" ? "بطاقة" : methodCode === "vodafone_cash" ? "فودافون كاش" : (methodCode || "")),
    row("عدد شهور التقسيط", plan?.months || t.months),
    row("فوايد التقسيط", Number(plan?.interest_amount ?? t.interest_amount ?? 0) > 0
      ? `${money(plan?.interest_amount ?? t.interest_amount)} ج.م` : ""),
    row("إجمالي المستحق على المشتري", Number(plan?.total_payable ?? t.total_payable ?? 0) > 0
      ? `${money(plan?.total_payable ?? t.total_payable)} ج.م` : ""),
    row("ملاحظات", x.note),
  ].filter(Boolean);

  return (
    <div style={{ background: "#fff", color: "#111", minHeight: "100vh", fontFamily: "'Segoe UI', Tahoma, sans-serif" }}>
      <style>{`@page { size: A4; margin: 12mm; }
        @media print { .noprint { display: none !important } body { background: #fff } }`}</style>
      <div style={{ maxWidth: 820, margin: "0 auto", padding: "16px 14px", position: "relative" }} dir="rtl">
        <div className="noprint" style={{ marginBottom: 12, display: "flex", gap: 8 }}>
          <button onClick={() => window.print()} style={{ background: "#e8730c", color: "#fff", border: 0, borderRadius: 10, padding: "8px 16px", fontWeight: 800, cursor: "pointer" }}>
            طباعة العقد
          </button>
        </div>

        {/* العلامة المائية: لوجو المعرض باهت في نص الورقة — بيتشال في الطباعة لو الصورة كبيرة */}
        <Watermark />

        <div style={{ border: "1.5px solid #111", borderRadius: 6, padding: "12px 14px" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
            <PrintBrand height={54} />
            <div style={{ textAlign: "left", fontSize: 11.5, lineHeight: 1.7 }}>
              <div>رقم العقد: <b>{x.number || `#${x.id}`}</b></div>
              <div>التاريخ: <b>{dmy(x.issued_on)}</b></div>
            </div>
          </div>
          <div style={{ marginTop: 10, borderTop: "1px solid #111", paddingTop: 8, textAlign: "center" }}>
            <h1 style={{ fontSize: 21, fontWeight: 900, margin: 0, letterSpacing: ".5px" }}>عقد بيع عربية</h1>
            <div style={{ fontSize: 11, color: "#555", marginTop: 2 }}>بيع نهائي — معاينة وقبول — توقيع الطرفين</div>
          </div>
        </div>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px" }}>بيانات المشتري</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>{buyerRows.length ? buyerRows : row("اسم المشتري", "—")}</tbody>
        </table>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px" }}>بيانات العربية</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>{carRows}</tbody>
        </table>

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px" }}>شروط البيع</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
          <tbody>{termRows}</tbody>
        </table>

        {plan?.parts?.length ? <>
          <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px" }}>جدول الأقساط</h2>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
            <thead><tr>
              <th style={{ ...TH, width: "12%", textAlign: "center" }}>#</th>
              <th style={{ ...TH, width: "44%", textAlign: "center" }}>تاريخ الاستحقاق</th>
              <th style={{ ...TH, textAlign: "center" }}>المبلغ</th>
            </tr></thead>
            <tbody>{plan.parts.map((p: any, i: number) => (
              <tr key={i}>
                <td style={{ ...TD, textAlign: "center" }}>{i + 1}</td>
                <td style={{ ...TD, textAlign: "center" }}>{dmy(p.due_on)}</td>
                <td style={{ ...TD, textAlign: "center" }}>{money(p.amount)}</td>
              </tr>))}
            </tbody>
          </table></> : null}

        {extras.length ? <>
          <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px" }}>بنود إضافية</h2>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
            <tbody>{extras.map((e, i) => (
              <tr key={i}><th style={TH}>{e.label}</th><td style={TD}>{e.value}</td></tr>))}
            </tbody>
          </table></> : null}

        <h2 style={{ fontSize: 14, fontWeight: 900, margin: "14px 0 6px", borderBottom: "1px solid #111", paddingBottom: 3 }}>الشروط والأحكام</h2>
        <ol style={{ margin: 0, paddingInlineStart: 20, fontSize: 11.5, lineHeight: 1.85, color: "#222" }}>
          {terms.map((line: string, i: number) => <li key={i} style={{ marginBottom: 2 }}>{line}</li>)}
        </ol>

        <div style={{ marginTop: 14, fontSize: 12.5, fontWeight: 800, borderTop: "1px dashed #999", paddingTop: 6,
                      textAlign: "right" }}>
          <span style={{ color: "#555" }}>الموظف المسؤول: </span>
          <span data-contract-employee>{x.salesperson || "—"}</span>
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 34, fontSize: 12, gap: 14 }}>
          {["توقيع البائع", "توقيع المشتري", "توقيع الشاهد"].map((k) => (
            <div key={k} style={{ flex: 1 }}>
              <div style={{ borderBottom: "1px solid #111", height: 34 }} />
              <div style={{ textAlign: "center", marginTop: 3, fontSize: 12.5, fontWeight: 900, minHeight: 18 }}
                data-sign-name={k === "توقيع البائع" ? "seller" : undefined}>
                {k === "توقيع البائع" ? (x.salesperson || "") : ""}
              </div>
              <div style={{ textAlign: "center", marginTop: 2, fontWeight: 700 }}>{k}</div>
            </div>))}
        </div>

        <div style={{ marginTop: 18, borderTop: "1px solid #ccc", paddingTop: 6, fontSize: 10, color: "#666", display: "flex", justifyContent: "space-between" }}>
          <span>عقد رقم {x.number || `#${x.id}`}</span>
          <span>هذا المستند صادر من نظام المعرض — أي تعديل بخط اليد لا يعتد به إلا بتوقيع الطرفين</span>
        </div>
      </div>
    </div>
  );
}
