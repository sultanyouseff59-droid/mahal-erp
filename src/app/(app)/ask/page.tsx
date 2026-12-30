"use client";
// المساعد: محادثة حقيقية على بيانات البرنامج — قراءة فقط.
// كل رد بياخد سياق اللي قبله (سؤال زي «وامبارح؟» أو «وليه؟» بيكمّل آخر موضوع)،
// وكل رقم بيرجع من الدفتر ومعاه الفترة اللي اتحسب عليها والمصدر.
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Page } from "@/components/ui";

type Q = { id: string; q_ar: string; q_en: string };
type Row = { label: string; value: number; note?: string | null; raw?: boolean };
type Period = { key: string; from: string; to: string; label: string };
type Answer = {
  kind: "answer" | "unknown" | "refused" | "clarify" | "error";
  mode?: "answer" | "advice"; clarify?: string; options?: { id: string; q_ar: string }[];
  id?: string; question?: string; answer: string; value?: number | null; unit?: string | null;
  rows?: Row[]; period?: Period | null; source?: string | null; computed_at?: string;
  intent?: { metric: string; period_key: string };
  suggestions?: { id: string; q_ar: string }[];
};
type Msg = { id: string; role: "user" | "bot"; text: string; at: string; res?: Answer };
type Hist = { q: string; metric: string; period_key: string };

const KEY = "mahal-ask-thread-v1";
const HKEY = "mahal-ask-history-v1";

