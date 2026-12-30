"use client";
import { useApp } from "@/lib/ctx";

/** تقرير الوردية (Z) — نفس المحتوى بمقاسين: رول 80 مم أو A4. */
export function ShiftReport({ d, shop, size }: { d: any; shop?: string; size: "80" | "a4" }) {
  const { t, lang } = useApp();
  const ar = lang === "ar";
  const sh = d?.shift ?? {};
  const lines: any[] = d?.lines ?? [];
  const moves: any[] = d?.movements ?? [];
  const counts: any[] = d?.counts ?? [];
  const num = (v: any) => Number(v ?? 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const cash = lines.find((l) => l.is_cash);
  const totalExpected = lines.reduce((s, l) => s + Number(l.expected ?? 0), 0);
  const totalCounted = lines.reduce((s, l) => s + Number(l.counted ?? l.expected ?? 0), 0);
  const totalVar = totalCounted - totalExpected;
  const wide = size === "a4";
  const label = (l: any) => (ar ? l.name_ar : l.name_en) || l.code;
  const when = (v?: string) => {
    if (!v) return "-";
    const d = new Date(v); const p = (n: number) => String(n).padStart(2, "0");
    return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
  };

  return (
    <div data-paper dir="rtl" style={{ background: "#fff", color: "#000", width: wide ? "210mm" : "80mm", margin: "0 auto", padding: wide ? "10mm" : "3mm", fontFamily: "Tahoma, Arial, sans-serif", fontSize: wide ? "12px" : "11px" }}>
      <div style={{ textAlign: "center", borderBottom: "2px solid #000", paddingBottom: 6, marginBottom: 8 }}>
        <div style={{ fontSize: wide ? 20 : 15, fontWeight: 700 }}>{shop || t("ماهال", "Mahal")}</div>
        <div style={{ fontSize: wide ? 15 : 12, fontWeight: 700, marginTop: 2 }}>{t("تقرير إقفال وردية (Z)", "Shift close report (Z)")}</div>
        <div style={{ fontSize: 11 }}>{t("وردية رقم", "Shift no.")} {sh.id} · {sh.status === "open" ? t("مفتوحة", "open") : t("مقفولة", "closed")}</div>
      </div>

      <table style={{ width: "100%", fontSize: wide ? 12 : 10.5, marginBottom: 8 }}>
        <tbody>
          <tr><td style={{ padding: "1px 0" }}>{t("الكاشير", "Cashier")}</td><td style={{ textAlign: "left" }}>{sh.cashier || "-"}</td></tr>
          <tr><td style={{ padding: "1px 0" }}>{t("فتح", "Opened")}</td><td style={{ textAlign: "left" }}>{when(sh.opened_at)}</td></tr>
          <tr><td style={{ padding: "1px 0" }}>{t("قفل", "Closed")}</td><td style={{ textAlign: "left" }}>{when(sh.closed_at)}</td></tr>
          <tr><td style={{ padding: "1px 0" }}>{t("عهدة البداية", "Opening float")}</td><td style={{ textAlign: "left" }}>{num(sh.opening_cash)}</td></tr>
        </tbody>
      </table>

      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: wide ? 12 : 10.5 }}>
        <thead>
          <tr style={{ borderBottom: "1px solid #000" }}>
            <th style={{ textAlign: "right", padding: "2px 0" }}>{t("الطريقة", "Method")}</th>
            <th style={{ textAlign: "left" }}>{t("المتوقع", "Expected")}</th>
            <th style={{ textAlign: "left" }}>{t("المعدود", "Counted")}</th>
            <th style={{ textAlign: "left" }}>{t("الفرق", "Variance")}</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l) => {
            const v = Number(l.variance ?? (Number(l.counted ?? l.expected) - Number(l.expected)));
            return (
              <tr key={l.method_id} style={{ borderBottom: "1px dotted #999" }}>
                <td style={{ padding: "2px 0" }}>{label(l)}</td>
                <td style={{ textAlign: "left" }}>{num(l.expected)}</td>
                <td style={{ textAlign: "left" }}>{num(l.counted ?? l.expected)}</td>
                <td style={{ textAlign: "left", fontWeight: v === 0 ? 400 : 700 }}>{num(v)}</td>
              </tr>
            );
          })}
          <tr style={{ borderTop: "2px solid #000", fontWeight: 700 }}>
            <td style={{ padding: "3px 0" }}>{t("الإجمالي", "Total")}</td>
            <td style={{ textAlign: "left" }}>{num(totalExpected)}</td>
            <td style={{ textAlign: "left" }}>{num(totalCounted)}</td>
            <td style={{ textAlign: "left" }}>{num(totalVar)}</td>
          </tr>
        </tbody>
      </table>

      {!!counts.filter((c) => c.kind === "cash").length && (
        <div style={{ marginTop: 8 }}>
          <div style={{ fontWeight: 700, borderBottom: "1px solid #000", marginBottom: 3 }}>{t("تفصيل الفئات", "Cash denominations")}</div>
          <table style={{ width: "100%", fontSize: wide ? 12 : 10.5 }}>
            <tbody>
              {counts.filter((c) => c.kind === "cash").map((c, i) => (
                <tr key={i}><td>{num(c.denomination)} × {c.qty}</td><td style={{ textAlign: "left" }}>{num(c.amount)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!!moves.length && (
        <div style={{ marginTop: 8 }}>
          <div style={{ fontWeight: 700, borderBottom: "1px solid #000", marginBottom: 3 }}>{t("حركات الدرج", "Drawer movements")}</div>
          {moves.map((m) => (
            <div key={m.id} style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
              <span>{m.direction === "in" ? t("إيداع", "In") : t("سحب", "Out")} — {m.reason}</span>
              <span>{num(m.amount)}</span>
            </div>
          ))}
        </div>
      )}

      <div style={{ marginTop: 8, borderTop: "2px solid #000", paddingTop: 6 }}>
        <div style={{ display: "flex", justifyContent: "space-between" }}><span>{t("المسلّم للخزينة", "Handed to treasury")}</span><b>{num(sh.handed_cash)}</b></div>
        <div style={{ display: "flex", justifyContent: "space-between" }}><span>{t("عهدة الوردية القادمة", "Next float")}</span><b>{num(sh.float_next)}</b></div>
        {sh.note && <div style={{ marginTop: 4 }}>{t("ملاحظة", "Note")}: {sh.note}</div>}
        <div style={{ marginTop: 4 }}>{t("اعتماد", "Approved by")}: {sh.approved_by || "-"}</div>
      </div>

      <div style={{ marginTop: 14, display: "flex", justifyContent: "space-between", fontSize: 11 }}>
        <div>{t("توقيع الكاشير", "Cashier")}: ......................</div>
        <div>{t("توقيع المدير", "Manager")}: ......................</div>
      </div>
      <div style={{ marginTop: 8, textAlign: "center", fontSize: 10 }}>{t("طُبع", "Printed")}: {when(new Date().toISOString())}</div>
    </div>
  );
}
