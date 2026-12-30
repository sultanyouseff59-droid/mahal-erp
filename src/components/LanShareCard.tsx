"use client";
/* فتح البرنامج لأجهزة الشبكة: مفتاح واحد على اللابتوب، والعنوان اللي بيتكتب في الأجهزة التانية.
   القرار بيتحفظ في ملف بيقراه الشِل قبل التشغيل، فالتغيير بيسري بعد ما البرنامج يتقفل ويتفتح. */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card } from "@/components/ui";

type Info = {
  available?: boolean; enabled?: boolean; ip?: string; port?: number; url?: string;
  restart_required?: boolean; note?: string; listening?: boolean;
  firewall?: { supported?: boolean; rule?: boolean | null; error?: string };
};

export default function LanShareCard() {
  const { t, toast, err } = useApp();
  const [info, setInfo] = useState<Info | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const load = () =>
    api<Info>("desktop/lan-share").then(setInfo).catch(() => setInfo({ available: false }));

  useEffect(() => { void load(); }, []);

  const on = info?.enabled === true;

  async function flip(next: boolean) {
    setBusy(true);
    try {
      const r = await api<Info>("desktop/lan-share", { method: "PUT", body: { enabled: next } });
      setInfo(r);
      setSaved(true);
      toast(next ? t("اتحفظ — اقفل البرنامج وافتحه عشان يفتح على الشبكة", "Saved — restart the app to open it on the network")
                 : t("اتقفل — اقفل البرنامج وافتحه عشان يرجع للابتوب بس", "Off — restart the app to go back to this laptop only"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  // العنوان الأساسي: اللي الموظف بيكتبه في الجهاز التاني (من غير /login).
  const base = (u: string) => String(u || "").replace(/\/+$/, "").replace(/\/login$/, "");

  function copy(text: string) {
    try { void navigator.clipboard.writeText(text); toast(t("اتنسخ", "Copied")); } catch {}
  }

  return (
    <Card title={t("أجهزة الشبكة", "Network devices")}>
      <div data-lan-share className="space-y-3">
        {info?.available === false ? (
          <p className="text-sm text-mute" data-lan-unavailable>
            {info?.note || t("الإعداد ده للنسخة المثبتة على الجهاز.", "This setting is for the installed app.")}
          </p>
        ) : (
          <>
            <div className="flex items-center justify-between gap-3">
              <div className="text-sm font-bold">
                {t("افتح البرنامج لأجهزة الشبكة", "Open the app to network devices")}
              </div>
              <Btn data-lan-toggle size="sm" kind={on ? "danger" : "primary"} disabled={busy}
                   onClick={() => flip(!on)}>
                {on ? t("اقفل", "Turn off") : t("افتح", "Turn on")}
              </Btn>
            </div>

            <div className={"rounded-xl border px-3 py-2 text-[13px] font-bold " +
              (on ? "border-good/40 bg-good/10 text-good" : "border-line bg-panel2 text-mute")}
              data-lan-state={on ? "on" : "off"}>
              {on
                ? t("مفتوح: أي جهاز على نفس شبكة المعرض بيشوف شاشة الدخول", "Open: any device on the shop network sees the sign-in screen")
                : t("مقفول: البرنامج على اللابتوب ده بس (زي قبل كده)", "Closed: this laptop only, as before")}
            </div>

            {on && !info?.listening ? (
              <div className="rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-[12.5px] font-bold text-ink" data-lan-closed>
                <div>{t("الباب مقفول دلوقتي: الأجهزة التانية مش هتوصل للبرنامج.", "The door is closed right now: other devices cannot reach the app.")}</div>
                <div className="mt-1 text-mute">
                  {info?.firewall?.rule === false
                    ? t("قاعدة الفايروول مش موجودة — لازم توافق على نافذة صلاحيات المسؤول مرة واحدة عشان تتضاف.", "The firewall rule is missing - approve the admin prompt once so it can be added.")
                    : t("لو البرنامج اتفتح دلوقتي للتو، اقفله وافتحه تاني عشان يبدأ يقبل من الشبكة.", "If you just turned it on, close and reopen the app so it starts accepting LAN connections.")}
                </div>
              </div>
            ) : null}
            {on && info?.url ? (
              <div>
                <div className="mb-1 text-xs text-mute">{t("العنوان اللي يتكتب في الجهاز التاني", "Address for the other device")}</div>
                <div dir="ltr" data-lan-url data-lan-base={base(info.url || "")}
                     className="select-all break-all rounded-lg bg-panel px-3 py-2 text-center text-[15px] font-black">
                  {info.url}
                </div>
                <div className="mt-2 flex gap-2">
                  <Btn size="sm" kind="soft" className="flex-1" onClick={() => copy(base(info.url || ""))}>
                    {t("انسخ العنوان", "Copy address")}
                  </Btn>
                </div>
              </div>
            ) : null}

            {on && info?.firewall?.supported && info.firewall.rule === false ? (
              <div className="rounded-xl border border-warn/40 bg-warn/10 px-3 py-2 text-[12px] font-bold text-ink" data-lan-fw-missing>
                {t("قاعدة الفايروول «Mahal app» مش موجودة على الجهاز — من غيرها ويندوز بيمنع الموبايل.", "The firewall rule 'Mahal app' is missing - without it Windows blocks the phone.")}
              </div>
            ) : null}

            {saved ? (
              <div className="rounded-xl border border-accent/40 bg-accent/10 px-3 py-2 text-[12.5px] font-bold text-accent"
                   data-lan-restart>
                {t("التغيير بيسري بعد ما تقفل البرنامج وتفتحه من جديد.", "Takes effect after you close and reopen the app.")}
              </div>
            ) : null}

            <p className="text-xs leading-relaxed text-mute">
              {t("لما يبقى مفتوح، الباك اند والويب بيقبلوا من الشبكة، والفايروول بيتفتح للبورت ده على الشبكة الخاصة بس. المفتاح ده قرارك — أي جهاز على الواي فاي هيشوف شاشة الدخول.",
                 "When open, the backend and web accept LAN connections, and the firewall is opened for this port on the private network only. This switch is your decision: any device on the Wi-Fi will see the sign-in screen.")}
            </p>
          </>
        )}
      </div>
    </Card>
  );
}
