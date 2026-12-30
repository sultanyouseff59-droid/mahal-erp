// Light mode leaves a handful of screens with white labels painted for the dark skin: the label
// itself carries text-white while the surface behind it is a light panel. Chasing every one of them
// class by class misses whichever screen nobody opened yet, so in light mode we measure: any text
// that is near-white and sits on a light surface is repainted to the ink colour.
// Accent (orange) surfaces and any gradient/image surface are left alone, and print screens are
// skipped entirely — paper stays paper.

const INK = "rgb(8, 10, 22)";

function numbers(c: string): number[] {
  return (c.match(/[\d.]+/g) || []).map(Number);
}

function lum(c: string): number {
  const p = numbers(c);
  if (p.length < 3) return 255;
  return 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2];
}

function opaque(bg: string): boolean {
  const p = numbers(bg);
  if (p.length < 3) return false;
  return p.length < 4 || p[3] > 0.55;
}

function painted(el: Element | null): boolean {
  let n: Element | null = el;
  for (let i = 0; n && i < 4; i++, n = n.parentElement) {
    const cs = getComputedStyle(n);
    if (cs.backgroundImage && cs.backgroundImage !== "none") return true;
    if (opaque(cs.backgroundColor)) return false;
  }
  return false;
}

function surface(el: Element): string {
  let n: Element | null = el;
  for (let i = 0; n && i < 8; i++, n = n.parentElement) {
    const bg = getComputedStyle(n).backgroundColor;
    if (opaque(bg)) return bg;
  }
  return "rgb(255, 255, 255)";
}

export function fixLightInk(): void {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  if (root.dataset.mode !== "light") return;
  const p = location.pathname;
  if (p.startsWith("/print") || p.startsWith("/barcodes") || p.startsWith("/quote")) return;
  const nodes = document.querySelectorAll<HTMLElement>("body *");
  let budget = 4000;
  nodes.forEach((el) => {
    if (budget-- <= 0) return;
    if (el.dataset.inkFixed === "1") return;
    if (![...el.childNodes].some((n) => n.nodeType === 3 && (n.textContent || "").trim())) return;
    const cs = getComputedStyle(el);
    if (cs.visibility === "hidden" || cs.opacity === "0") return;
    if (lum(cs.color) < 232) return; // not a white label
    if (painted(el)) return; // sits on an accent/gradient/image surface
    if (lum(surface(el)) < 170) return; // the surface behind it is already dark
    el.style.setProperty("color", INK, "important");
    el.dataset.inkFixed = "1";
  });
}

/** Run once now and again whenever the DOM settles (screens render their data after mount). */
export function watchLightInk(): () => void {
  if (typeof document === "undefined") return () => {};
  let timer: number | undefined;
  const run = () => { try { fixLightInk(); } catch {} };
  run();
  const mo = new MutationObserver(() => {
    if (timer) window.clearTimeout(timer);
    timer = window.setTimeout(run, 350);
  });
  mo.observe(document.body, { childList: true, subtree: true });
  const t1 = window.setTimeout(run, 1200);
  const t2 = window.setTimeout(run, 3000);
  return () => { mo.disconnect(); if (timer) window.clearTimeout(timer); window.clearTimeout(t1); window.clearTimeout(t2); undoLightInk(); };
}

/** Dark mode paints its own white labels: drop every inline colour this sweep added. */
export function undoLightInk(): void {
  if (typeof document === "undefined") return;
  document.querySelectorAll<HTMLElement>('[data-ink-fixed="1"]').forEach((el) => {
    el.style.removeProperty("color");
    delete el.dataset.inkFixed;
  });
}
