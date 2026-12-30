// Tables are read with the keyboard, not the mouse: the wheel moves a highlighted row up and down
// (the way a grid behaves) and the arrow keys do the same once a row is highlighted. Enter opens the
// highlighted row. Typing in a field always wins — the nav steps aside whenever an input has focus.

type Row = HTMLTableRowElement;

let active: Row | null = null;

// الصفوف بتتحفظ لكل جدول: كل نداء كان بيعمل querySelectorAll + offsetParent لكل صف
// (يعني layout كامل مع كل حركة عجلة). بنتأكد إن عدد الصفوف زي ما هو، وإلا نعيد الحساب.
const rowCache = new WeakMap<HTMLTableElement, { n: number; rows: Row[] }>();

function rowsOf(table: HTMLTableElement | null): Row[] {
  if (!table) return [];
  const body = table.tBodies && table.tBodies.length ? table.tBodies[0] : table;
  const count = body ? body.rows.length : 0;
  const hit = rowCache.get(table);
  if (hit && hit.n === count) return hit.rows;
  const rows = body ? [...body.rows].filter((r) => r.offsetParent !== null) : [];
  rowCache.set(table, { n: count, rows });
  return rows;
}

function tableOf(el: Element | null): HTMLTableElement | null {
  return el ? el.closest("table") : null;
}

function firstTable(): HTMLTableElement | null {
  const all = [...document.querySelectorAll<HTMLTableElement>("table")];
  return all.find((t) => rowsOf(t).length > 0) ?? null;
}

function typing(): boolean {
  const el = document.activeElement as HTMLElement | null;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

function setActive(row: Row | null) {
  if (active && active !== row) active.removeAttribute("data-row-active");
  active = row;
  if (!active) return;
  active.setAttribute("data-row-active", "1");
}

function step(dir: number, table?: HTMLTableElement | null) {
  const t = table ?? tableOf(active) ?? firstTable();
  const rows = rowsOf(t);
  if (!rows.length) return;
  const i = active ? rows.indexOf(active) : -1;
  const next = i < 0 ? (dir > 0 ? 0 : rows.length - 1) : Math.max(0, Math.min(rows.length - 1, i + dir));
  const row = rows[next];
  if (!row) return;
  setActive(row);
  row.scrollIntoView({ block: "nearest" });
}

function openActive() {
  if (!active) return;
  const hit = active.querySelector<HTMLElement>("button, a, input, [role=button]");
  if (hit) hit.click();
  else active.click();
}

export function mountTableNav(): () => void {
  if (typeof document === "undefined") return () => {};

  // pointerover بدل mousemove: بيتنادى لما الماوس يدخل عنصر جديد بس، مش مع كل بكسل
  const onMove = (e: Event) => {
    if (typing()) return;
    const row = (e.target as Element | null)?.closest?.("tr") as Row | null;
    if (!row || !row.closest("table")) return;
    if (row.parentElement && row.parentElement.tagName === "THEAD") return;
    if (row === active) return;
    setActive(row);
  };

  const onWheel = (e: WheelEvent) => {
    if (typing()) return;
    const table = tableOf(e.target as Element | null);
    if (!table) return;
    const rows = rowsOf(table);
    if (rows.length < 2) return;
    if (Math.abs(e.deltaY) < 1) return;
    e.preventDefault();
    step(e.deltaY > 0 ? 1 : -1, table);
  };

  const onKey = (e: KeyboardEvent) => {
    if (typing()) return;
    const key = e.key;
    if (key === "ArrowDown" || key === "ArrowUp") {
      const table = tableOf(active) ?? firstTable();
      if (!table) return;
      e.preventDefault();
      step(key === "ArrowDown" ? 1 : -1, table);
      return;
    }
    if (key === "Enter" && active) {
      e.preventDefault();
      openActive();
      return;
    }
    if (key === "Escape") setActive(null);
  };

  document.addEventListener("pointerover", onMove, true);
  document.addEventListener("wheel", onWheel, { capture: true, passive: false });
  document.addEventListener("keydown", onKey, true);
  return () => {
    document.removeEventListener("pointerover", onMove, true);
    document.removeEventListener("wheel", onWheel, true);
    document.removeEventListener("keydown", onKey, true);
    setActive(null);
  };
}
