"use client";
/* حاجز واحد للشاشات المالية: اللي مش من حقه يشوف الشاشة يشوف «مالكش صلاحية»،
   مش أصفار ولا شاشة فاضية. الـAPI بيفضل بيرجّع 403 — ده الحاجز الحقيقي. */
import { useApp } from "@/lib/ctx";
import { NoAccessNote } from "@/components/ui";

export default function Guard({ perm, what, children }: {
  perm: string; what?: { ar: string; en: string }; children: React.ReactNode;
}) {
  const { t, can } = useApp();
  if (!can(perm)) {
    const ar = what?.ar ?? "الشاشة دي";
    const en = what?.en ?? "this screen";
    return (
      <div data-guard={perm} className="px-3 pb-6 pt-3">
        <NoAccessNote testid={`guard-${perm}`}
          message={t(`مالكش صلاحية على ${ar} — البيانات مش صفر، انت مش مسموح لك تشوفها.`,
                     `You don't have permission for ${en} - the data is not zero, you are just not allowed to see it.`)} />
      </div>
    );
  }
  return <>{children}</>;
}
