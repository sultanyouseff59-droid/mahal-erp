// A table head must sit exactly over its own cells: same column, same alignment. Column widths
// already match because the head and the body live in one table, but a header cell defaults to
// centred text while the cells under it may start at the edge — which is what makes a label look
// like it belongs to the neighbouring column. This copies each column's alignment from its data
// cells onto its header cell, so every label lines up with what it describes.

function alignOf(el: HTMLElement): string {
  const a = getComputedStyle(el).textAlign;
  return a === "start" || a === "end" || a === "center" || a === "left" || a === "right" ? a : "start";
}

export function alignTableHeaders(): void {
  if (typeof document === "undefined") return;
  document.querySelectorAll<HTMLTableElement>("table").forEach((table) => {
    const headRow = table.tHead?.rows?.[0];
    if (!headRow) return;
    const body = table.tBodies?.[0];
    if (!body) return;
    const dataRow = [...body.rows].find((r) => r.cells.length === headRow.cells.length);
    if (!dataRow) return;
    for (let i = 0; i < headRow.cells.length; i++) {
      const th = headRow.cells[i];
      const td = dataRow.cells[i];
      if (!th || !td) continue;
      const want = alignOf(td);
      if (th.style.textAlign !== want) th.style.textAlign = want;
    }
  });
}

/** Run on mount and whenever the DOM settles, so tables that render after their data still line up. */
export function watchTableHeads(): () => void {
  if (typeof document === "undefined") return () => {};
  let timer: number | undefined;
  const run = () => { try { alignTableHeaders(); } catch {} };
  run();
  const mo = new MutationObserver(() => {
    if (timer) window.clearTimeout(timer);
    timer = window.setTimeout(run, 250);
  });
  mo.observe(document.body, { childList: true, subtree: true });
  const t1 = window.setTimeout(run, 900);
  const t2 = window.setTimeout(run, 2500);
  return () => { mo.disconnect(); if (timer) window.clearTimeout(timer); window.clearTimeout(t1); window.clearTimeout(t2); };
}
