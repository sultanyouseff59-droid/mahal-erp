"use client";
/* إدارة الأنشطة من جوه البرنامج: نفس شاشة أول تشغيل، بس بتتفتح من الإعدادات.
   التفعيل بيمشي على نفس المسار (choose_type): يفعّل الوحدة ويظبط حساباتها ومصطلحاتها،
   ومابيحذفش أي صف بيانات. */
import Link from "next/link";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Page } from "@/components/ui";

export default function ModulesSettings() {
  const { t } = useApp();
  return (
    <Page title={t("إدارة الأنشطة", "Activities")}
      sub={t("النشاط المفعّل هو اللي بيحدد شاشات البرنامج ومصطلحاته وحقوله. التغيير مابيمسحش بيانات.",
             "The enabled activity decides the program's screens, terms and fields. Changing it deletes nothing.")}>
      <Card title={t("نوع النشاط", "Business type")}>
        <p className="mb-3 text-sm text-mute">
          {t("اختار النشاط من الشاشة المخصصة — نفس الشاشة اللي بتظهر في أول تشغيل.",
             "Pick the activity on its own screen - the same one shown on first run.")}
        </p>
        <Link href="/welcome" data-go-activity
          className="inline-block rounded-xl bg-accent px-4 py-2 text-sm font-black text-white">
          {t("فتح شاشة اختيار النشاط", "Open the activity screen")}
        </Link>
      </Card>
    </Page>
  );
}
