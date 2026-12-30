"use client";
// ملصقات العربيات: ملصق لكل عربية فيه QR بكود العربية واللوحة مطبوعة تحته.
// الموبايل بيقرا الكود ده في وضع «جرد العربيات» فيعلّمها معدودة — مفيش كتابة يدوية.
// الصفحة بتطبع من المتصفح مباشرة (مفيش خدمة برّه)، وبتشتغل للعربية الواحدة أو للقايمة كلها.
import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { api } from "@/lib/api";

type Car = { id: number; code?: string | null; name?: string | null; plate_no?: string | null;
  chassis_no?: string | null; model_year?: number | null };

export default function CarsLabelPrint() {
  const [cars, setCars] = useState<Car[]>([]);
  const [qr, setQr] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState("");
  const [zoom, setZoom] = useState(1);   // على الشاشة بس: الشيت بمقاس الورق الحقيقي ومكبّر ليملا العرض

  useEffect(() => {
    (async () => {
      try {
        const qs = new URLSearchParams(window.location.search);
        const ids = (qs.get("ids") || "").split(",").map((s) => parseInt(s, 10)).filter((n) => n > 0);
        let list: Car[] = [];
        // مسار ملف العربية هو cars/vehicles/{id}. لو الاختيار فاضي بنجيب القايمة كلها.
        if (ids.length) {
          const rows = await Promise.all(ids.map((id) => api<any>(`cars/vehicles/${id}`).catch(() => null)));
          list = rows.filter(Boolean).map((v: any) => ({ id: v.product_id ?? v.id, code: v.code, name: v.name,
            plate_no: v.plate_no, chassis_no: v.chassis_no, model_year: v.model_year }));
          if (!list.length) {   // لو ملف عربية واحدة وقع، منسيبش الشاشة فاضية — بنقرا القايمة ونفلتر
            const r = await api<any>("cars/vehicles").catch(() => null);
            const all = Array.isArray(r) ? r : (r?.vehicles ?? r?.items ?? []);
            const want = new Set(ids);
            list = all.filter((v: any) => want.has(v.product_id ?? v.id)).map((v: any) => ({
              id: v.product_id ?? v.id, code: v.code, name: v.name, plate_no: v.plate_no,
              chassis_no: v.chassis_no, model_year: v.model_year }));
          }
        } else {
          const r = await api<any>("cars/vehicles");
          const rows = Array.isArray(r) ? r : (r?.vehicles ?? r?.items ?? []);
          list = rows.map((v: any) => ({ id: v.product_id ?? v.id, code: v.code, name: v.name,
            plate_no: v.plate_no, chassis_no: v.chassis_no, model_year: v.model_year }));
        }
        list = list.filter((c) => c && (c.code || c.id));
        setCars(list);
        // الـQR بيشيل لينك صفحة العربية العامة (يفتحها أي كاميرا موبايل من غير تطبيق ولا حساب)،
        // وعنوان الشبكة هو اللي بيتطبع — اللينك لازم يشتغل من الموبايل مش من اللابتوب.
        let base = "";
        try {
          const share = await api<{ url?: string }>("desktop/lan-share");
          base = String(share?.url || "").replace(/\/+$/, "").replace(/\/login$/, "");
        } catch { base = ""; }
        if (!base && typeof window !== "undefined") base = window.location.origin;
        const map: Record<number, string> = {};
        for (const c of list) {
          try {
            const link = `${base}/c/${encodeURIComponent(String(c.code || c.id))}`;
            map[c.id] = await QRCode.toDataURL(link, { margin: 0, width: 260, errorCorrectionLevel: "M" });
          } catch {}
        }
        setQr(map);
        if (!list.length) setMsg(ids.length ? "مفيش عربيات بالاختيار ده — ارجع للقايمة واختار عربيات تاني."
                                            : "مفيش عربيات في المعرض تطبع لها ملصق لسه.");
      } catch (e: any) {
        setMsg(e?.message || "تعذر تحميل العربيات");
      }
    })();
  }, []);

  useEffect(() => {
    const fit = () => setZoom(Math.min(1.7, Math.max(0.35, (window.innerWidth - 28) / 794)));  // 210mm ≈ 794px
    fit(); window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  const print = () => window.print();

  return (
    <div dir="rtl" data-cars-label-sheet style={{ minHeight: "100vh", background: "#fff", color: "#000", padding: "6mm 6mm 0" }}>
      <style>{`
        html, body { background: #fff !important; }
        [data-cars-label-sheet], [data-cars-label-sheet] * { color: #000 !important; }
        [data-car-label] .cl-name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        [data-car-label] .cl-plate { unicode-bidi: plaintext; white-space: nowrap; }
        [data-cars-label-sheet] button { color: #fff !important; background: #111 !important; border-radius: 6px; }
        @media print { @page { margin: 6mm; } .no-print { display: none !important; } }
        /* المعاينة على الشاشة بمقاس الورق الحقيقي ومكبّرة لتملا العرض — الطباعة بتفضل بالمليمتر */
        @media screen { [data-label-fit] { transform: scale(var(--fit)); transform-origin: top right; } }
        @media print { [data-label-fit] { transform: none !important; } }
      `}</style>
      <div className="mb-3 flex items-center gap-3 print:hidden">
        <button onClick={print} className="rounded-lg bg-black px-4 py-2 text-sm font-bold text-white">طباعة</button>
        <span className="text-sm text-neutral-600">{cars.length ? `${cars.length} ملصق` : ""} {msg}</span>
      </div>
      <div data-label-fit style={{ ["--fit" as any]: zoom, width: "210mm" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 62mm)", justifyContent: "space-between",
                    columnGap: "6mm", rowGap: "4mm", width: "198mm" }}>
        {cars.map((c) => (
          <div key={c.id} data-car-label
            style={{ width: "62mm", height: "40mm", border: "0.3mm dashed #999", borderRadius: "2mm",
              padding: "2mm", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "space-between", overflow: "hidden" }}>
            <div className="cl-name" style={{ fontSize: "8pt", fontWeight: 800, textAlign: "center", lineHeight: "4mm", height: "4mm", width: "100%" }}>
              {c.name || "عربية"}
            </div>
            {qr[c.id]
              ? <img src={qr[c.id]} alt={c.code || ""} style={{ width: "17mm", height: "17mm" }} />
              : <div style={{ width: "17mm", height: "17mm", border: "0.2mm solid #ccc" }} />}
            {c.plate_no && <div className="cl-plate" style={{ fontSize: "12pt", fontWeight: 900, letterSpacing: "0.5pt" }}>{c.plate_no}</div>}
            <div style={{ fontSize: "7pt", color: "#444", direction: "ltr" }}>{c.code || ""}{c.model_year ? ` · ${c.model_year}` : ""}</div>
          </div>
        ))}
      </div>
      </div>
    </div>
  );
}
