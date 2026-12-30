"use client";
export class ApiError extends Error { status: number; constructor(m: string, s: number) { super(m); this.status = s; } }

function detail(d: unknown): string {
  if (d && typeof d === "object" && "detail" in d) {
    const x = (d as { detail: unknown }).detail;
    if (typeof x === "string") return x;
    if (Array.isArray(x)) return x.map((i) => (i && typeof i === "object" && "msg" in i ? String((i as { msg: unknown }).msg) : "")).filter(Boolean).join("; ");
  }
  return "";
}
const KNOWN: [RegExp, string][] = [
  [/Backend unreachable/i, "تعذر الاتصال بالنظام. أعد المحاولة بعد لحظات."],
  [/Not authenticated|Invalid or expired/i, "انتهت الجلسة. سجّل الدخول من جديد."],
  [/Missing permission/i, "ليس لديك صلاحية لهذا الإجراء."],
  [/Incorrect|Invalid credentials|Bad credentials/i, "اسم المستخدم أو كلمة المرور غير صحيحة."],
  [/already belongs to another item/i, "هذا الباركود مستخدم لصنف آخر."],
  [/min_price cannot be above retail_price/i, "أقل سعر لا يمكن أن يزيد عن السعر الأعلى."],
  [/Insufficient stock|not enough stock/i, "الكمية المتاحة في المخزن لا تكفي."],
  [/need a supplier|needs a supplier/i, "الدفع الجزئي يحتاج اختيار مورد."],
  [/customer_id required|need a customer|needs a customer/i, "البيع الآجل يحتاج اختيار عميل."],
];
/** سبب واضح لكل رمز حالة لما الباك اند يبعت جسم فاضي: «حصل خطأ غير متوقع» مش معلومة. */
const BY_STATUS: Record<number, string> = {
  400: "الطلب فيه بيانات ناقصة أو غير صحيحة.",
  403: "ليس لديك صلاحية لهذا الإجراء.",
  404: "العنصر المطلوب غير موجود (ممكن يكون اتحذف أو لسه ما اتعملش).",
  409: "النظام رفض العملية لأن حالة البيانات مش مسموحة دلوقتي — راجع الشاشة قبل ما تعيد.",
  422: "البيانات مش مقبولة: راجع القيم المدخلة.",
  500: "خطأ في السيرفر — التفاصيل في سجل النظام.",
  502: "تعذر الاتصال بالنظام. أعد المحاولة بعد لحظات.",
};
export function friendly(e: unknown): string {
  const m = (e instanceof Error ? e.message : String(e)).trim();
  const status = (e as { status?: number } | null)?.status;
  if (!m || /^Error \d{3}$/.test(m)) {
    if (status && BY_STATUS[status]) return `${BY_STATUS[status]} (${status})`;
    return "حدث خطأ غير متوقع — جرّب تاني، ولو اتكرر ابعتلي وقت العملية.";
  }
  for (const [re, t] of KNOWN) if (re.test(m)) return t;
  // رسالة من غير أي حرف عربي = رسالة تقنية بالإنجليزي. بنقدّمها بالعربي وبنحط السبب زي ما هو،
  // عشان المستخدم يفهم إن فيه سبب مش «حصل خطأ غير متوقع» ولا إنجليزي لوحده.
  if (!/[\u0600-\u06FF]/.test(m)) return `مش قادر أكمّل العملية — السبب: ${m}`;
  return m;
}

// كاش لكل قراءة: الشاشة بتفتح بالبيانات اللي عندها فورًا، والباك اند بيحدّثها في الخلفية.
// أي كتابة (POST/PUT/DELETE) بتفضّي الكاش كله، فمفيش بيانات قديمة بعد أي إجراء.
const FRESH_MS = 10000;      // لحد ١٠ ثواني: البيانات تعتبر طازة، مفيش نداء شبكة خالص
const STALE_MS = 300000;     // لحد ٥ دقايق: بنعرض الكاش فورًا وبنحدّث في الخلفية
const CACHE_OK = /.*/;
const cache = new Map<string, { t: number; v: string }>();
export const DATA_EVENT = "mam:data-refreshed";

