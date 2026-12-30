"use client";
import { useState } from "react";
import { latinDigits } from "@/lib/format";
import { cx, inputCls } from "./ui";

/** Type a value, press Enter or a comma to add it. Free typing; suggestions are optional. */
export function Chips({ value, onChange, placeholder, suggestions = [], id, latin }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string; suggestions?: string[]; id: string; latin?: boolean }) {
  const [txt, setTxt] = useState("");
  function commit(raw: string) {
    const parts = raw.split(latin ? /[,،\n\s]+/ : /[,،\n]/).map((x) => (latin ? latinDigits(x) : x).trim()).filter(Boolean);
    if (!parts.length) return;
    const have = new Set(value.map((x) => x.toLowerCase()));
    const add: string[] = [];
    for (const p of parts) if (!have.has(p.toLowerCase())) { have.add(p.toLowerCase()); add.push(p); }
    onChange([...value, ...add]); setTxt("");
  }
  return (
    <div className={cx(inputCls, "flex flex-wrap items-center gap-1.5 !py-1.5")}>
      {value.map((v) => <span key={v} className="inline-flex items-center gap-1 rounded-lg bg-accent/20 px-2 py-1 text-sm font-bold text-accent">{v}
        <button type="button" aria-label="remove" className="text-base leading-none opacity-70 hover:opacity-100" onClick={() => onChange(value.filter((x) => x !== v))}>×</button></span>)}
      <input list={id} value={txt} onChange={(e) => { const x = e.target.value; if (latin ? /[,،\s]/.test(x) : /[,،]/.test(x)) commit(x); else setTxt(x); }}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit(txt); } else if (e.key === "Backspace" && !txt && value.length) onChange(value.slice(0, -1)); }}
        onBlur={() => commit(txt)} placeholder={value.length ? "" : placeholder} className="min-w-[6rem] flex-1 bg-transparent py-1 text-sm outline-none" />
      <datalist id={id}>{suggestions.filter((s) => !value.includes(s)).map((s) => <option key={s} value={s} />)}</datalist>
    </div>);
}
