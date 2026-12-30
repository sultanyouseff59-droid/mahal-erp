/* صفحة العربية العامة: يفتحها أي موبايل من الـQR على الملصق — من غير حساب ومن غير تسجيل دخول.
   سعر البيع والمواصفات والصور بس: مفيش سعر شراء ولا تكلفة ولا أي رقم داخلي. */
type Car = {
  found: boolean; code?: string; brand?: string | null; model?: string | null; trim?: string | null;
  year?: number | null; color?: string | null; odometer_km?: number | null; gearbox?: string | null;
  fuel?: string | null; engine_cc?: number | null; price?: number | null; status?: string;
  status_ar?: string; photos?: string[];
};

const num = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : new Intl.NumberFormat("en-US").format(v);

async function load(code: string): Promise<Car | null> {
  const base = process.env.API_INTERNAL_URL || "http://127.0.0.1:8031";
  try {
    const r = await fetch(`${base}/api/v1/public/cars/${encodeURIComponent(code)}`, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as Car;
  } catch {
    return null;
  }
}

export default async function PublicCarPage({ params }: { params: { code: string } }) {
  const code = decodeURIComponent(params.code || "");
  const car = await load(code);
  const shell = "min-h-screen bg-[#0f1116] px-4 py-6 text-[#f4f5f7]";
  if (!car || !car.found) {
    return (
      <main dir="rtl" className={shell} data-public-car="missing">
        <div className="mx-auto max-w-md rounded-2xl border border-[#2a2f3a] bg-[#161a21] p-6 text-center">
          <div className="text-2xl font-black">العربية مش موجودة</div>
          <p className="mt-2 text-sm text-[#9aa3b2]">الكود اللي في الملصق مش مربوط بعربية في المعرض. لو الملصق قديم، اسأل المعرض عن العربية.</p>
          <p className="mt-3 text-xs text-[#6b7484]" dir="ltr">{code}</p>
        </div>
      </main>
    );
  }
  const title = [car.brand, car.model, car.trim].filter(Boolean).join(" ") || car.code || "";
  return (
    <main dir="rtl" className={shell} data-public-car="found">
      <div className="mx-auto max-w-md space-y-4">
        <div className="rounded-2xl border border-[#2a2f3a] bg-[#161a21] p-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h1 className="text-xl font-black leading-tight">{title}</h1>
              <div className="mt-1 text-sm text-[#9aa3b2]">{car.year ? `موديل ${car.year}` : ""}{car.color ? ` · ${car.color}` : ""}</div>
            </div>
            <span className="shrink-0 rounded-lg bg-[#1f2630] px-2.5 py-1 text-xs font-bold text-[#f59e0b]">{car.status_ar}</span>
          </div>
          {car.price ? <div className="mt-3 text-3xl font-black text-[#f59e0b]">{num(car.price)} <span className="text-base">ج.م</span></div> : null}
        </div>

        {(car.photos ?? []).length > 0 ? (
          <div className="space-y-2" data-public-photos>
            {(car.photos ?? []).map((src, i) => (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img key={i} src={src} alt={`${title} ${i + 1}`} className="w-full rounded-2xl border border-[#2a2f3a] object-cover" />
            ))}
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-[#2a2f3a] p-6 text-center text-sm text-[#9aa3b2]">مفيش صور للعربية دي</div>
        )}

        <div className="rounded-2xl border border-[#2a2f3a] bg-[#161a21] p-4">
          <h2 className="mb-2 text-sm font-black">المواصفات</h2>
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            {[["الماركة", car.brand], ["الموديل", car.model], ["السنة", car.year], ["اللون", car.color],
              ["العداد", car.odometer_km === null || car.odometer_km === undefined ? null : `${num(car.odometer_km)} كم`],
              ["الفتيس", car.gearbox], ["الوقود", car.fuel],
              ["سعة الموتور", car.engine_cc ? `${car.engine_cc} سي سي` : null],
              ["الحالة", car.status_ar], ["الكود", car.code]].map(([k, v]) => (
              <div key={String(k)} className="flex flex-col">
                <dt className="text-[11px] font-bold text-[#9aa3b2]">{k}</dt>
                <dd className="font-bold">{(v === null || v === undefined || v === "") ? "—" : String(v)}</dd>
              </div>
            ))}
          </dl>
        </div>

        <p className="pb-4 text-center text-[11px] text-[#6b7484]">معرض محل · الصور والمواصفات من ملف العربية</p>
      </div>
    </main>
  );
}
