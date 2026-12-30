"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useApp } from "@/lib/ctx";
import { Btn, Card } from "@/components/ui";
import ExpensesNav, { EXP_MENU } from "@/components/ExpensesNav";

/* An honest placeholder: the screen is not built yet, so it says so. No numbers, no mock
   tables - nothing here can be mistaken for real data. */

export default function ComingSoon() {
  const { t } = useApp();
  const router = useRouter();
  const [key, setKey] = useState("");
  useEffect(() => { setKey(new URLSearchParams(window.location.search).get("k") || ""); }, []);
  const item = EXP_MENU.find((m) => m.href.includes("k=" + key)) ?? null;
  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active={item?.icon ?? ""} />
      <div className="min-w-0 flex-1">
        <Card className="mx-auto mt-10 max-w-xl p-8 text-center">
          <div className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-panel2 text-ink">
            <svg viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"><circle cx="12" cy="12" r="9" /><path d="M12 8v4M12 16h.01" /></svg>
          </div>
          <h1 className="text-[19px] font-extrabold text-ink">{item ? t(item.ar, item.en) : t("شاشة قيد التجهيز", "Screen not built yet")}</h1>
          <p className="mt-1.5 text-[12.5px] leading-6 text-[#6b6683]">
            {t("الشاشة دي لسه قيد التجهيز. مش بنعرض أرقام وهمية: اللي شغال فعلاً هو لوحة التحكم، تسجيل مصروف جديد، البنود، سندات الصرف، والمصروفات المستحقة.",
               "This screen is still being built. We do not show invented numbers: what works today is the dashboard, new expense, categories, payment vouchers and due expenses.")}
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <Btn size="sm" onClick={() => router.push("/expenses")}>{t("لوحة المصروفات", "Expenses dashboard")}</Btn>
            <Btn size="sm" kind="ghost" onClick={() => router.push("/expenses/new")}>{t("تسجيل مصروف", "New expense")}</Btn>
          </div>
        </Card>
      </div>
    </div>
  );
}
