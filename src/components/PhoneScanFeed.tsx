"use client";
// The one thing that carries a phone scan onto a desktop screen. While a screen that already
// listens for `mam-scan` is open (the till does), it asks the laptop's own queue for anything the
// phone sent and hands each new code over exactly as if a hardware scanner had read it. Nothing
// else here knows about the till, so moving the landing point later is one line on that screen.
import { useEffect } from "react";
import { api } from "@/lib/api";

const POLL_MS = 1500;
type Feed = { items?: { id: number; code: string }[]; last?: number };

export default function PhoneScanFeed() {
  useEffect(() => {
    let after: number | null = null; // null until the first look, so nothing old is replayed
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const tick = async () => {
      try {
        const r = await api<Feed>("scan-bridge/next", { query: { after: String(after ?? 0) } });
        if (stop) return;
        // The queue lives in the laptop's memory, so its counter starts again from zero when the
        // program restarts. The first answer only records where the counter stands: no replay, and
        // no invented codes.
        if (after == null) after = Number(r?.last) || 0;
        else {
          const last = Number(r?.last) || 0;
          // A lower counter means the program was restarted and began again from zero: follow it
          // instead of ignoring everything until it climbs back past the old number.
          if (last < after) after = 0;
          for (const it of r?.items ?? []) {
            const id = Number(it?.id) || 0;
            if (id <= after) continue;
            after = id;
            const code = String(it?.code ?? "");
            if (code) window.dispatchEvent(new CustomEvent("mam-scan", { detail: { code, from: "phone" } }));
          }
          if (last > after) after = last; // entries already consumed elsewhere
        }
      } catch { /* bridge off, session gone, laptop busy: his screen stays quiet */ }
      if (!stop) timer = setTimeout(tick, POLL_MS);
    };
    timer = setTimeout(tick, 500);
    return () => { stop = true; if (timer) clearTimeout(timer); };
  }, []);
  return null;
}
