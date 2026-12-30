"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";

/** A red strip on every screen while the last automatic backup has failed. Closing the app never hides it. */
export default function BackupBanner() {
  const { t } = useApp();
  const [failed, setFailed] = useState<string | null>(null);
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    let alive = true;
    api<any>("admin/backup-status")
      .then((st) => {
        if (!alive || !st) return;
        const err = st.last_error as string | null;
        const errAt = st.last_error_at as string | null;
        const okAt = st.last_ok_at as string | null;
        if (err && (!okAt || (errAt && errAt >= okAt))) setFailed(err);
      })
      .catch(() => {});
    return () => { alive = false; };
  }, []);
  if (!failed || hidden) return null;
  return (
    <div data-backup-banner className="noprint flex flex-wrap items-center justify-between gap-2 bg-bad/15 px-4 py-2 text-[12px] font-bold text-bad">
      <span>
        {t("آخر نسخة احتياطية تلقائية مجابتش. بياناتك سليمة، بس اعملك نسخة بإيدك دلوقتي:",
           "The last automatic backup did not complete. Your data is safe, but take a copy yourself now:")}
        {" "}
        <Link href="/admin" className="underline">{t("الإعدادات ← نسخة احتياطية ← اعمل نسخة الآن", "Settings → Backup → Back up now")}</Link>
      </span>
      <button type="button" onClick={() => setHidden(true)} className="rounded-md border border-current px-2 py-0.5 text-[11px]">{t("إخفاء", "Hide")}</button>
    </div>
  );
}
