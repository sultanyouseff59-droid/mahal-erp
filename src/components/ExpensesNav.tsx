"use client";
import { useRouter } from "next/navigation";
import { useApp } from "@/lib/ctx";

/* The expenses section's own sidebar, drawn like the approved design. Items whose screen
   exists open it. The ones still to be built are shown disabled with a «قريباً» label so the
   menu never opens a page that does nothing. From 1024px it is the full labelled column;
   below that it becomes an icon rail. */

export type ExpItem = { icon: string; ar: string; en: string; href: string; soon?: boolean };

export const EXP_MENU: ExpItem[] = [
  { icon: "new", ar: "تسجيل مصروف جديد", en: "New expense", href: "/expenses/new" },
  { icon: "voucher", ar: "سندات الصرف", en: "Payment vouchers", href: "/expenses/vouchers" },
  { icon: "cats", ar: "بنود وتصنيفات المصروفات", en: "Expense categories", href: "/expenses/categories" },
  { icon: "due", ar: "المصروفات المستحقة", en: "Due expenses", href: "/expenses/due" },
  { icon: "custody", ar: "عهد الموظفين", en: "Staff custody", href: "/expenses/custody" },
  { icon: "staff", ar: "مصروفات الموظفين", en: "Staff expenses", href: "/expenses/staff" },
  { icon: "recur", ar: "المصروفات المتكررة", en: "Recurring expenses", href: "/expenses/recurring" },
  { icon: "branches", ar: "مصروفات الفروع", en: "Branch expenses", href: "/expenses/branches" },
  { icon: "budgets", ar: "الميزانيات التقديرية", en: "Estimated budgets", href: "/expenses/budgets" },
  { icon: "approve", ar: "دورة الموافقات", en: "Approval cycle", href: "/expenses/approvals" },
  { icon: "suppliers", ar: "الموردون ومطالبات الدفع", en: "Suppliers & claims", href: "/expenses/suppliers" },
  { icon: "reports", ar: "التقارير والتحليلات", en: "Reports & analytics", href: "/expenses/reports" },
  { icon: "settings", ar: "إعدادات المصروفات", en: "Expense settings", href: "/expenses/settings" },
];

export const EXP_TILES: ExpItem[] = [
  { icon: "t_new", ar: "تسجيل مصروف جديد", en: "New expense", href: "/expenses/new" },
  { icon: "t_voucher", ar: "سندات الصرف", en: "Payment vouchers", href: "/expenses/vouchers" },
  { icon: "t_custody", ar: "العهد المالية", en: "Financial custody", href: "/expenses/custody" }, // same screen as the menu's «عهد الموظفين»: the screen was built in r37
  { icon: "t_recur", ar: "المصروفات المتكررة", en: "Recurring expenses", href: "/expenses/recurring" },
  { icon: "t_reports", ar: "التقارير والتحليلات", en: "Reports", href: "/expenses/reports" },
  { icon: "t_supplier", ar: "الموردون ومطالبات الدفع", en: "Suppliers & claims", href: "/expenses/suppliers" },
  { icon: "t_budget", ar: "الميزانيات التقديرية", en: "Budgets", href: "/expenses/budgets" },
  { icon: "t_settings", ar: "إعدادات المصروفات", en: "Settings", href: "/expenses/settings" },
];

/** r124: the expenses module draws the same flat single-weight line set as the rest of the program.
 *  The old /i26 3-D artwork is no longer used, so no screen can pull a violet picture back in. */
