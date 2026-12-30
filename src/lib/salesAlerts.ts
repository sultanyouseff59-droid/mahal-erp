/** Sales-side notifications, kept apart from the system/external alerts.
 *  Stored per user in localStorage and announced with a window event so the bell updates live. */
export type SalesAlert = { id: string; number: string; total: number; ts: number };

const K = (uid?: unknown) => "mam_sales_alerts_" + String(uid ?? "0");
const R = (uid?: unknown) => "mam_sales_alerts_read_" + String(uid ?? "0");

export function salesAlerts(uid?: unknown): SalesAlert[] {
  try { const v = JSON.parse(localStorage.getItem(K(uid)) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}
export function salesRead(uid?: unknown): string[] {
  try { const v = JSON.parse(localStorage.getItem(R(uid)) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}
export function pushSalesAlert(a: SalesAlert, uid?: unknown) {
  try {
    const list = [a, ...salesAlerts(uid)].slice(0, 100);
    localStorage.setItem(K(uid), JSON.stringify(list));
    window.dispatchEvent(new Event("mam-sales-alerts"));
  } catch {}
}
export function markSalesRead(ids: string[], uid?: unknown) {
  try {
    const u = Array.from(new Set([...salesRead(uid), ...ids])).slice(-300);
    localStorage.setItem(R(uid), JSON.stringify(u));
    window.dispatchEvent(new Event("mam-sales-alerts"));
  } catch {}
}

/** Held (pending) invoices: one list in localStorage that both the sales bell and the sales page read.
 *  Opening or reading the list never removes an entry. Only resuming it (which completes the sale)
 *  or cancelling it takes it out, so the badge always equals the number of open held invoices. */
export const POS_HOLDS_KEY = "mam_pos_holds";
export const POS_HOLDS_EVENT = "mam-pos-holds";

/** Held sales now live on the server (sales_invoices with status 'held'), because a held sale owns a
 *  stock reservation and a promise kept in one browser is not a promise. This cache keeps the bell
 *  rendering synchronously while the list is refreshed in the background. */
let holdsCache: any[] = [];

export function posHolds(): any[] { return holdsCache; }

function shape(inv: any): any {
  return { id: String(inv.id), number: inv.number, ts: new Date(inv.created_at ?? Date.now()).getTime(),
           customerName: inv.customer_name ?? "", total: Number(inv.total ?? 0), lines: inv.lines ?? [], invoice: inv };
}

export async function refreshHolds(): Promise<any[]> {
  try {
    const { api } = await import("@/lib/api");
    const list = await api<any[]>("sales/invoices", { query: { status: "held", limit: 100 } });
    holdsCache = (Array.isArray(list) ? list : []).map(shape);
    window.dispatchEvent(new Event(POS_HOLDS_EVENT));
  } catch { /* offline: keep what we had */ }
  return holdsCache;
}

/** Anything held in this browser before the move to the server is turned into a real held sale once. */
export async function migrateLocalHolds(): Promise<void> {
  let old: any[] = [];
  try { old = JSON.parse(localStorage.getItem(POS_HOLDS_KEY) || "[]"); } catch { old = []; }
  if (!Array.isArray(old) || !old.length) return;
  const { api } = await import("@/lib/api");
  for (const h of old) {
    try {
      await api("sales/invoices", { method: "POST", body: { warehouse_id: h.warehouseId ?? h.warehouse_id, hold: true,
        customer_name: h.customerName || undefined,
        lines: (h.lines ?? []).map((l: any) => ({ variant_id: l.v?.variant_id ?? l.variant_id, qty: l.qty, unit_price: l.price })) } });
    } catch { /* a line that cannot be reserved now is skipped; the local list is cleared below */ }
  }
  try { localStorage.removeItem(POS_HOLDS_KEY); } catch {}
  await refreshHolds();
}
export function setPosHolds(list: any[]) {
  try { localStorage.setItem(POS_HOLDS_KEY, JSON.stringify(list)); window.dispatchEvent(new Event(POS_HOLDS_EVENT)); } catch {}
}
export function removePosHold(id: string) { setPosHolds(posHolds().filter((h) => h && h.id !== id)); }
export function holdTotal(h: any): number {
  if (h?.total !== undefined && h?.invoice) return Number(h.total);
  const lines = Array.isArray(h?.lines) ? h.lines : [];
  return lines.reduce((a: number, l: any) => a + Number(l?.qty ?? 0) * Number(l?.price ?? 0), 0);
}

/** Cancel a held sale on the server and give its pieces back to the shelf. */
export async function cancelHold(id: string): Promise<void> {
  const { api } = await import("@/lib/api");
  try { await api(`sales/invoices/${id}/cancel-held`, { method: "POST", body: {} }); } catch {}
  await refreshHolds();
}
