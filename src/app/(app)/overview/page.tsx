"use client";
/* النظرة العامة: كل اللي كان في الرئيسية (كروت الأرقام، كروت المعرض، التنبيهات، الراكد…)
   انتقل هنا بقرار سلطان ٢٦ ديسمبر — الرئيسية بقت أيقونات + رسم المبيعات بس. */
import HomeBoard from "@/components/HomeBoard";

export default function OverviewPage() {
  return <HomeBoard view="overview" />;
}