const EXP_PATHS: [RegExp, string][] = [
  [/total|wallet|section|cash/i, "M3 7a2 2 0 012-2h13v4M3 7v11a2 2 0 002 2h15V9H5a2 2 0 01-2-2zM16 14h2"],
  [/paid|approved|check/i, "M4 12l5 5L20 6"],
  [/pending|recur|due|clock/i, "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 2"],
  [/growth|report|chart|analytics/i, "M4 20h16M7 16V9m5 7V5m5 11v-4"],
  [/supplier|staff|people|custody/i, "M16 11a3 3 0 100-6 3 3 0 000 6zM8 12a3 3 0 100-6 3 3 0 000 6zM2 20c0-3 3-5 6-5s6 2 6 5M14 15c3 0 8 1 8 5"],
  [/budget|voucher|doc/i, "M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h6"],
  [/categor|tag/i, "M4 4h9l7 7-9 9-7-7zM8 8h.01"],
  [/settings|gear/i, "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 00-2-1.2L14.2 3h-4l-.4 2.6a7 7 0 00-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 000 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 002 1.2l.4 2.6h4l.4-2.6a7 7 0 002-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"],
];
export function ExpIcon({ src, size = 22, tone = "accent" }: { src: string; size?: number; tone?: "accent" | "mute" }) {
  const hit = EXP_PATHS.find(([re]) => re.test(src));
  const d = hit ? hit[1] : "M3 7l9-4 9 4v10l-9 4-9-4z";
  return <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.7"
    strokeLinecap="round" strokeLinejoin="round" className={"shrink-0 " + (tone === "accent" ? "text-accent" : "text-mute")}><path d={d} /></svg>;
}

export default function ExpensesNav({ active }: { active: string }) {
  const { t } = useApp();
  const router = useRouter();
  const soonTxt = t("قريباً", "Soon");
  return (
    <aside data-exp-nav className="noprint hidden w-[58px] shrink-0 flex-col rounded-[18px] border border-line bg-panel p-1.5 sm:flex lg:w-[196px] lg:p-2">
      <div className="mb-1 hidden items-center justify-between rounded-xl bg-panel2 px-2.5 py-2 lg:flex">
        <span className="text-[13px] font-extrabold text-ink">{t("المصروفات", "Expenses")}</span>
        <ExpIcon src="section" size={24} />
      </div>
      <div className="mb-1 grid place-items-center rounded-xl bg-panel2 py-1.5 lg:hidden">
        <ExpIcon src="section" size={26} />
      </div>
      <button type="button" onClick={() => router.push("/expenses")} title={t("لوحة التحكم", "Dashboard")}
        className={"mb-1 flex items-center justify-center gap-2 rounded-xl px-1 py-1.5 lg:justify-between lg:px-2.5 " + (active === "dash" ? "bg-panel2 text-white" : "text-ink hover:bg-panel2")}>
        <span className="hidden text-[11.5px] font-bold lg:inline">{t("لوحة التحكم", "Dashboard")}</span>
        <svg viewBox="0 0 24 24" className="h-[17px] w-[17px] lg:h-[15px] lg:w-[15px]" fill="currentColor"><path d="M3 11l9-8 9 8v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z" /></svg>
      </button>
      <div className="min-h-0 flex-1 space-y-[1px] overflow-y-auto overflow-x-hidden">
        {EXP_MENU.map((m) => (
          <button key={m.icon} type="button" data-exp-menu={m.href} disabled={m.soon} aria-disabled={m.soon || undefined}
            onClick={m.soon ? undefined : () => router.push(m.href)}
            title={t(m.ar, m.en) + (m.soon ? " — " + soonTxt : "")}
            className={"flex w-full items-center justify-center gap-2 rounded-lg px-1 py-[5px] text-start lg:justify-between lg:px-2 " +
              (m.soon ? "cursor-not-allowed opacity-45" : active === m.icon ? "bg-accent/20 text-accent" : "hover:bg-panel2")}>
            <span className="hidden min-w-0 flex-1 truncate text-[11px] font-bold text-ink lg:inline">{t(m.ar, m.en)}</span>
            {m.soon && <span className="hidden shrink-0 rounded-md bg-panel2 px-1 py-[1px] text-[8.5px] font-bold text-[#6b6683] lg:inline">{soonTxt}</span>}
            <ExpIcon src={"m_" + m.icon} size={15} />
          </button>
        ))}
      </div>
    </aside>
  );
}
