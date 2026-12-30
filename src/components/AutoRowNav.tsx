"use client";
/* كل جدول في البرنامج بيتحرك بالعجلة والأسهم، مش الجداول اللي بنتذكر نضيفها بس.

   الشاشات بتستخدم <Table> من ui.tsx وده بيعمل الحركة بنفسه. الشاشات القديمة (المصروفات،
   الخزينة، المشتريات، الباركود…) عاملة <table> بإيديها، فبدل ما نلمس عشرين ملف، المكوّن ده
   بيتحط مرة واحدة في الـlayout ويلقط أي جدول ظهر في الصفحة:

   - العجلة فوق الجدول بتنقل العلامة صف لصف، والصفحة نفسها مابتتسكرولش.
   - الأسهم بتتحكم في الجدول اللي الماوس عليه بس؛ مفيش جدول تحت الماوس = الصفحة بتسكرول عادي.
   - الجدول اللي أصحابه عاملين له حركة بنفسهم (عليه data-nav-list) بنسيبه لهم. */
import { useEffect } from "react";

const MARK = "data-nav-cur";

function rowsOf(table: HTMLTableElement): HTMLElement[] {
  return Array.from(table.querySelectorAll<HTMLElement>("tbody > tr"))
    .filter((r) => r.offsetParent !== null && !r.querySelector("[colspan]"));
}

function isTyping(el: EventTarget | null): boolean {
  const node = el as HTMLElement | null;
  if (!node || !node.tagName) return false;
  const tag = node.tagName.toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || node.isContentEditable === true;
}

/** يمرّر صندوق الجدول بس، مش الصفحة. */
function scrollRowIntoView(table: HTMLTableElement, row: HTMLElement) {
  let el: HTMLElement | null = row.parentElement;
  while (el && el !== table) {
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

export default function AutoRowNav() {
  useEffect(() => {
    const state = new Map<HTMLTableElement, number>();
    let hovered: HTMLTableElement | null = null;

    const paint = (table: HTMLTableElement, index: number) => {
      const rows = rowsOf(table);
      if (!rows.length) return;
      const i = Math.max(0, Math.min(rows.length - 1, index));
      state.set(table, i);
      rows.forEach((r, k) => (k === i ? r.setAttribute(MARK, "1") : r.removeAttribute(MARK)));
      scrollRowIntoView(table, rows[i]);
    };

    const move = (table: HTMLTableElement, delta: number) => {
      const cur = state.get(table);
      paint(table, cur === undefined ? 0 : cur + delta);
    };

    const onWheel = (e: WheelEvent) => {
      if (isTyping(e.target) || Math.abs(e.deltaY) < 1) return;
      const table = (e.target as HTMLElement | null)?.closest?.("table") as HTMLTableElement | null;
      if (!table || table.closest("[data-nav-list]")) return;
      e.preventDefault();
      hovered = table;
      move(table, e.deltaY > 0 ? 1 : -1);
    };

    const onOver = (e: Event) => {
      const table = (e.target as HTMLElement | null)?.closest?.("table") as HTMLTableElement | null;
      hovered = table && !table.closest("[data-nav-list]") ? table : null;
    };

    const onClick = (e: Event) => {
      const table = (e.target as HTMLElement | null)?.closest?.("table") as HTMLTableElement | null;
      if (!table || table.closest("[data-nav-list]")) return;
      const hit = rowsOf(table).findIndex((r) => r.contains(e.target as Node));
      if (hit >= 0) paint(table, hit);
    };

    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e.target)) return;
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      if (!hovered || !hovered.isConnected) return;
      e.preventDefault();
      move(hovered, e.key === "ArrowDown" ? 1 : -1);
    };

    document.addEventListener("wheel", onWheel, { passive: false });
    document.addEventListener("mouseover", onOver);
    document.addEventListener("click", onClick);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("wheel", onWheel);
      document.removeEventListener("mouseover", onOver);
      document.removeEventListener("click", onClick);
      window.removeEventListener("keydown", onKey);
    };
  }, []);
  return null;
}
