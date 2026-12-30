"use client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { cx, useAsync } from "./ui";

export type WalletRow = { id: number; number: string; label: string | null; status: string; is_default: boolean };

/** The shop's Vodafone Cash numbers (empty when none were added, so every payment screen works as before). */
export function useWallets() {
  const w = useAsync<WalletRow[]>(() => api<WalletRow[]>("wallets/usable").catch(() => [] as WalletRow[]), []);
  const list = w.data ?? [];
  const def = list.find((x) => x.is_default && x.status === "active") ?? list.find((x) => x.status === "active");
  return { list, defId: def ? String(def.id) : "", reload: w.reload };
}

/** Which Vodafone Cash number a payment landed on / left from. Shows nothing if no numbers exist. */
export function WalletPick({ list, defId, value, onChange, className }: { list: WalletRow[]; defId: string; value?: string; onChange: (v: string) => void; className?: string }) {
  const { t } = useApp();
  if (!list.length) return null;
  return (
    <select value={value || defId} onChange={(e) => onChange(e.target.value)} aria-label={t("رقم فودافون كاش", "Vodafone Cash number")} title={t("وصلت على أنهي رقم", "Which number")}
      className={cx("rounded-xl border border-line bg-bg px-2 py-1.5 text-sm font-bold", className)} dir="ltr">
      {list.map((w) => <option key={w.id} value={w.id} disabled={w.status !== "active"}>{w.number}{w.label ? ` · ${w.label}` : ""}{w.status === "full" ? ` (${t("ممتلئ", "full")})` : w.status === "unavailable" ? ` (${t("غير متاح", "unavailable")})` : ""}</option>)}
    </select>);
}

export const walletOf = (method: string, wallet: string | undefined, defId: string) => (method === "vodafone_cash" && (wallet || defId) ? { wallet_id: Number(wallet || defId) } : {});
