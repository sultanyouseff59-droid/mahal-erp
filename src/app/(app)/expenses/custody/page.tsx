"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { today } from "@/lib/format";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";
import { DateInput } from "@/components/DateInput";

/* عهد الموظفين: money handed to an employee is an advance (account 1400), not an expense. The
   employee is picked from the app's own users. Each hand-over can be settled part or all, the
   outstanding balance is handed - settled and never negative, and a settlement puts the money
   back into the SAME source it came from. The window is stated: the list is one month of
   hand-overs, the outstanding figures are every custody that still has money on it. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const monthName = (m: string) => { const [y, mo] = m.split("-").map(Number); return `${AR_MONTHS[(mo || 1) - 1]} ${y}`; };
const shift = (m: string, by: number) => { const [y, mo] = m.split("-").map(Number); return monthKey(new Date(y, mo - 1 + by, 1)); };

const dmy = (s: string | null) => { if (!s) return "—"; const [y, m, d] = s.slice(0, 10).split("-"); return `${d}/${m}/${y}`; };

function useFit() {
  const [fit, setFit] = useState({ z: 1, h: 706 });
  useEffect(() => {
    const f = () => {
      const z = Math.min(1.35, Math.max(0.8, window.innerWidth / 1366));
      setFit({ z, h: Math.round((window.innerHeight - 62) / z) });
    };
    f();
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return fit;
}

export default function EmployeeCustody() {
  const { t, toast, err } = useApp();
  const { z, h } = useFit();
  const [month, setMonth] = useState(monthKey(new Date()));
  const data = useAsync<any>(() => api("custodies", { query: { month } }), [month]);
  const users = useAsync<any[]>(() => api("users").catch(() => []), []);
  const methods = useAsync<any[]>(() => api("payment-methods").catch(() => []), []);
  const [f, setF] = useState({ user_id: "", amount: "", custody_date: today(), m: "cash", description: "" });
  const [pay, setPay] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const fileFor = useRef<number>(0);

  const rows: any[] = data.data?.items ?? [];
  const emps: any[] = data.data?.employees ?? [];
  const staff: any[] = (users.data ?? []).filter((u: any) => u.is_active !== false);
  const outstanding = Number(data.data?.outstanding_total ?? 0);
  const handedMonth = Number(data.data?.handed_in_month ?? 0);
  const settledMonth = Number(data.data?.settled_in_month ?? 0);

  async function handOver() {
    if (!f.user_id || !(Number(f.amount) > 0)) return;
    setBusy(true);
    try {
      await api("custodies", { method: "POST", body: {
        user_id: Number(f.user_id), amount: f.amount, custody_date: f.custody_date,
        payment_method_code: f.m, description: f.description } });
      setF({ ...f, amount: "", description: "" });
      data.reload();
      toast(t("تم تسليم العهدة", "Custody handed over"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function settle(row: any) {
    const amount = pay[row.id];
    if (!(Number(amount) > 0)) return;
    setBusy(true);
    try {
      await api(`custodies/${row.id}/settlements`, { method: "POST", body: { amount, settled_on: today() } });
      setPay((p) => ({ ...p, [row.id]: "" }));
      data.reload();
      toast(t("تم تسجيل السداد", "Settlement recorded"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function upload(file?: File) {
    if (!file) return;
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      await api(`custodies/${fileFor.current}/attachment`, { method: "POST", body });
      data.reload();
      toast(t("تم رفع المرفق", "Attachment uploaded"));
    } catch (e) { err(e); } finally { setBusy(false); if (fileRef.current) fileRef.current.value = ""; }
  }

  const CIN = "h-[34px] w-full min-w-0 rounded-xl border border-line bg-bg px-2 py-0 text-[12.5px] text-ink outline-none focus:border-accent";
  const LBL = "block text-[10px] font-bold text-[#8b86a3]";

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="custody" />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("عهد الموظفين", "Employee custody")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("الفلوس اللي بتتسلم للموظف بتتسجل عهدة على حسابه — مش مصروف — وبتفضل مستحقة عليه لحد ما يرجّعها، والمرتجع بيرجع لنفس الخزينة أو المحفظة اللي خرجت منها.",
              "Money handed to an employee is a custody on his account, not an expense; it stays owed until he returns it, and the return goes back to the same treasury or wallet it came from.")}</p>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="rounded-xl border border-[#f0d0d0] bg-[#fdf5f5] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#a23b3b]">{t("المستحق على الموظفين (كل العهد المفتوحة)", "Outstanding (all open custodies)")}</div>
              <div className="num text-[15px] font-extrabold text-[#8f2f2f]" dir="ltr">{nfmt(outstanding)}</div>
            </div>
            <div className="rounded-xl border border-line bg-white px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#8b86a3]">{t(`متسلّم ${monthName(month)}`, `Handed in ${monthName(month)}`)}</div>
              <div className="num text-[15px] font-extrabold text-ink" dir="ltr">{nfmt(handedMonth)}</div>
            </div>
            <div className="rounded-xl border border-[#d7ecdd] bg-[#f3faf5] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#2e7d4f]">{t(`اتسدّد ${monthName(month)}`, `Settled in ${monthName(month)}`)}</div>
              <div className="num text-[15px] font-extrabold text-[#256b42]" dir="ltr">{nfmt(settledMonth)}</div>
            </div>
            <div className="flex items-center gap-1">
              <button type="button" onClick={() => setMonth(shift(month, -1))} className="grid h-[30px] w-[30px] place-items-center rounded-lg border border-line bg-white text-ink hover:bg-panel2">›</button>
              <span className="text-[12px] font-extrabold text-ink">{monthName(month)}</span>
              <button type="button" onClick={() => setMonth(shift(month, 1))} className="grid h-[30px] w-[30px] place-items-center rounded-lg border border-line bg-white text-ink hover:bg-panel2">‹</button>
            </div>
          </div>
        </div>

        <Card className="flex-none p-2">
          <div className="flex items-end gap-1.5">
            <label className="w-[200px]"><span className={LBL}>{t("الموظف", "Employee")}</span>
              <select value={f.user_id} onChange={(e) => setF({ ...f, user_id: e.target.value })} className={CIN}>
                <option value="">{t("اختار موظف", "Pick an employee")}</option>
                {staff.map((u: any) => <option key={u.id} value={u.id}>{u.full_name || u.username}</option>)}
              </select></label>
            <label className="w-[110px]"><span className={LBL}>{t("المبلغ المسلّم", "Amount")}</span>
              <input value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value.replace(/[^\d.]/g, "") })} inputMode="decimal" dir="ltr" placeholder="0.00" className={CIN} /></label>
            <label className="w-[120px]"><span className={LBL}>{t("التاريخ", "Date")}</span>
              <DateInput value={f.custody_date} onChange={(v) => setF({ ...f, custody_date: v })} className={CIN} /></label>
            <label className="w-[130px]"><span className={LBL}>{t("مصدر الفلوس", "Source")}</span>
              <select value={f.m} onChange={(e) => setF({ ...f, m: e.target.value })} className={CIN}>
                {(methods.data ?? []).map((m: any) => <option key={m.code} value={m.code}>{m.name_ar || m.code}</option>)}
                {!(methods.data ?? []).length && <option value="cash">نقدي</option>}
              </select></label>
            <label className="min-w-[140px] flex-1"><span className={LBL}>{t("البيان", "Description")}</span>
              <input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} className={CIN} /></label>
            <Btn size="sm" disabled={busy || !f.user_id || !(Number(f.amount) > 0)} onClick={handOver}>{t("سلّم عهدة", "Hand over")}</Btn>
          </div>
          {staff.length === 0 && (
            <div className="mt-1.5 rounded-lg bg-[#fdf6e3] px-2 py-1 text-[10.5px] font-bold text-[#a97a12]">
              {t("مفيش مستخدمين غير الأدمن — ضيف الموظفين من «إدارة المستخدمين» الأول، وبعدها اختاره هنا.",
                "There are no users beyond the admin - add employees in User management first, then pick them here.")}
            </div>
          )}
          <div className="mt-1.5 flex gap-1.5 overflow-x-auto pb-1">
            {emps.map((e: any) => (
              <div key={e.user_id} className="flex min-w-[168px] flex-none items-center gap-1.5 rounded-xl border border-line bg-panel2 px-2 py-1">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[11.5px] font-extrabold text-ink">{e.name}</div>
                  <div className="num text-[10.5px] font-bold text-[#a23b3b]" dir="ltr">{nfmt(e.outstanding)}</div>
                </div>
                <span className="rounded border border-line px-1 py-[1px] text-[9px] font-bold text-ink">{e.open_count}</span>
              </div>
            ))}
            {emps.length === 0 && <div className="px-2 py-1 text-[11px] text-[#8b86a3]">{t("مفيش عهد مفتوحة على حد.", "Nobody has an open custody.")}</div>}
          </div>
        </Card>

        <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full border-collapse text-[11.5px]">
              <thead className="sticky top-0 z-10 bg-white">
                <tr className="border-b border-line text-[#8b86a3]">
                  {[t("الموظف", "Employee"), t("البيان", "Description"), t("المسلّم", "Handed"),
                    t("المسدد", "Settled"), t("المتبقي", "Outstanding"), t("التاريخ", "Date"),
                    t("المصدر", "Source"), t("سداد", "Settle"), t("المرفق", "Paper")].map((x) => (
                    <th key={x} className="px-2 py-2 text-start font-bold">{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} className="border-b border-line hover:bg-panel2">
                    <td className="px-2 py-1.5 font-extrabold text-ink">{c.employee}</td>
                    <td className="max-w-[220px] truncate px-2 py-1.5 text-ink" title={c.description || ""}>{c.description || "—"}</td>
                    <td className="num px-2 py-1.5 font-bold text-ink" dir="ltr">{nfmt(c.amount)}</td>
                    <td className="num px-2 py-1.5 text-[#2e7d4f]" dir="ltr">{nfmt(c.settled)}</td>
                    <td className="num px-2 py-1.5 font-extrabold" dir="ltr" style={{ color: Number(c.outstanding) > 0 ? "#a23b3b" : "#8b86a3" }}>{nfmt(c.outstanding)}</td>
                    <td className="num px-2 py-1.5 text-ink" dir="ltr">{dmy(c.custody_date)}</td>
                    <td className="px-2 py-1.5 text-ink">{c.source}</td>
                    <td className="px-2 py-1.5">
                      {Number(c.outstanding) > 0 ? (
                        <div className="flex items-center gap-1">
                          <input value={pay[c.id] ?? ""} onChange={(e) => setPay({ ...pay, [c.id]: e.target.value.replace(/[^\d.]/g, "") })}
                            inputMode="decimal" dir="ltr" placeholder={t("المبلغ", "Amount")}
                            className="h-[26px] w-[80px] rounded-lg border border-line bg-bg px-1.5 text-[11px] outline-none focus:border-accent" />
                          <button type="button" disabled={busy || !(Number(pay[c.id]) > 0)} onClick={() => settle(c)}
                            className="rounded-lg bg-accent px-2 py-1 text-[10.5px] font-bold text-white hover:bg-accent disabled:opacity-40">
                            {t("سدد", "Settle")}
                          </button>
                        </div>
                      ) : <span className="rounded-md bg-[#eaf6ee] px-2 py-[2px] text-[10px] font-bold text-[#2e7d4f]">{t("مسددة", "Settled")}</span>}
                    </td>
                    <td className="px-2 py-1.5 text-center">
                      {c.attachment
                        ? <a href={`/api/proxy/custodies/${c.id}/attachment/file`} target="_blank" rel="noreferrer" title={c.attachment.filename}
                             className="text-[10px] font-bold text-ink hover:underline">{t("فتح", "Open")}</a>
                        : <button type="button" disabled={busy} onClick={() => { fileFor.current = c.id; fileRef.current?.click(); }}
                            title={t("ارفع مرفق", "Attach a file")}
                            className="grid h-6 w-6 place-items-center rounded-md border border-line text-ink hover:bg-panel2">
                            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M21 11l-8.5 8.5a5 5 0 01-7-7L14 4a3.5 3.5 0 015 5l-8.5 8.5a2 2 0 01-3-3L15 6" /></svg>
                          </button>}
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr><td colSpan={9} className="h-[200px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {data.loading ? t("جاري التحميل…", "Loading…") : t(`مفيش عهد مسجلة في ${monthName(month)}. سلّم عهدة من الشريط فوق.`,
                      `No custody recorded in ${monthName(month)}. Hand one over from the bar above.`)}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-line bg-panel2 px-3 py-2">
            <span className="text-[11px] font-extrabold text-[#8b86a3]">{t(`عهد ${monthName(month)} — ${rows.length} عهدة`, `${monthName(month)} custody - ${rows.length} listed`)}</span>
            <div className="flex flex-wrap items-center gap-4">
              {[[t("متسلّم الشهر", "Handed this month"), nfmt(handedMonth), "rgb(var(--mute))"],
                [t("اتسدّد الشهر", "Settled this month"), nfmt(settledMonth), "#2e7d4f"],
                [t("كل المستحق على الموظفين", "All outstanding"), nfmt(outstanding), "#a23b3b"]].map(([k, v, c]) => (
                <span key={k as string} className="flex items-baseline gap-1.5">
                  <span className="text-[10.5px] font-bold text-[#8b86a3]">{k}</span>
                  <span className="num text-[13px] font-extrabold" style={{ color: c as string }} dir="ltr">{v}</span>
                </span>
              ))}
            </div>
          </div>
        </Card>
      </div>
      <input ref={fileRef} type="file" accept="image/*,application/pdf" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
    </div>
  );
}
