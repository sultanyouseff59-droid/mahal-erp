import type { ReactNode } from "react";

/** Simple drawn payment icons (no logos): red circle with the Vodafone speech-mark (outline from the Simple Icons set, CC0) for Vodafone Cash, card for bank/card, banknote for cash. */
export function payKind(code?: string | null, name?: string | null): "cash" | "vodafone" | "card" | "other" {
  const c = (code ?? "").toLowerCase(), nm = (name ?? "").toLowerCase();
  if (c.includes("vodafone") || nm.includes("فودافون") || nm.includes("vodafone")) return "vodafone";
  if (c === "cash" || nm.includes("نقد") || nm === "cash") return "cash";
  if (c.includes("card") || c.includes("bank") || c.includes("visa") || nm.includes("بطاق") || nm.includes("بنك") || nm.includes("card") || nm.includes("bank") || nm.includes("visa")) return "card";
  return "other";
}
export function PayIcon({ code, name, size = "1.35em" }: { code?: string | null; name?: string | null; size?: string }) {
  const k = payKind(code, name);
  const common = { width: size, height: size, viewBox: "0 0 24 24", "aria-hidden": true, className: "inline-block shrink-0 align-middle", "data-pay-icon": k } as const;
  if (k === "vodafone") return (
    <svg {...common}><rect x="0.5" y="0.5" width="23" height="23" rx="6" fill="#e60000" /><path transform="translate(12 12) scale(.82) translate(-12 -12)" fill="#fff" d="M16.25 1.12C16.57 1.12 16.9 1.15 17.11 1.22C14.94 1.67 13.21 3.69 13.22 6C13.22 6.05 13.22 6.11 13.23 6.17C16.87 7.06 18.5 9.25 18.5 12.28C18.54 15.31 16.14 18.64 12.09 18.65C8.82 18.66 5.41 15.86 5.39 11.37C5.38 8.4 7 5.54 9.04 3.85C11.04 2.19 13.77 1.13 16.25 1.12Z" /></svg>);
  if (k === "card") return (
    <svg {...common}><rect x="1" y="4.5" width="22" height="15" rx="3" fill="#1a3a8f" /><rect x="1" y="8.2" width="22" height="3.2" fill="#f5b700" /><rect x="4" y="14.2" width="6" height="2.2" rx="1" fill="#fff" opacity=".9" /><circle cx="18" cy="15.3" r="1.6" fill="#fff" opacity=".9" /></svg>);
  if (k === "cash") return (
    <svg {...common}><rect x="1" y="5.5" width="22" height="13" rx="2.5" fill="#15803d" /><circle cx="12" cy="12" r="3.4" fill="none" stroke="#fff" strokeWidth="1.6" /><circle cx="4.6" cy="12" r="1" fill="#fff" /><circle cx="19.4" cy="12" r="1" fill="#fff" /></svg>);
  return <svg {...common}><circle cx="12" cy="12" r="11" fill="#64748b" /><rect x="6" y="8" width="12" height="8" rx="2" fill="none" stroke="#fff" strokeWidth="1.6" /></svg>;
}
/** Icon + text, for anywhere a payment method is written. */
export function MethodLabel({ code, name, children }: { code?: string | null; name?: ReactNode; children?: ReactNode }) {
  const txt = children ?? name ?? code;
  return <span className="inline-flex items-center gap-1.5 align-middle"><PayIcon code={code} name={typeof txt === "string" ? txt : undefined} /><span>{txt}</span></span>;
}
/** Native select with the chosen method's icon beside it. */
export function WithIcon({ code, children }: { code?: string | null; children: ReactNode }) {
  return <span className="inline-flex min-w-0 items-center gap-2"><PayIcon code={code} size="1.7em" />{children}</span>;
}
