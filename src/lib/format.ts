const nf = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
/* A minus in an Arabic right-to-left line drifts to the wrong side of the digits ("120-"). A leading
   left-to-right mark keeps it where a reader expects it: -120. */
const signed = (s: string) => (s.startsWith("-") ? "\u200e" + s : s);
/* null مش صفر: لما الـAPI بيرجّع null (صلاحية مش سامحة بالرقم) بنعرض شرطة، مش 0.
   ده بيمنع إن الشاشة توريه «0.00» وهو مش مسموح له يشوف الرقم أصلاً. */
export const num = (v: unknown) => (v === null || v === undefined ? "—" : signed(nf.format(Number(v))));
const mf = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const money = (v: unknown) => (v === null || v === undefined ? "—" : signed(mf.format(Number(v))));
/* الجنيه المصري مش محتاج كسور: 397,900 مش 397,900.00 — في شاشات العربيات (والمالية عمومًا). */
const mi = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
export const moneyInt = (v: unknown) => (v === null || v === undefined ? "—" : signed(mi.format(Number(v))));
// يوم/شهر/سنة بأرقام لاتينية في كل البرنامج. toLocaleDateString كان بيعتمد على لغة الجهاز،
// فطلعت 12/24/2026 على ويندوز الإنجليزي واسم الشهر العربي على جهاز تاني. الرقم الثابت أوضح لمحل مصري.
const p2 = (x: number) => String(x).padStart(2, "0");
const dmy = (d: Date) => `${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()}`;
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;
/** تاريخ ووقت: 24/12/2026 14:05. للسجلات اللي فيها وقت. */
export const dt = (s?: string | null) => {
  if (!s) return "";
  if (DATE_ONLY.test(s)) { const [y, m, d] = s.split("-"); return `${d}/${m}/${y}`; }
  const d = new Date(s); return isNaN(+d) ? s : `${dmy(d)} ${p2(d.getHours())}:${p2(d.getMinutes())}`;
};
/** تاريخ بس: 24/12/2026. */
export const day = (s?: string | null) => {
  if (!s) return "";
  if (DATE_ONLY.test(s)) { const [y, m, d] = s.split("-"); return `${d}/${m}/${y}`; }
  const d = new Date(s); return isNaN(+d) ? s : dmy(d);
};

/** The shop's own calendar day as YYYY-MM-DD on this device's clock. Never UTC: at 01:00 in Cairo
 *  a UTC date still says yesterday, and the cashier would see yesterday on the date box. */
export const dayLocal = (d: Date = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const today = () => dayLocal();
/** The shop day a stored UTC timestamp falls on, read on this device's clock. */
export const dayOf = (iso?: string | null) => {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(+d) ? "" : dayLocal(d);
};
export const n = (v: unknown) => { const x = Number(String(v ?? "").replace(/,/g, "")); return isFinite(x) ? x : 0; };
/** Western digits for anything typed with Arabic-Indic digits (scanner and keyboard safe). */
export const latinDigits = (s: string) => s.replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d))).replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)));
