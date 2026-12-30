"use client";
/* كروت الرئيسية حسب نوع النشاط.
   الإعداد جاي من السيرفر (GET /industry) وبيقول الكارت إيه وشكله، والأرقام جاية معاه من
   home_cards.py — الشاشة هنا بترسم بس. نوع مالوش كروت (تجزئة عام) بيرجع فاضي، وساعتها
   الصفحة بتعرض الكروت الثابتة القديمة زي ما هي. */
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useAsync } from "@/components/ui";

type Row = { title: string; sub?: string; value: string; tone?: string };
type Item = { label: string; tone?: string };
type Shortcut = { label: string; icon: string };
type Card = {
  key: string; kind: string; label_ar: string; label_en: string; href: string; icon: string;
  span?: number; rows?: number; accent?: boolean; items?: Shortcut[];
  data?: { value?: string; unit?: string; hint?: string; tone?: string; money?: boolean; rows?: Row[];
    footer?: string; items?: Item[] | Shortcut[]; note?: string };
};
type Bundle = { type: string; name_ar: string; name_en: string; cards: Card[] };

/** نفس أيقونات الرئيسية (خط رفيع، نفس الوزن) — مش مجموعة أيقونات جديدة. */
const IC: Record<string, string> = {
  cart: "M3 4h2l2.4 11h10.2L20 7H6M9 20a1 1 0 100-2 1 1 0 000 2zm8 0a1 1 0 100-2 1 1 0 000 2z",
  coin: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v10M9.5 9.5C9.5 8.5 11 8 12 8s2.5.5 2.5 1.5S13 11 12 11s-2.5.8-2.5 1.8S11 15 12 15s2.5-.5 2.5-1.5",
  alert: "M12 4l9 16H3zM12 10v4M12 17v.5",
  doc: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h6",
  chart: "M4 20h16M7 16V9m5 7V5m5 11v-4",
  stock: "M4 20V10m6 10V4m6 16v-7m5 7H3",
  swap: "M4 8h13l-3-3M20 16H7l3 3",
  box: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10",
  car: "M4 16v3h3v-3M17 16v3h3v-3M3 16h18v-4l-2-5H5l-2 5v4zM6.5 13h.01M17.5 13h.01",
  clip: "M9 4h6v3H9zM7 6H5v15h14V6h-2M9 13l2 2 4-4",
  truck: "M3 6h11v10H3zM14 9h4l3 3v4h-7M7 19a2 2 0 100-4 2 2 0 000 4zm10 0a2 2 0 100-4 2 2 0 000 4z",
  wallet: "M3 7a2 2 0 012-2h13v4M3 7v11a2 2 0 002 2h15V9H5a2 2 0 01-2-2zM16 14h2",
  gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 00-2-1.2L14.2 3h-4l-.4 2.6a7 7 0 00-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 000 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 002 1.2l.4 2.6h4l.4-2.6a7 7 0 002-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z",
  arrow: "M10 6l-6 6 6 6M4 12h16",
};

const TONE: Record<string, string> = { up: "text-ok", bad: "text-bad", warn: "text-warn", flat: "text-mute" };
const SPAN: Record<number, string> = {
  3: "col-span-12 sm:col-span-6 lg:col-span-3",
  4: "col-span-12 sm:col-span-6 lg:col-span-4",
  5: "col-span-12 lg:col-span-5",
  6: "col-span-12 lg:col-span-6",
};

function Ic({ name, className = "h-[17px] w-[17px]" }: { name: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth={1.9}
      strokeLinecap="round" strokeLinejoin="round"><path d={IC[name] ?? IC.box} /></svg>
  );
}

function Head({ card, label }: { card: Card; label: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="grid h-7 w-7 shrink-0 place-items-center rounded-[9px] bg-accent/12 text-accent">
        <Ic name={card.icon} />
      </span>
      <span className="min-w-0 truncate text-[12px] font-bold text-mute">{label}</span>
    </div>
  );
}

/** كارت مالوش أي قيمة حقيقية (كل أرقامه صفر/فاضي ومفيش صفوف) ميتعرضش خالص:
 *  الصف اللي كان فيه خمس كروت كلها ٠ كان بياخد مساحة وبيوحّش الشاشة. */
