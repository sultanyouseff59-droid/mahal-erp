"use client";
import { ReactNode, useEffect, useState } from "react";
import { createPortal } from "react-dom";

/** A paper document that is hidden on screen and is the only thing printed by window.print(). */
export function PrintDoc({ children, size = "A5" }: { children: ReactNode; size?: "A4" | "A5" }) {
  const [m, setM] = useState(false); useEffect(() => setM(true), []);
  if (!m) return null;
  return createPortal(<div className="print-root" data-print-area dir="rtl" style={{ position: "absolute", left: "-99999px", top: 0, width: size === "A4" ? "190mm" : "132mm", color: "#000", background: "#fff", fontFamily: '"Segoe UI","Noto Naskh Arabic",Tahoma,Arial,sans-serif' }}>
    <style dangerouslySetInnerHTML={{ __html: `@page{size:${size};margin:8mm}@media print{body>*:not(.print-root){display:none !important}html,body{background:#fff !important;height:auto !important;overflow:visible !important}.print-root{position:static !important;left:auto !important;display:block !important}}` }} />
    {children}</div>, document.body);
}
