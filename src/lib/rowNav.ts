"use client";
/* One behaviour for every list in the app: the mouse wheel over the list, or the up/down arrow keys,
   moves the selection from row to row. Screens pass their own rows and their own selection setter, so
   whatever panel is linked to the selected row follows automatically. Typing in a field is never
   hijacked, and the wheel only moves the selection while the pointer is over the list itself. */
import { useEffect, type RefObject } from "react";

type RowNavOptions = {
  /** the scrolling list element the pointer has to be over for the wheel to move the selection */
  containerRef: RefObject<HTMLElement | null>;
  /** how many rows the list currently shows */
  count: number;
  /** index of the selected row, -1 when nothing is selected */
  index: number;
  /** called with the new index */
  onIndex: (index: number) => void;
  /** set false to switch the behaviour off for a screen */
  enabled?: boolean;
};

function isTyping(el: EventTarget | null): boolean {
  const node = el as HTMLElement | null;
  if (!node || !node.tagName) return false;
  const tag = node.tagName.toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || node.isContentEditable === true;
}

export function useRowNav({ containerRef, count, index, onIndex, enabled = true }: RowNavOptions) {
  useEffect(() => {
    if (!enabled || count <= 0) return;
    const clamp = (i: number) => Math.max(0, Math.min(count - 1, i));
    const move = (delta: number) => onIndex(clamp((index < 0 ? 0 : index) + delta));

    const box = containerRef.current;
    const onWheel = (e: WheelEvent) => {
      if (isTyping(e.target)) return;
      if (Math.abs(e.deltaY) < 1) return;
      e.preventDefault();
      move(e.deltaY > 0 ? 1 : -1);
    };
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e.target)) return;
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Home" && !e.shiftKey) { e.preventDefault(); onIndex(0); }
      else if (e.key === "End" && !e.shiftKey) { e.preventDefault(); onIndex(count - 1); }
    };

    box?.addEventListener("wheel", onWheel, { passive: false });
    window.addEventListener("keydown", onKey);
    return () => {
      box?.removeEventListener("wheel", onWheel);
      window.removeEventListener("keydown", onKey);
    };
  }, [containerRef, count, index, onIndex, enabled]);
}

/* Tables that have no selection state of their own still move: the wheel over the table, or the arrow
   keys, put a marker on one row and the rule in globals.css paints it. The arrow keys drive the table
   the pointer is over, otherwise the only table on the page. */
type ListEntry = { move: (delta: number) => void };
const lists = new Map<HTMLElement, ListEntry>();
let activeList: HTMLElement | null = null;

function keyHandler(e: KeyboardEvent) {
  if (isTyping(e.target)) return;
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  // الجدول اللي الماوس عليه (أو اللي دخلناه بالماوس آخر مرة). مفيش جدول = الصفحة بتعمل scroll عادي.
  const target = activeList && lists.has(activeList) ? activeList : null;
  if (!target) return;
  const entry = lists.get(target);
  if (!entry) return;
  e.preventDefault();
  entry.move(e.key === "ArrowDown" ? 1 : -1);
}

if (typeof window !== "undefined") window.addEventListener("keydown", keyHandler);

type ListOptions = {
  /** what counts as one row: a table row by default, or a card list's own items */
  selector?: string;
  /** move the real selection by clicking the row, for lists that already have one */
  clickOnMove?: boolean;
};

/** بيمرّر الصندوق اللي حوالين الجدول بس، ومابيحرّكش الصفحة كلها. */
function scrollRowIntoView(box: HTMLElement, row: HTMLElement) {
  let el: HTMLElement | null = row.parentElement;
  while (el && el !== box) {
    const style = window.getComputedStyle(el);
    if (/(auto|scroll)/.test(style.overflowY) && el.scrollHeight > el.clientHeight) break;
    el = el.parentElement;
  }
  if (!el) return;
  const r = row.getBoundingClientRect();
  const b = el.getBoundingClientRect();
  if (r.top < b.top) el.scrollTop -= b.top - r.top + 4;
  else if (r.bottom > b.bottom) el.scrollTop += r.bottom - b.bottom + 4;
}

export function useRowListNav(containerRef: RefObject<HTMLElement | null>, options: ListOptions = {}) {
  const { selector = "tbody > tr, [data-nav-row]", clickOnMove = false } = options;
  useEffect(() => {
    let cur = -1;
    let attached: HTMLElement | null = null;

    const rowsOf = (box: HTMLElement) => Array.from(box.querySelectorAll<HTMLElement>(selector))
      .filter((r) => r.offsetParent !== null && !r.querySelector("[colspan]"));
    const paint = (box: HTMLElement, i: number) => {
      const list = rowsOf(box);
      if (!list.length) return;
      cur = Math.max(0, Math.min(list.length - 1, i));
      list.forEach((r, k) => { if (k === cur) r.setAttribute("data-nav-cur", "1"); else r.removeAttribute("data-nav-cur"); });
      scrollRowIntoView(box, list[cur]);
      if (clickOnMove) list[cur].click();
    };

    const attach = (box: HTMLElement) => {
      attached = box;
      box.setAttribute("data-nav-list", "1");
      const move = (d: number) => paint(box, cur < 0 ? 0 : cur + d);
      const onWheel = (e: WheelEvent) => {
        if (isTyping(e.target) || Math.abs(e.deltaY) < 1) return;
        e.preventDefault();
        activeList = box;
        move(e.deltaY > 0 ? 1 : -1);
      };
      const onEnter = () => { activeList = box; };
      const onLeave = () => { if (activeList === box) activeList = null; };
      const onClick = (e: MouseEvent) => {
        const hit = rowsOf(box).findIndex((r) => r.contains(e.target as Node));
        if (hit >= 0) paint(box, hit);
      };
      box.addEventListener("wheel", onWheel, { passive: false });
      box.addEventListener("mouseenter", onEnter);
      box.addEventListener("mouseleave", onLeave);
      box.addEventListener("click", onClick);
      lists.set(box, { move });
      (box as HTMLElement & { __navOff?: () => void }).__navOff = () => {
        box.removeEventListener("wheel", onWheel);
        box.removeEventListener("mouseenter", onEnter);
        box.removeEventListener("mouseleave", onLeave);
        box.removeEventListener("click", onClick);
        lists.delete(box);
        if (activeList === box) activeList = null;
      };
    };

    /* the list may only exist after its data arrives: keep looking for a short while */
    let tries = 0;
    let raf = 0;
    const look = () => {
      const box = containerRef.current;
      if (box) { attach(box); return; }
      if (tries++ < 240) raf = requestAnimationFrame(look);
    };
    look();

    return () => {
      if (raf) cancelAnimationFrame(raf);
      const off = (attached as (HTMLElement & { __navOff?: () => void }) | null)?.__navOff;
      if (off) off();
      attached = null;
    };
  }, [containerRef, selector, clickOnMove]);
}