export function isBlankCard(card: Card): boolean {
  const d = card.data ?? {};
  const rows = Array.isArray(d.rows) ? d.rows : [];
  // كارت الاختصارات بياخد عناصره من card.items لو data.items فاضية — ما يتشالش بالغلط
  const items = Array.isArray(d.items) ? d.items : (Array.isArray(card.items) ? card.items : []);
  if (rows.length || items.length) {
    const rowsZero = rows.length > 0 && rows.every((r: any) => Number(String(r?.value ?? "").replace(/[^\d.-]/g, "")) === 0);
    if (!rowsZero) return false;
  }
  const raw = String(d.value ?? "").trim();
  if (!raw) return rows.length === 0 && items.length === 0;
  const nv = Number(raw.replace(/[^\d.-]/g, ""));
  return isFinite(nv) && nv === 0;
}

export default function IndustryCards({ bundle, part = "all", keys }: { bundle: Bundle; part?: "all" | "stats" | "rest"; keys?: string[] }) {
  const { t, lang, err } = useApp();
  const ar = lang === "ar";
  const cards = (bundle?.cards ?? []).filter((c) => {
    // كارت قايمة أو شرائح من غير أي صف: مش بنعرض بانل فاضي
    if (c.kind === "list" || c.kind === "chips") {
      const rows = (c.data?.rows ?? []) as unknown[];
      const items = (c.data?.items ?? []) as unknown[];
      return rows.length > 0 || items.length > 0;
    }
    return true;
  });
  // الكروت المالية بتتفتح بباسوورد الإدارة، والفتح للجلسة دي بس (في الذاكرة، مش محفوظ).
  const [unlocked, setUnlocked] = useState<Record<string, any>>({});
  const [ask, setAsk] = useState<string | null>(null);
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  if (!cards.length) return null;
  /* الشريط الرفيع: ٣ أرقام بس — لو الصفحة حددت مفاتيحها نمشي عليها بالترتيب،
     وإلا أول ٣ كروت رقمية. الباقي (محجوزة، في الترميم...) بينزل مع باقي الكروت تحت الشارت. */
  const numeric = cards.filter((c) => !isBlankCard(c) && (c.kind === "stat" || c.kind === "money"));
  const strip = (keys?.length
    ? keys.map((k) => cards.find((c) => c.key === k)).filter(Boolean)      // حتى لو الرقم صفر: الكارت مكانه ثابت
    : numeric.slice(0, 3)) as Card[];
  const shown = part === "all" ? cards.filter((c) => !isBlankCard(c))
    : part === "stats" ? strip
    : cards.filter((c) => !isBlankCard(c) && !strip.some((s2) => s2.key === c.key));
  const openCard = async () => {
    setBusy(true);
    try {
      const r = await api<{ cards: Record<string, any> }>("industry/unlock", { method: "POST", body: { password: pw } });
      setUnlocked((u) => ({ ...u, ...(r?.cards ?? {}) }));
      setAsk(null); setPw("");
    } catch (e) { err(e); } finally { setBusy(false); }
  };

  const label = (c: Card) => (ar ? c.label_ar : c.label_en);
  /* رقم الكارت بيصغّر لوحده لما يطول: «رأس المال المحبوس» بأرقام بالملايين كان بيطلع بره
     حدود الكارت ويتقص من الجناب. الحساب بالطول مش بالعرض لأن الخط واحد في كل الكروت. */
  const fitSize = (v: unknown, big: number) => {
    const n = String(v ?? "").length;
    if (n <= 6) return big;
    if (n <= 8) return big - 2;
    if (n <= 10) return big - 4;
    if (n <= 13) return big - 6;
    return Math.max(10, big - 7);
  };

  return (
    /* auto-fit + stretch: الكروت بتتوزّع على العرض كله بأعمدة متساوية وارتفاع واحد في الصف،
       ومفيش كارت بينزل لوحده تحت ويسب مستطيل فاضي (رأس المال المحبوس كان بيعمل كده). */
    <section data-industry-cards={bundle.type}
      className={part === "stats" ? "flex w-full gap-2" : "flex w-full flex-wrap gap-2"}>
      {shown
        .map((card) => {
        const locked = card.data?.money === false && !unlocked[card.key];
        const d: NonNullable<Card["data"]> = locked
          ? { ...(card.data ?? {}), value: "—", unit: undefined }
          : ((unlocked[card.key] ?? card.data ?? {}) as NonNullable<Card["data"]>);
        // أعمدة متساوية: كل كارت عمود واحد، فمفيش فتحات ولا كروت بعرض مختلف
        // justify-between: الكارت الطويل بيوزّع محتواه (رقم فوق، سطر تحت) بدل ما يفضل فاضي من تحت
        const shell = part === "stats"
          ? `flex min-h-[62px] min-w-0 flex-1 flex-col justify-center gap-0.5 rounded-[14px] border bg-panel px-2.5 py-1.5 ${card.accent ? "border-accent/35" : "border-line"}`
          : String(part) === "__unused"
          // min-h مش h: الكارت اللي فيه رقم طويل + سطر تحت كان ارتفاعه 56px ثابت، فالسطر كان
          // بينزل تحت حد الكارت والاسم بيطلع فوقه. الارتفاع بيتمدد لللي محتاجه والصف كله بيتساوى.
          ? `flex min-h-[56px] flex-col justify-center gap-0.5 rounded-[14px] border bg-panel px-2.5 py-1.5 ${card.accent ? "border-accent/35" : "border-line"}`
          : `flex h-full min-h-[86px] flex-1 basis-[260px] flex-col justify-between gap-1 rounded-[16px] border bg-panel px-2.5 py-2 ${card.accent ? "border-accent/35" : "border-line"}`;
        const inner = (() => {
          switch (card.kind) {
            case "stat":
              // الأيقونة في آخر الكارت الشمال، والنص والرقم على اليمين — الكارت متوازن مش نصه فاضي
              return (
                <div className="relative flex flex-1 flex-col justify-between">
                  <span className="absolute end-0 top-0 grid h-5 w-5 place-items-center rounded-[7px] bg-accent/12 text-accent"><Ic name={card.icon} className="h-[12px] w-[12px]" /></span>
                  <div className="truncate pe-7 text-[10px] font-bold leading-[1.35] text-mute">{label(card)}</div>
                  <div className="mt-1 flex min-w-0 items-baseline gap-1.5">
                    <span className="num min-w-0 overflow-hidden text-ellipsis whitespace-nowrap font-black leading-none"
                      style={{ fontSize: fitSize(d.value, 18) }} dir="auto">{d.value ?? "—"}</span>
                    {locked && (
                      <button type="button" data-card-lock={card.key} onClick={() => { setAsk(card.key); setPw(""); }}
                        className="ms-1 rounded-md px-1 text-[13px] text-mute hover:text-accent" title={t("مقفول — باسوورد الإدارة", "Locked - management password")}>🔒</button>
                    )}
                    {d.unit ? <span className="text-[10.5px] font-bold text-mute">{d.unit}</span> : null}
                  </div>
                  {d.hint ? <div className={`truncate text-[8.5px] font-bold leading-[1.35] ${TONE[d.tone ?? "flat"]}`} dir="auto">{d.hint}</div> : null}
                </div>
              );
            case "list":
              return (
                <>
                  <Head card={card} label={label(card)} />
                  <div className="flex flex-1 flex-col">
                    {(d.rows ?? []).length === 0 && !d.footer ? (
                      <div className="py-1 text-[11px] font-bold text-mute">{t("مفيش حاجة دلوقتي", "Nothing right now")}</div>
                    ) : null}
                    {(d.rows ?? []).slice(0, 2).map((r, i) => (
                      <div key={i} className="flex items-center justify-between gap-2 border-b border-line/60 py-[3px] last:border-0">
                        <span className="min-w-0">
                          <span className="block truncate text-[11px] font-bold text-ink">{r.title}</span>
                          {r.sub ? <span className="block truncate text-[10px] font-semibold text-mute">{r.sub}</span> : null}
                        </span>
                        <span className={`num shrink-0 text-[11.5px] font-black ${TONE[r.tone ?? "flat"]}`} dir="auto">{r.value}</span>
                      </div>
                    ))}
                  </div>
                  {d.footer ? <div className="border-t border-line pt-1 text-[10px] font-bold text-mute">{d.footer}</div> : null}
                </>
              );
            case "chips":
              return (
                <>
                  <Head card={card} label={label(card)} />
                  <div className="flex flex-1 flex-wrap content-start gap-1.5">
                    {((d.items ?? []) as Item[]).length === 0 ? (
                      <span className="py-1 text-[11px] font-bold text-mute">{t("مفيش حاجة قرب تنتهي", "Nothing expiring soon")}</span>
                    ) : null}
                    {((d.items ?? []) as Item[]).map((it, i) => (
                      <span key={i} className={`flex items-center gap-1.5 rounded-full border border-line bg-panel2 px-2.5 py-1 text-[11px] font-bold ${TONE[it.tone ?? "flat"]}`}>
                        <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />
                        {it.label}
                      </span>
                    ))}
                  </div>
                </>
              );
            case "bars":
              return (
                <>
                  <Head card={card} label={label(card)} />
                  <div className="flex flex-1 flex-col justify-between gap-1.5">
                    {(d.rows ?? []).map((r: any, i) => (
                      <div key={i}>
                        <div className="mb-1 flex items-center justify-between text-[11px] font-bold text-ink">
                          <span className="truncate">{r.label}</span>
                          <span className="num text-accent">{r.value}</span>
                        </div>
                        <div className="h-1.5 overflow-hidden rounded-full bg-panel2">
                          <div className="h-full rounded-full bg-accent" style={{ width: `${r.pct}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                  {d.note ? <div className="text-[10px] font-bold text-mute">{d.note}</div> : null}
                </>
              );
            case "money":
              return (
                <>
                  <Head card={card} label={label(card)} />
                  <div className="flex min-w-0 items-baseline gap-1.5">
                    <span className="num min-w-0 overflow-hidden text-ellipsis whitespace-nowrap font-black leading-none"
                      style={{ fontSize: fitSize(d.value, 21) }} dir="auto">{d.value ?? "—"}</span>
                    {locked && (
                      <button type="button" data-card-lock={card.key} onClick={() => { setAsk(card.key); setPw(""); }}
                        className="ms-1 rounded-md px-1 text-[13px] text-mute hover:text-accent" title={t("مقفول — باسوورد الإدارة", "Locked - management password")}>🔒</button>
                    )}
                    {d.value != null && d.unit ? <span className="text-[11px] font-bold text-mute">{d.unit}</span> : null}
                  </div>
                  <div className="flex flex-1 flex-col justify-end gap-1">
                    {(d.rows ?? []).filter((r) => (r.title ?? "").trim() !== "").map((r, i) => (
                      <div key={i} className="flex items-center justify-between text-[10.5px] font-bold text-mute">
                        <span>{r.title}</span>
                        <span className="num text-ink" dir="auto">{r.value}</span>
                      </div>
                    ))}
                  </div>
                  {d.hint ? <div className="text-[10px] font-bold text-mute">{d.hint}</div> : null}
                </>
              );
            case "shortcuts":
              return (
                <>
                  <Head card={card} label={label(card)} />
                  <div className="flex flex-1 flex-col justify-center gap-1.5">
                    {((d.items ?? card.items ?? []) as Shortcut[]).map((it, i) => (
                      <Link key={i} href={(it as any).href ?? card.href} className="flex items-center gap-2 rounded-[12px] border border-line bg-panel2 px-2.5 py-1.5 text-[11.5px] font-bold text-ink transition hover:border-accent hover:text-accent">
                        <Ic name={it.icon} className="h-[15px] w-[15px]" />
                        <span className="flex-1 truncate">{it.label}</span>
                        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 shrink-0 text-mute" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round"><path d="M14 6l-6 6 6 6" /></svg>
                      </Link>
                    ))}
                  </div>
                </>
              );
            default:
              return null;
          }
        })();
        return (
          <div key={card.key} data-card={card.key} className={shell}>
            {inner}
          </div>
        );
      })}
      {ask && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" data-card-unlock-modal>
          <div className="w-full max-w-sm rounded-2xl border border-line bg-panel p-4">
            <div className="mb-2 text-[13px] font-black">{t("الكارت ده مقفول", "This card is locked")}</div>
            <div className="mb-3 text-[11.5px] font-bold text-mute">
              {t("اكتب باسوورد الإدارة عشان تشوف الأرقام. الفتح للجلسة دي بس.", "Enter the management password to see the figures. Unlocked for this session only.")}
            </div>
            <input data-card-unlock-input type="password" value={pw} autoFocus
              onChange={(e) => setPw(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && pw && !busy) void openCard(); }}
              className="mb-3 w-full rounded-xl border border-line bg-bg px-3 py-2 text-sm text-ink outline-none focus:border-accent" />
            <div className="flex gap-2">
              <button data-card-unlock-ok type="button" disabled={busy || !pw} onClick={() => void openCard()}
                className="flex-1 rounded-xl bg-accent px-3 py-2 text-[12.5px] font-black text-white disabled:opacity-40">
                {t("فتح", "Unlock")}
              </button>
              <button type="button" onClick={() => { setAsk(null); setPw(""); }}
                className="rounded-xl border border-line px-3 py-2 text-[12.5px] font-black">
                {t("إلغاء", "Cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