const nf = (v: number, raw?: boolean) =>
  new Intl.NumberFormat("en-US", raw ? { maximumFractionDigits: 0 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v || 0);

export default function AskPage() {
  const { t, lang, err } = useApp();
  const ar = lang === "ar";
  const [qs, setQs] = useState<Q[]>([]);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [hist, setHist] = useState<Hist[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const box = useRef<HTMLDivElement | null>(null);
  const tz = useMemo(() => -new Date().getTimezoneOffset(), []);

  // المحادثة بتفضل موجودة بعد ما يقفل الشاشة — دي محادثة مش استعلام لمرة واحدة
  useEffect(() => {
    try {
      const m = JSON.parse(localStorage.getItem(KEY) || "[]");
      const h = JSON.parse(localStorage.getItem(HKEY) || "[]");
      if (Array.isArray(m)) setMsgs(m);
      if (Array.isArray(h)) setHist(h);
    } catch { /* أول مرة */ }
    setReady(true);
    api<{ questions: Q[] }>("assistant/questions").then((r) => setQs(r?.questions ?? [])).catch(() => {});
  }, []);

  useEffect(() => {
    if (!ready) return;
    try {
      localStorage.setItem(KEY, JSON.stringify(msgs.slice(-60)));
      localStorage.setItem(HKEY, JSON.stringify(hist.slice(-12)));
    } catch { /* مساحة ممتلئة */ }
  }, [msgs, hist, ready]);

  useEffect(() => {
    const el = box.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [msgs, busy]);

  async function send(text: string) {
    const s = text.trim();
    if (!s || busy) return;
    const mine: Msg = { id: `u${Date.now()}`, role: "user", text: s, at: new Date().toISOString() };
    const thread = [...msgs, mine];
    setMsgs(thread);
    setQ("");
    setBusy(true);
    try {
      const r = await api<Answer>("assistant/chat", { method: "POST", body: { q: s, tz, history: hist.slice(-6) } });
      setMsgs((m) => [...m, { id: `b${Date.now()}`, role: "bot", text: r.answer, at: r.computed_at || new Date().toISOString(), res: r }]);
      if (r.kind === "answer" && r.intent) {
        setHist((h) => [...h, { q: s, metric: r.intent!.metric, period_key: r.intent!.period_key }].slice(-12));
      }
    } catch (e) {
      err(e);
      setMsgs((m) => [...m, { id: `b${Date.now()}`, role: "bot", text: t("مش قادر أوصل للبيانات دلوقتي — جرّب تاني.", "Could not reach the data — try again."), at: new Date().toISOString() }]);
    } finally { setBusy(false); }
  }

  function reset() { setMsgs([]); setHist([]); setQ(""); }

  const starters = qs.slice(0, 6);

  return (
    <Page title={t("المساعد", "Assistant")}
      sub={t("بيسأل بياناتك الحقيقية ويرد بالأرقام مع فترتها ومصدرها — قراءة فقط، مفيش أي تعديل من هنا",
             "Answers from your real data, with the period and source — read only")}
      action={<div className="flex items-center gap-2">
        <span className="rounded-full border border-line px-3 py-1 text-[11px] font-bold text-mute">{t("قراءة فقط", "Read only")}</span>
        {msgs.length > 0 && <Btn kind="ghost" size="sm" onClick={reset}>{t("محادثة جديدة", "New chat")}</Btn>}
      </div>}>

      <Card className="flex min-h-[62vh] flex-col p-0">
        {/* الرسائل */}
        <div ref={box} data-ask-thread className="flex-1 space-y-3 overflow-y-auto p-3 sm:p-4" style={{ maxHeight: "calc(100dvh - 320px)" }}>
          {msgs.length === 0 && (
            <div className="space-y-3">
              <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-line bg-white/[0.04] px-4 py-3 text-[13.5px] font-bold leading-relaxed">
                {t("أهلًا — اسألني عن مبيعاتك ومصاريفك وأرباحك، عربياتك ورأس المال المحبوس، الخزنة والمحافظ، واللي ليه واللي عليه. كل رقم بيرجع للدفتر ومعاه الفترة اللي اتحسب عليها.",
                   "Ask me about sales, expenses, profit, cars, cash and balances. Every number comes from the ledger with its period.")}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {starters.map((x) => (
                  <button key={x.id} onClick={() => send(ar ? x.q_ar : x.q_en)} data-ask-chip
                    className="rounded-full border border-line px-3 py-1.5 text-[12px] font-bold text-mute transition hover:border-accent hover:text-accent">
                    {ar ? x.q_ar : x.q_en}
                  </button>
                ))}
              </div>
            </div>
          )}

          {msgs.map((m) => m.role === "user" ? (
            <div key={m.id} className="flex justify-start">
              <div data-ask-q className="max-w-[85%] rounded-2xl rounded-tr-sm bg-accent px-4 py-2.5 text-[13.5px] font-extrabold text-white shadow">
                {m.text}
              </div>
            </div>
          ) : (
            <div key={m.id} className="flex justify-end">
              <div data-ask-a className="max-w-[92%] rounded-2xl rounded-tl-sm border border-line bg-white/[0.05] px-4 py-3">
                <div className="text-[14.5px] font-black leading-relaxed">{m.text}</div>

                {m.res?.mode === "advice" && (
                  <span className="mt-2 inline-block rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[10.5px] font-extrabold text-amber-400">
                    {t("رأي — مش تنفيذ", "Advice — not an action")}
                  </span>
                )}

                {!!m.res?.options?.length && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {m.res.options.map((o) => (
                      <button key={o.id} onClick={() => send(o.q_ar)} data-ask-option
                        className="rounded-full border border-accent/60 bg-accent/10 px-3 py-1 text-[11.5px] font-extrabold text-accent transition hover:bg-accent hover:text-white">
                        {o.q_ar}
                      </button>
                    ))}
                  </div>
                )}

                {!!m.res?.rows?.length && (
                  <div className="mt-2.5 divide-y divide-line/60 rounded-xl border border-line/70 bg-bg/40">
                    {m.res.rows.map((r, i) => (
                      <div key={i} className="flex items-baseline justify-between gap-2 px-3 py-1.5 text-[12.5px]">
                        <span className="font-bold text-mute">{r.label}</span>
                        {r.note ? <span className="text-[10.5px] font-bold text-mute/80">{r.note}</span> : null}
                        <span className="shrink-0 font-extrabold tabular-nums">{nf(r.value, r.raw)}</span>
                      </div>
                    ))}
                  </div>
                )}

                {m.res?.kind === "answer" && (
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10.5px] font-bold text-mute">
                    {m.res.period?.label && <span className="rounded-full border border-line px-2 py-0.5">{m.res.period.label}</span>}
                    {m.res.source && <span className="rounded-full border border-line px-2 py-0.5" dir="ltr">{m.res.source}</span>}
                    {m.res.computed_at && <span className="rounded-full border border-line px-2 py-0.5" dir="ltr">{m.res.computed_at.replace("T", " ")}</span>}
                  </div>
                )}

                {!!m.res?.suggestions?.length && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {m.res.suggestions.slice(0, 4).map((x) => (
                      <button key={x.id} onClick={() => send(x.q_ar)} data-ask-suggest
                        className="rounded-full border border-line px-2.5 py-1 text-[11px] font-bold text-mute transition hover:border-accent hover:text-accent">
                        {x.q_ar}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {busy && (
            <div className="flex justify-end">
              <div className="rounded-2xl rounded-tl-sm border border-line bg-white/[0.05] px-4 py-2.5 text-[12.5px] font-bold text-mute">
                {t("بيدوّر في الدفتر…", "Reading the ledger…")}
              </div>
            </div>
          )}
        </div>

        {/* خانة الكتابة */}
        <div className="border-t border-line p-3">
          <div className="flex items-center gap-2">
            <input value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") send(q); }}
              placeholder={t("اكتب سؤالك… مثال: مبيعات امبارح كام؟", "Ask… e.g. sales yesterday?")}
              data-ask-input
              className="h-11 flex-1 rounded-full border border-line bg-bg px-4 text-[13px] font-bold outline-none placeholder:text-mute focus:border-accent" />
            <Btn onClick={() => send(q)} disabled={busy || !q.trim()}>{t("اسأل", "Ask")}</Btn>
          </div>
        </div>
      </Card>
    </Page>
  );
}
