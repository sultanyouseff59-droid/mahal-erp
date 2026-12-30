"use client";
// شريط خطأ القراءة العام: أي قراءة بتفشل في أي شاشة (useAsync) بتبلّغ هنا، والشريط بيظهر
// بالأحمر مع زر إعادة محاولة — مفيش شاشة تعرض صفر أو «مفيش بيانات» لما القراءة نفسها فشلت.
import { useEffect, useState } from "react";
import { DATA_EVENT } from "@/lib/api";
import { READ_ERROR_EVENT } from "@/components/ui";

export default function ReadErrorBanner() {
  const [msg, setMsg] = useState("");
  useEffect(() => {
    const h = (e: Event) => setMsg(String((e as CustomEvent).detail || "خطأ"));
    window.addEventListener(READ_ERROR_EVENT, h);
    return () => window.removeEventListener(READ_ERROR_EVENT, h);
  }, []);
  if (!msg) return null;
  return (
    <div data-read-error className="fixed inset-x-0 bottom-3 z-[70] mx-auto flex w-fit max-w-[92vw] items-center gap-3 rounded-full border border-bad/50 bg-panel px-4 py-2 text-[12px] font-bold text-bad shadow-card">
      <span>الجزء ده مقدرتش أقراه: {msg} — مش معناها إن مفيش بيانات. باقي الشاشة شغال، وتقدر تجرب تاني.</span>
      <button onClick={() => { setMsg(""); if (typeof window !== "undefined") window.dispatchEvent(new Event(DATA_EVENT)); }}
        className="rounded-full border border-bad/50 px-3 py-0.5">إعادة المحاولة</button>
    </div>
  );
}
