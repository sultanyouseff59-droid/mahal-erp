"use client";
/* شاشة اختيار النشاط: هي اللي بتفعّل وحدة النشاط فعليًا (مش سطر عرض).
   بتظهر تلقائيًا بعد أول دخول على تنصيب نضيف (النوع مش مسجّل)، وبتتفتح بعد كده من
   الإعدادات أو القايمة لو صاحب المحل عايز يغيّر النشاط. التغيير مابيمسحش أي بيانات. */
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Empty, Page, Spinner } from "@/components/ui";

type Option = { key: string; name_ar: string; name_en: string; line_ar: string; available: boolean };
type State = { seen: boolean; current: string; enabled: string[]; repick: boolean };

export default function ActivityPicker() {
  const { t, toast, err, me } = useApp();
  const router = useRouter();
  const [state, setState] = useState<State | null>(null);
  const [opts, setOpts] = useState<Option[]>([]);
  const [busy, setBusy] = useState("");
  const firstRun = !!state && !state.seen;

  const load = useCallback(async () => {
    try {
      const [s, a] = await Promise.all([
        api<State>("modules/business-type"),
        api<{ options: Option[] }>("auth/activity"),
      ]);
      setState(s);
      setOpts((a.options ?? []).filter((o) => o.available));
    } catch (e) { err(e); setState({ seen: true, current: "", enabled: [], repick: false }); }
  }, [err]);

  useEffect(() => { void load(); }, [load]);

  async function pick(key: string) {
    setBusy(key);
    try {
      // مسار واحد للاتنين: بيفعّل الوحدة ويظبط حساباتها ومصطلحاتها، ومابيحذفش صف بيانات
      await api("modules/business-type", { method: "POST", body: { key } });
      toast(t("اتفعّل النشاط — البرنامج فتح على شاشاته", "Activity enabled"), "ok");
      router.replace("/");
    } catch (e) { err(e); } finally { setBusy(""); }
  }

  if (state === null) return <Page title={t("نوع النشاط", "Activity")}><Spinner /></Page>;

  return (
    <Page title={firstRun ? t("إيه نوع نشاطك؟", "What is your business?") : t("نوع النشاط", "Activity")}
      sub={firstRun
        ? t("اختار النشاط مرة واحدة، والبرنامج بيفتح على شاشاته ومصطلحاته. مفيش أي بيانات بتتمسح.",
            "Choose once; the program opens on its screens and terms. No data is deleted.")
        : t("تغيير النشاط بيفعّل وحدته ويخفي شاشات غيره — البيانات القديمة بتفضل مكانها.",
            "Changing the activity enables its module and hides the others; existing data stays.")}>
      {opts.length === 0 ? <Empty>{t("مفيش أنشطة متاحة", "No activities available")}</Empty> : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {opts.map((o) => {
            const current = state.current === o.key;
            return (
              <Card key={o.key} className={current ? "ring-2 ring-accent" : ""}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-lg font-black">{o.name_ar}</div>
                    <p className="mt-1 text-xs text-mute">{o.line_ar}</p>
                  </div>
                  {current && <span data-act-current={o.key}
                    className="rounded-full bg-accent px-2 py-0.5 text-[11px] font-black text-white">
                    {t("النشاط الحالي", "Current")}</span>}
                </div>
                <div className="mt-3">
                  <Btn data-act-pick={o.key} disabled={current && state.seen && !state.repick || !!busy}
                    onClick={() => void pick(o.key)}>
                    {current && (state.seen && !state.repick)
                      ? t("مفعّل", "Enabled")
                      : busy === o.key ? t("بيفعّل…", "Enabling…")
                      : current ? t("متابعة", "Continue") : t("تفعيل", "Enable")}
                  </Btn>
                </div>
              </Card>);
          })}
        </div>)}
      {state.current && (!state.seen || state.repick) && <p className="mt-4 rounded-xl bg-panel2 px-3 py-2 text-xs font-bold text-mute" data-act-continue-hint>
        {t("النشاط مفعّل بالفعل — دوس «متابعة» على الكارت المعلّم عشان تدخل البرنامج.",
           "The activity is already enabled - press Continue on the marked card to enter.")}
      </p>}
      {!me?.is_superuser && !firstRun && <p className="mt-4 text-xs text-mute">
        {t("تغيير النشاط صلاحية إدارية — كلّم مدير النظام.", "Changing the activity needs an administrator.")}</p>}
    </Page>
  );
}
