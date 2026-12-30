"use client";
/* The phone lives on its own page: three links, one shape each, nothing else around them.
   It is manager-only: the links hand out access to the whole system. */
import PhoneScannerCard from "@/components/PhoneScannerCard";
import { useApp } from "@/lib/ctx";

export default function PhonePage() {
  const { t, can } = useApp();
  if (!can("phone.view")) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-bad/40 bg-bad/10 p-4 text-sm font-bold text-bad" data-phone-denied>
        {t("الصفحة دي للمدير بس.", "This page is for the manager only.")}
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-2xl space-y-3">
      <h1 className="text-lg font-black">{t("الموبايل", "Phone")}</h1>
      <div className="text-[11px] text-mute" data-phone-role-line>
        {t("الصفحة دي للمدير بس (صلاحية phone.view).", "This page is manager-only (permission phone.view).")}
      </div>
      <PhoneScannerCard />
    </div>
  );
}
