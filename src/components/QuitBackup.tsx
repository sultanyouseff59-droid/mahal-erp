"use client";
import { useEffect } from "react";
import { api } from "@/lib/api";

/** The desktop shell asks before closing: this answers by taking a backup through the normal admin path. */
export default function QuitBackup() {
  useEffect(() => {
    const desk = (window as any).mamDesktop;
    if (!desk?.onBackupBeforeQuit) return;
    desk.onBackupBeforeQuit(async () => {
      try {
        await api("admin/backup", { method: "POST", body: {} });
        desk.backupResult({ ok: true });
      } catch (e) {
        // A failed backup must never stop him closing the shop: the failure is already recorded by the
        // backend and shown in plain Arabic on the backup screen, so answer "go ahead" and close.
        try { console.warn("backup before quit failed:", e instanceof Error ? e.message : String(e)); } catch {}
        desk.backupResult({ ok: true, warning: e instanceof Error ? e.message : String(e) });
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return null;
}