function revalidate(ckey: string, url: string) {
  if (typeof window === "undefined") return;
  fetch(url, { cache: "no-store", headers: { "x-mam-client": "web" } })
    .then((r) => (r.ok ? r.text() : ""))
    .then((text) => {
      const old = cache.get(ckey);
      if (!text || (old && old.v === text)) return;
      cache.set(ckey, { t: Date.now(), v: text });
      window.dispatchEvent(new Event(DATA_EVENT));   // الشاشات المفتوحة بتحدّث نفسها بهدوء
    })
    .catch(() => {});
}
export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; headers?: Record<string, string>; query?: Record<string, string | number | undefined | null> } = {}): Promise<T> {
  const q = opts.query ? Object.entries(opts.query).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&") : "";
  const method = opts.method ?? "GET";
  const ckey = `${path}?${q}`;
  if (method === "GET") {
    const c = cache.get(ckey);
    if (c) {
      const age = Date.now() - c.t;
      if (age < FRESH_MS) return JSON.parse(c.v) as T;
      if (age < STALE_MS) {
        revalidate(ckey, `/api/proxy/${path}${q ? "?" + q : ""}`);
        return JSON.parse(c.v) as T;
      }
    }
  } else { cache.clear(); }
  // أي قراءة بتفشل لازم تبان: بنبلّغ الشريط العام (ReadErrorBanner) بأي خطأ قراءة،
  // عشان مفيش شاشة تعرض صفر أو «مفيش بيانات» لما القراءة نفسها فشلت.
  const reportRead = (m: string) => {
    if (typeof window === "undefined" || method !== "GET") return;
    try { window.dispatchEvent(new CustomEvent("mam:read-error", { detail: m })); } catch { /* ignore */ }
  };
  const doFetch = () => fetch(`/api/proxy/${path}${q ? "?" + q : ""}`, { method, cache: "no-store",
    headers: { "x-mam-client": "web", ...(opts.headers ?? {}), ...(opts.body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  // أول ثواني بعد أي إعادة تشغيل للسيرفر القراءة ممكن ترجع 500 وهي لسه بتجهز. بدل ما الشاشة
  // توري شريط أحمر على المستخدم أول ما يفتح البرنامج الصبح، بنعيد المحاولة مرتين بهدوء
  // (٣٥٠ مللي ثم ٩٠٠) قبل ما نعتبره خطأ حقيقي. إعادة المحاولة للقراءة بس — مش للكتابة.
  let res = await doFetch();
  if (method === "GET" && [500, 502, 503, 504].includes(res.status)) {
    for (const wait of [350, 900]) {
      await new Promise((r) => setTimeout(r, wait));
      res = await doFetch();
      if (![500, 502, 503, 504].includes(res.status)) break;
    }
  }
  // The phone scanner page is opened without a session on purpose (it proves itself with the
  // pairing token), so a 401 there must never bounce the phone to the desktop login screen.
  if (res.status === 401 && typeof window !== "undefined"
      && !location.pathname.startsWith("/login") && !location.pathname.startsWith("/scan")) { location.href = "/login"; }
  if (res.status === 204) return null as T;
  const text = await res.text();
  let data: any = null; try { data = text ? JSON.parse(text) : null; } catch {}
  if (!res.ok) { const msg = detail(data) || `Error ${res.status}`; reportRead(msg); throw new ApiError(msg, res.status); }
  if (method === "GET" && text) cache.set(ckey, { t: Date.now(), v: text });
  return data as T;
}

export async function download(path: string, filename: string, query?: Record<string, string | number | undefined>) {
  const q = query ? "?" + Object.entries(query).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&") : "";
  const res = await fetch(`/api/proxy/${path}${q}`, { headers: { "x-mam-client": "web" }, cache: "no-store" });
  if (!res.ok) { let d: any = null; try { d = await res.json(); } catch {} throw new ApiError(detail(d) || "تعذر التنزيل", res.status); }
  const blob = await res.blob();
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
