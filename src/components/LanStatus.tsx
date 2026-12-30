"use client";
/* حالة الشبكة في الشريط: الجهاز ده متصل بمين (في وضع العميل)، وتحذير لو فيه أكتر من جهاز
   رئيسي على نفس الشبكة — قاعدتين بيانات في محل واحد أخطر من أي عطل. */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";

type Lan = { name?: string; ip?: string; peers?: { ip: string; host: string }[]; peer_count?: number };

export default function LanStatus() {
  const { t } = useApp();
  const [lan, setLan] = useState<Lan | null>(null);
  const [client, setClient] = useState<{ host: string; name: string } | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const q = new URLSearchParams(window.location.search);
    if (q.get("client") === "1") setClient({ host: q.get("host") || "", name: q.get("name") || "" });
  }, []);

  useEffect(() => {
    let alive = true;
    const load = () => api<Lan>("system/lan").then((d) => { if (alive) setLan(d); }).catch(() => {});
    load();
    const id = setInterval(load, 60000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  const peers = lan?.peers ?? [];
  return (
    <>
      {client && (
        <span data-lan-client className="hidden items-center gap-1 rounded-full border border-line bg-panel2 px-2.5 py-1 text-[11px] font-bold text-mute sm:flex">
          {t("متصل بالجهاز الرئيسي", "Connected to the main PC")}
          {": "}<b className="text-ink">{client.name || client.host}</b>
          {client.host ? <span dir="ltr" className="num text-[10.5px] opacity-70">({client.host})</span> : null}
        </span>
      )}
      {peers.length > 0 && (
        <div data-lan-peer-warning className="noprint w-full border-b border-bad/40 bg-bad/15 px-3 py-1.5 text-center text-[12px] font-bold text-bad">
          {t("فيه جهاز رئيسي تاني على نفس الشبكة", "Another main PC is on this network")}
          {": "}{peers.map((p) => `${p.host || "—"} (${p.ip})`).join(" · ")}
          {" — "}{t("لازم واحد بس يكون رئيسي، وإلا البيانات هتتفرق.", "only one may be the main PC.")}
        </div>
      )}
    </>
  );
}
