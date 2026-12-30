"use client";
/* حقول الصنف حسب نوع النشاط — من تعريف الإعداد على السيرفر، مش من أعمدة مكتوبة في الشاشة.

   الشاشة بتقرا `GET /industry` (fields: label/type/required/options) و`GET /industry/values/item/{id}`،
   وبتحفظ بـ PUT على نفس المسار. السيرفر هو اللي بيتحقق (نوع القيمة، الإجباري، إن الحقل من النوع
   الحالي)، والقيمة بتتكتب في جدول السمات + العمود القديم أثناء الترحيل. */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Field, Input, useAsync } from "@/components/ui";

type Def = { key: string; label_ar: string; label_en: string; type: string; options: string[];
  labels?: Record<string, string>; required: boolean; column: string | null; sort: number };
type Bundle = { type: string; name_ar: string; name_en: string; fields: Def[] };

export default function IndustryFields({ entityId }: { entityId: number }) {
  const { t, lang, toast, err } = useApp();
  const ar = lang === "ar";
  const ind = useAsync<Bundle>(() => api("industry"), []);
  const vals = useAsync<{ values: Record<string, unknown> }>(
    () => api(`industry/values/item/${entityId}`), [entityId]);
  const [form, setForm] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (vals.data) setForm(vals.data.values ?? {}); }, [vals.data]);

  const fields = (ind.data?.fields ?? []).slice().sort((a, b) => a.sort - b.sort);
  if (!entityId || !fields.length) return null;
  const label = (f: Def) => (ar ? f.label_ar : f.label_en);
  const set = (k: string, v: unknown) => setForm((x) => ({ ...x, [k]: v }));

  // التسمية عربي والتخزين إنجليزي: نعرض «مباعة» ونحفظ sold.
  const optLabel = (f: Def, v: string) => (f.labels ?? {})[v] ?? v;
  const optValue = (f: Def, shown: string) => {
    const hit = Object.entries(f.labels ?? {}).find(([, lab]) => lab === shown.trim());
    return hit ? hit[0] : shown.trim();
  };
  // التاريخ بيظهر يوم/شهر/سنة زي باقي البرنامج، وبيتحول ISO وقت الحفظ.
  const isoToDmy = (v: string) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v.trim());
    return m ? `${m[3]}/${m[2]}/${m[1]}` : v;
  };
  const dmyToIso = (v: string) => {
    const t = v.trim().replace(/[.\-]/g, "/");
    const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(t);
    return m ? `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : v;
  };

  const save = async () => {
    setBusy(true);
    try {
      // بنبعت حقول النوع الحالي بس: قيم نوع تاني بتفضل في القاعدة ومش بنلمسها، والسيرفر
      // بيرفض أي حقل مش من النوع الحالي (وده صح).
      const mine = new Map(fields.map((f) => [f.key, f]));
      const payload = Object.fromEntries(Object.entries(form)
        .filter(([k]) => mine.has(k))
        .map(([k, v]) => [k, mine.get(k)?.type === "date" && typeof v === "string" ? dmyToIso(v) : v]));
      await api(`industry/values/item/${entityId}`, { method: "PUT", body: { values: payload } });
      toast(t("تم حفظ بيانات النوع", "Type fields saved"));
      vals.reload();
    } catch (e) { err(e); } finally { setBusy(false); }
  };

  return (
    <div data-industry-fields={ind.data?.type} className="rounded-xl border border-line bg-panel2 p-2">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="text-[12px] font-black">
          {t(`حقول ${ind.data?.name_ar ?? ""}`, `${ind.data?.name_en ?? ""} fields`)}
        </span>
        <button type="button" data-if-save onClick={save} disabled={busy}
          className="rounded-lg bg-accent px-3 py-1 text-[11.5px] font-black text-white disabled:opacity-40">
          {t("حفظ الحقول", "Save fields")}
        </button>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {fields.map((f) => {
          const value = form[f.key];
          if (f.type === "bool") {
            return (
              <label key={f.key} className="mt-5 flex items-center gap-2 text-sm font-bold">
                <input data-if={f.key} type="checkbox" checked={!!value}
                  onChange={(e) => set(f.key, e.target.checked)} />
                {label(f)}
              </label>
            );
          }
          return (
            <Field key={f.key} label={label(f) + (f.required ? " *" : "")}>
              {f.type === "choice" && f.options?.length ? (
                <>
                  <Input data-if={f.key} list={`if-${f.key}`} value={optLabel(f, String(value ?? ""))}
                    onChange={(e) => set(f.key, optValue(f, e.target.value))} />
                  <datalist id={`if-${f.key}`}>
                    {f.options.map((o) => <option key={o} value={optLabel(f, o)} />)}
                  </datalist>
                </>
              ) : f.type === "date" ? (
                <Input data-if={f.key} dir="ltr" inputMode="numeric" placeholder="يوم/شهر/سنة"
                  value={isoToDmy(String(value ?? ""))}
                  onChange={(e) => set(f.key, e.target.value)} />
              ) : (
                <Input data-if={f.key} dir={f.type === "number" || f.type === "date" ? "ltr" : undefined}
                  type={f.type === "date" ? "date" : "text"}
                  inputMode={f.type === "number" ? "decimal" : undefined}
                  value={String(value ?? "")}
                  onChange={(e) => set(f.key, e.target.value)} />
              )}
            </Field>
          );
        })}
      </div>
    </div>
  );
}
