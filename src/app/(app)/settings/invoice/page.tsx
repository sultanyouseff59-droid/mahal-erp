"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Page } from "@/components/ui";
import { InvoiceSheet } from "@/components/InvoiceSheet";
import { DEFAULT_DESIGN, InvoiceDesign, mergeDesign, setDesignCache } from "@/lib/invoiceDesign";

const SAMPLE = { title: "فاتورة بيع", number: "INV-000123", company: "My Company", date: new Date().toISOString(), customer: "عميل تجربة", customerPhone: "01000000000", vip: true, note: "ملاحظة تجريبية",
  lines: [{ name: "بنطلون جينز", color: "رمادي", size: "32", sku: "ST-002-SZ3-CL3", qty: 1, price: 1200, total: 1200 }, { name: "تيشيرت قطن", color: "ابيض", size: "M", sku: "TS-100", qty: 2, price: 250, total: 500 }],
  total: 1700, payments: [{ label: "نقدي", code: "cash", amount: 1700 }], footer: "شكراً لتعاملكم معنا" };

export default function InvoiceDesignPage() {
  const { t, can, toast, err } = useApp();
  const [d, setD] = useState<InvoiceDesign>(DEFAULT_DESIGN); const [loaded, setLoaded] = useState(false); const [busy, setBusy] = useState(false);
  const [shop, setShop] = useState(""); const [savedShop, setSavedShop] = useState(""); const [idBusy, setIdBusy] = useState(false);
  const [tagline, setTagline] = useState("");
  // زجاج الواجهة: شفافية + قوة تمويه — بيتحفظوا في الإعدادات وبيتطبقوا فورًا
  const [glassAlpha, setGlassAlpha] = useState(82);
  const [glassBlur, setGlassBlur] = useState(8);
  const [glassBusy, setGlassBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const editable = can("organization.update");
  useEffect(() => { api<any>("settings/invoice-design").then((r) => setD(mergeDesign(r?.design))).catch(() => {}).finally(() => setLoaded(true)); }, []);
  useEffect(() => { fetch("/api/branding", { cache: "no-store" }).then((r) => r.json()).then((b) => { setShop(b?.name || ""); setSavedShop(b?.name || ""); setTagline(b?.tagline || ""); }).catch(() => {}); }, []);
  const set = <K extends keyof InvoiceDesign>(k: K, v: InvoiceDesign[K]) => setD((x) => ({ ...x, [k]: v }));
  function pickLogo(f?: File) {
    if (!f) return;
    const img = new Image(); const url = URL.createObjectURL(f);
    img.onload = () => {
      const maxW = 600, sc = Math.min(1, maxW / img.width); const c = document.createElement("canvas"); c.width = Math.round(img.width * sc); c.height = Math.round(img.height * sc);
      c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height); set("logo", c.toDataURL("image/png")); URL.revokeObjectURL(url);
    };
    img.onerror = () => toast(t("الصورة مش مقروءة", "Could not read the image")); img.src = url;
  }
  async function saveIdentity() {
    setIdBusy(true);
    try {
      const nm = shop.trim();
      if (nm) await api<any>("settings/company-name", { method: "PUT", body: { name: nm, tagline: tagline.trim() } });
      const r = await api<any>("settings/invoice-design", { method: "PUT", body: { design: d } });
      setDesignCache(mergeDesign(r.design));
      setSavedShop(nm);
      toast(t("اتحفظ اسم المعرض واللوجو", "Shop name and logo saved"));
    } catch (e) { err(e); } finally { setIdBusy(false); }
  }
  async function save() {
    setBusy(true);
    try { const r = await api<any>("settings/invoice-design", { method: "PUT", body: { design: d } }); setDesignCache(mergeDesign(r.design)); toast(t("تم حفظ شكل الفاتورة", "Invoice design saved")); } catch (e) { err(e); } finally { setBusy(false); }
  }
  const Chk = ({ k, label }: { k: keyof InvoiceDesign; label: string }) => <label className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm font-bold"><input type="checkbox" data-d={k as string} disabled={!editable} checked={!!d[k]} onChange={(e) => set(k, e.target.checked as any)} />{label}</label>;
  const inp = "w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm";
  useEffect(() => {
    fetch("/api/proxy/settings/glass", { headers: { "x-mam-client": "web" }, cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((g) => { if (g) { setGlassAlpha(Number(g.glass_alpha ?? 82)); setGlassBlur(Number(g.glass_blur ?? 8)); } })
      .catch(() => {});
  }, []);

  const preview = (a: number, b: number) => {
    const st = document.documentElement.style;
    st.setProperty("--glass", String(a / 100));
    st.setProperty("--glass-blur", `${b}px`);
  };

  return (
    <Page title={t("شكل الفاتورة", "Invoice design")}>
      {!editable && <div className="mb-3 rounded-lg bg-warn/10 p-3 text-sm font-bold">{t("التعديل للمدير فقط.", "Only the administrator can change this.")}</div>}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,420px)_1fr]">
        <div className="space-y-4">
          <Card title={t("هوية المعرض (الاسم واللوجو)", "Shop identity (name and logo)")}>
            <div data-shop-identity className="space-y-3">
              <label className="block text-sm font-bold">{t("اسم المعرض", "Shop name")}
                <input className={inp} data-shop-name disabled={!editable} value={shop} onChange={(e) => setShop(e.target.value)} placeholder={t("مثال: معرض النور للسيارات", "e.g. Al Nour Motors")} />
              </label>
              <label className="block text-sm font-bold">{t("وصف تحت الاسم (اختياري)", "Tagline under the name (optional)")}
                <input className={inp} data-shop-tagline disabled={!editable} value={tagline} maxLength={60} onChange={(e) => setTagline(e.target.value)} placeholder={t("مثال: عربيات مضمونة وأسعار منافسة", "e.g. Trusted cars, fair prices")} />
                <span className="mt-1 block text-xs font-normal text-mute">{t("بيطبع تحت الاسم في تيكت الباركود وأول أي ورقة. لو فاضي، السطر ما يظهرش.", "Prints under the name on barcode labels and document headers. Empty means no line.")}</span>
              </label>
              <div className="flex items-center gap-3">
                {d.logo ? <img src={d.logo} alt="" data-shop-logo className="h-14 max-w-[140px] object-contain" /> : <span className="text-sm text-mute">{t("مفيش لوجو", "No logo")}</span>}
                <input ref={file} type="file" accept="image/*" data-logo-file className="hidden" onChange={(e) => pickLogo(e.target.files?.[0])} />
                <Btn size="sm" disabled={!editable} onClick={() => file.current?.click()}>{t("اختيار لوجو", "Choose logo")}</Btn>
                {d.logo && <Btn size="sm" kind="ghost" data-logo-remove disabled={!editable} onClick={() => set("logo", "")}>{t("شيل اللوجو", "Remove logo")}</Btn>}
              </div>
              {d.logo && <label className="block text-sm font-bold">{t("حجم اللوجو في الطباعة", "Logo size when printed")}: {d.logoH}<input type="range" min={24} max={140} value={d.logoH} disabled={!editable} onChange={(e) => set("logoH", Number(e.target.value))} className="w-full" /></label>}
              <div className="rounded-xl border border-line bg-bg p-3">
                <div className="mb-1 text-xs font-bold text-mute">{t("كده هيظهر في أول أي ورقة بتتطبع", "This is how it prints at the top of any document")}</div>
                <div data-shop-preview className="flex items-center gap-2" style={{ minHeight: 48 }}>
                  {d.logo ? <img src={d.logo} alt="" style={{ height: 44, width: "auto", maxWidth: 180, objectFit: "contain" }} /> : null}
                  <span className="flex flex-col">
                    {shop.trim() ? <span className="font-black" style={{ fontSize: 18 }}>{shop.trim()}</span> : <span className="text-sm text-mute">{t("اكتب اسم المعرض", "Type the shop name")}</span>}
                    {tagline.trim() ? <span style={{ fontSize: 11.5, color: "#555", fontWeight: 700 }}>{tagline.trim()}</span> : null}
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Btn data-shop-save disabled={!editable || idBusy} onClick={saveIdentity}>{t("حفظ الاسم واللوجو", "Save name and logo")}</Btn>
                <span className="text-xs text-mute">{t("بيظهروا في الفاتورة والعقد والملحق الداخلي وهيدر البرنامج وشاشة الدخول.", "They show on the invoice, the contract, the internal appendix, the app header and the login screen.")}</span>
              </div>
            </div>
          </Card>
          <Card title={t("زجاج الواجهة (شفافية وتمويه)", "Window glass (transparency and blur)")}>
            <p className="mb-3 text-[11.5px] font-bold text-mute">
              {t("الشفافية بتخلي البانلات توري الخلفية، والتمويه بيتم على صورة الخلفية مرة واحدة — عشان يفضل سريع.",
                 "Transparency lets panels show the wallpaper; the blur runs once on the background so it stays fast.")}
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <div className="mb-1 flex items-center justify-between text-[12px] font-bold">
                  <span>{t("شفافية الزجاج", "Glass transparency")}</span><span className="num">{glassAlpha}%</span></div>
                <input type="range" min={0} max={100} value={glassAlpha} data-glass-alpha className="w-full"
                  onChange={(e) => { const v = Number(e.target.value); setGlassAlpha(v); preview(v, glassBlur); }} />
              </div>
              <div>
                <div className="mb-1 flex items-center justify-between text-[12px] font-bold">
                  <span>{t("قوة التمويه", "Blur strength")}</span><span className="num">{glassBlur}</span></div>
                <input type="range" min={0} max={24} value={glassBlur} data-glass-blur className="w-full"
                  onChange={(e) => { const v = Number(e.target.value); setGlassBlur(v); preview(glassAlpha, v); }} />
              </div>
            </div>
            <div className="mt-3 flex items-center gap-2">
              <Btn disabled={glassBusy} data-glass-save onClick={async () => {
                setGlassBusy(true);
                try {
                  await api("settings/glass", { method: "PUT", body: { glass_alpha: glassAlpha, glass_blur: glassBlur } });
                  toast(t("اتحفظ شكل الزجاج", "Glass settings saved"));
                } catch (e) { err(e); } finally { setGlassBusy(false); }
              }}>{t("احفظ شكل الزجاج", "Save glass")}</Btn>
              <Btn kind="ghost" onClick={() => { setGlassAlpha(82); setGlassBlur(8); preview(82, 8); }}>{t("رجّع الافتراضي", "Reset")}</Btn>
            </div>
          </Card>

          <Card title={t("إيه اللي يظهر في الفاتورة", "What shows on the invoice")}>
            <div className="grid grid-cols-2 gap-2">
              <Chk k="showCompany" label={t("اسم الشركة", "Company name")} /><Chk k="showTitle" label={t("عنوان الفاتورة", "Invoice title")} />
              <Chk k="showNumber" label={t("رقم الفاتورة", "Invoice number")} /><Chk k="showDate" label={t("التاريخ", "Date")} />
              <Chk k="showVip" label={t("علامة عميل مميز VIP", "VIP mark")} /><Chk k="showCustomerName" label={t("اسم العميل", "Customer name")} /><Chk k="showCustomerPhone" label={t("تليفون العميل", "Customer phone")} />
              <Chk k="showCode" label={t("كود الصنف", "Item code")} /><Chk k="showColor" label={t("اللون", "Colour")} />
              <Chk k="showSize" label={t("المقاس", "Size")} /><Chk k="showNotes" label={t("الملاحظات (لو اتكتبت)", "Notes (if typed)")} />
              <Chk k="showPayment" label={t("طريقة الدفع", "Payment method")} /><Chk k="showFooter" label={t("الفوتر", "Footer")} />
              <Chk k="showBrand" label={t("شعار Mahal واسم المطور", "Mahal mark and developer")} /></div>
            <p className="mt-2 text-xs text-mute">{t("اسم العميل وتليفونه بيظهروا بس لو اتكتبوا في الفاتورة.", "Customer name and phone only print when entered on the invoice.")}</p>
          </Card>
          <Card title={t("نصوص تقدر تعدلها", "Editable texts")}>
            <div className="space-y-3">
              <label className="block text-sm font-bold">{t("اسم يظهر بدل اسم الشركة (اختياري)", "Name shown instead of the company name (optional)")}<input className={inp} data-d="companyName" disabled={!editable} value={d.companyName} onChange={(e) => set("companyName", e.target.value)} /></label>
              <label className="block text-sm font-bold">{t("سطور تحت الاسم (عنوان، تليفونات...)", "Lines under the name (address, phones...)")}<textarea rows={3} className={inp} data-d="headerExtra" disabled={!editable} value={d.headerExtra} onChange={(e) => set("headerExtra", e.target.value)} /></label>
              <label className="block text-sm font-bold">{t("جملة الفوتر (بدل شكراً لتعاملكم معنا)", "Footer sentence (instead of the thank-you)")}<input className={inp} data-d="footerText" disabled={!editable} value={d.footerText} onChange={(e) => set("footerText", e.target.value)} /></label>
              <label className="block text-sm font-bold">{t("إضافات في آخر الفاتورة (سياسة الاستبدال...)", "Extra text at the bottom (return policy...)")}<textarea rows={3} className={inp} data-d="extraText" disabled={!editable} value={d.extraText} onChange={(e) => set("extraText", e.target.value)} /></label>
              <label className="block text-sm font-bold">{t("حجم الخط", "Text size")}<select className={inp} data-d="fontScale" disabled={!editable} value={d.fontScale} onChange={(e) => set("fontScale", Number(e.target.value))}><option value={0.9}>{t("صغير", "Small")}</option><option value={1}>{t("عادي", "Normal")}</option><option value={1.15}>{t("كبير", "Large")}</option></select></label></div>
          </Card>
          <div className="flex gap-2"><Btn disabled={!editable || busy || !loaded} data-save-design onClick={save}>{t("حفظ", "Save")}</Btn>
            <Btn kind="ghost" disabled={!editable} onClick={() => setD(DEFAULT_DESIGN)}>{t("رجّع الأصلي", "Reset to default")}</Btn></div>
        </div>
        <div className="rounded-xl border border-line bg-white p-2 text-black" data-preview><div className="mb-2 text-center text-xs text-neutral-500">{t("معاينة (بيانات تجريبية)", "Preview (sample data)")}</div>
          <div style={{ transform: "scale(.9)", transformOrigin: "top center" }}><InvoiceSheet d={{ ...SAMPLE, company: shop.trim() || SAMPLE.company } as any} design={d} /></div></div>
      </div>
    </Page>);
}
