"use client";
// A list you can type into. The presets are a shortcut, never a cage: choosing "أخرى…" turns the field
// into free text, and whatever he types is saved into that list and stays selected next time.
import { useEffect, useState } from "react";

export type Option = { value: string; label: string };

export function useSavedList(key: string, base: Option[]): [Option[], (v: Option) => void] {
  const [extra, setExtra] = useState<Option[]>([]);
  useEffect(() => {
    try {
      const raw = JSON.parse(localStorage.getItem("mam_list_" + key) || "[]") as Option[];
      if (Array.isArray(raw)) setExtra(raw.filter((x) => x && x.value));
    } catch { /* first run */ }
  }, [key]);
  const all = [...base, ...extra.filter((x) => !base.some((b) => b.value === x.value))];
  const add = (v: Option) => {
    if (!v.value || all.some((x) => x.value === v.value)) return;
    const next = [...extra, v];
    setExtra(next);
    try { localStorage.setItem("mam_list_" + key, JSON.stringify(next)); } catch { /* storage full */ }
  };
  return [all, add];
}

export default function Combo({
  list, add, value, onChange, label, inputClass = "w-full rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold", otherLabel = "أخرى…",
}: {
  list: Option[];
  add: (v: Option) => void;
  value: string;
  onChange: (v: string) => void;
  label?: string;
  inputClass?: string;
  otherLabel?: string;
}) {
  const [typing, setTyping] = useState(false);
  const [draft, setDraft] = useState("");
  const known = list.some((x) => x.value === value);
  useEffect(() => { if (value && !known) { setTyping(true); setDraft(value); } }, [value, known]);

  const commit = () => {
    const v = draft.trim();
    if (!v) { setTyping(false); return; }
    add({ value: v, label: v });
    onChange(v);
    setTyping(false);
  };

  if (typing) {
    return (
      <div className="flex items-center gap-1">
        <input value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } }}
          aria-label={label} placeholder={label} className={inputClass} data-combo-input />
        <button type="button" onClick={commit} className="rounded-lg bg-accent px-2 py-1 text-[11px] font-black text-white" data-combo-save>حفظ</button>
        <button type="button" onClick={() => { setTyping(false); setDraft(""); }} className="rounded-lg border border-line px-2 py-1 text-[11px] font-bold">×</button>
      </div>
    );
  }
  return (
    <select
      value={known ? value : ""}
      aria-label={label}
      onChange={(e) => { const v = e.target.value; if (v === "__other__") { setTyping(true); setDraft(""); return; } onChange(v); }}
      className={inputClass}
      data-combo
    >
      <option value="">—</option>
      {list.map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}
      <option value="__other__">{otherLabel}</option>
    </select>
  );
}
