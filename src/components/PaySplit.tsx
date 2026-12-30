"use client";
import { useApp } from "@/lib/ctx";
import { latinDigits, n, num } from "@/lib/format";
import { Btn, cx } from "./ui";
import { WithIcon } from "./PayIcon";
import { WalletPick, useWallets } from "./WalletPick";

export type Pay = { method: string; amount: string; wallet?: string; m?: boolean };
type Method = { code: string; name_ar: string; name_en: string };

/** Split a total across any mix of payment methods. The last row can always be filled with the rest. */
export function PaySplit({ total, pays, setPays, methods }: { total: number; pays: Pay[]; setPays: (p: Pay[]) => void; methods: Method[] }) {
  const { t, lang } = useApp();
  const wl = useWallets();
  const single = pays.length === 1 && !n(pays[0].amount);
  const eff = single ? [{ ...pays[0], amount: String(total) }] : pays;
  const rest = Math.round((total - eff.reduce((s, p) => s + n(p.amount), 0)) * 100) / 100;
  const used = pays.map((p) => p.method);
  function add() {
    const free = methods.find((m) => !used.includes(m.code)); if (!free) return;
    setPays([...(single ? [{ ...pays[0], amount: String(total) }] : pays), { method: free.code, amount: "" }]);
  }
  function edit(i: number, v: string) {
    const base = single ? [{ ...pays[0], amount: String(total) }] : pays;
    const out = base.map((y, j) => (j === i ? { ...y, amount: v, m: true } : y));
    let t2 = -1; for (let j = base.length - 1; j >= 0; j--) if (j !== i && !base[j].m) { t2 = j; break; }
    if (t2 < 0) for (let j = base.length - 1; j >= 0; j--) if (j !== i) { t2 = j; break; }
    if (base.length < 2 || t2 < 0) return setPays(out);
    const others = out.reduce((s, y, j) => (j === t2 ? s : s + n(y.amount)), 0);
    setPays(out.map((y, j) => (j === t2 ? { ...y, amount: String(Math.max(0, Math.round((total - others) * 100) / 100)) } : y)));
  }
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold text-mute">{t("طريقة الدفع (ممكن تقسم)", "Payment (can be split)")}</div>
      {eff.map((p, i) => (
        <div key={i} className="flex flex-wrap items-center gap-2">
          <WithIcon code={p.method}><select value={p.method} onChange={(e) => setPays(single ? [{ method: e.target.value, amount: "" }] : pays.map((y, j) => (j === i ? { ...y, method: e.target.value } : y)))} className="w-32 rounded-xl border border-line bg-bg px-2 py-2 text-sm font-bold">
            {methods.map((m) => <option key={m.code} value={m.code} disabled={used.includes(m.code) && m.code !== p.method}>{lang === "ar" ? m.name_ar : m.name_en}</option>)}</select></WithIcon>
          {p.method === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={p.wallet} onChange={(v) => setPays(single ? [{ ...pays[0], wallet: v }] : pays.map((y, j) => (j === i ? { ...y, wallet: v } : y)))} className="w-48" />}
          <input value={single ? "" : p.amount} placeholder={single ? String(total) : "0"} onChange={(e) => edit(i, latinDigits(e.target.value))} inputMode="decimal" dir="ltr"
            className="num min-w-0 flex-1 rounded-xl border border-line bg-bg px-3 py-2 text-center font-bold outline-none focus:border-accent" />
          {pays.length > 1 && <button type="button" onClick={() => setPays(pays.filter((_, j) => j !== i))} className="text-mute hover:text-bad" aria-label="remove">×</button>}
        </div>))}
      {methods.length > pays.length && <Btn kind="ghost" size="sm" onClick={add}>＋ {t("قسّم الدفع على طريقة تانية", "Split to another method")}</Btn>}
      {pays.length > 1 && <div className={cx("rounded-xl p-2 text-center text-sm font-bold", Math.abs(rest) < 0.005 ? "bg-ok/15 text-ok" : rest > 0 ? "bg-warn/15 text-warn" : "bg-bad/15 text-bad")}>
        {Math.abs(rest) < 0.005 ? t("تم تغطية الإجمالي", "Fully covered") : rest > 0 ? t(`متبقي ${num(rest)} (آجل)`, `Remaining ${num(rest)} (on account)`) : t(`زيادة ${num(-rest)}`, `Over by ${num(-rest)}`)}</div>}
    </div>);
}
export function effectivePays(pays: Pay[], total: number) {
  const single = pays.length === 1 && !n(pays[0].amount);
  const eff = single ? [{ ...pays[0], amount: String(total) }] : pays;
  const paid = eff.reduce((s, p) => s + n(p.amount), 0);
  return { eff: eff.filter((p) => n(p.amount) > 0), paid, rest: Math.round((total - paid) * 100) / 100 };
}
