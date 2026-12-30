"use client";
// جرد السيارات: جلسة واحدة مفتوحة، مسح بالشاسيه/اللوحة/الكود، والعجز بيظهر بعد الإقفال بس.
// الجرد ما بيعدّلش ولا بيحذف أي حاجة — بيسجّل اللي اتجرد واللي لسه.
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, cx, useAsync } from "@/components/ui";

type Car = { product_id: number; name: string; display_name: string; code: string; chassis_no: string | null;
  plate_no: string | null; status: string; status_label: string; counted: boolean; by_code: string | null; cost: number };
type Extra = { id: number; code: string; note: string | null };
type Payload = { open: boolean; id?: number; note?: string | null; opened_at?: string | null; closed_at?: string | null;
  total?: number; counted?: number; pending_count?: number; missing_count?: number; cars?: Car[]; extras?: Extra[];
  extras_count?: number; shortage?: Car[]; shortage_total?: number; closed_by_name?: string | null };

export default function StocktakePage() {
  const { t, can, toast, err } = useApp();
  const mayEdit = can("cars.update");
  const cur = useAsync<Payload>(() => api<Payload>("cars/stocktake/current"), []);
  const [code, setCode] = useState("");
  const [q, setQ] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [closeOpen, setCloseOpen] = useState(false);
  const [extra, setExtra] = useState<{ code: string; note: string } | null>(null);
  // الكود اللي مالقاش عربية: بيتسجل كعربية غير مسجلة بضغطة، مش المستخدم يعيد كتابته
  const [missed, setMissed] = useState("");

  const d = cur.data;
  const open = Boolean(d?.open);
  const cars = d?.cars ?? [];
  const shown = q.trim() ? cars.filter((c) => [c.display_name, c.code, c.chassis_no, c.plate_no]
    .some((v) => (v || "").toLowerCase().includes(q.trim().toLowerCase()))) : cars;

  async function run(fn: () => Promise<void>) { setBusy(true); try { await fn(); } catch (e) { err(e); } finally { setBusy(false); } }

  const start = () => run(async () => {
    await api("cars/stocktake/open", { method: "POST" });
    toast(t("اتفتح جرد جديد", "A new stocktake is open")); setMsg(null); cur.reload();
  });

  const scan = () => run(async () => {
    const c = code.trim();
    if (!c) { setMsg({ ok: false, text: t("اكتب الكود أو امسحه الأول", "Type or scan the code first") }); return; }
    if (!d?.id) return;
    const r = await api<{ found: boolean; already?: boolean; sold?: boolean; message?: string }>(
      `cars/stocktake/${d.id}/scan`, { method: "POST", body: { code: c } });
    setMissed("");
    if (r.sold) setMsg({ ok: false, text: r.message || t("العربية متباعة", "Sold car") });
    else if (!r.found) {
      setMissed(c);
      setMsg({ ok: false, text: t(`مفيش عربية بالكود ${c} — سجّلها كعربية غير مسجلة`, `No car with ${c} — record it as unlisted`) });
    } else setMsg({ ok: true, text: r.already ? t("العربية دي متسجلة في الجرد قبل كده", "Already counted") : t("اتجردت", "Counted") });
    setCode(""); cur.reload();
  });

  const addExtra = () => run(async () => {
    if (!extra || !d?.id) return;
    await api(`cars/stocktake/${d.id}/extra`, { method: "POST", body: { code: extra.code.trim(), note: extra.note.trim() || null } });
    setExtra(null); toast(t("اتسجلت عربية غير مسجلة", "Unlisted car recorded")); cur.reload();
  });

  const close = () => run(async () => {
    if (!d?.id) return;
    await api(`cars/stocktake/${d.id}/close`, { method: "POST", body: { confirm: true } });
    setCloseOpen(false); toast(t("اتقفل الجرد", "Stocktake closed")); cur.reload();
  });

  return (
    <Page title={t("جرد السيارات", "Car stocktake")} sub={t("الجرد بيسجّل بس — مفيش تعديل ولا حذف، والعجز بيتحسب بعد الإقفال", "The stocktake only records — nothing is edited or deleted, and shortage is calculated after closing")}
      action={!open && mayEdit ? <Btn onClick={start} disabled={busy} data-st-new>+ {t("جرد جديد", "New stocktake")}</Btn> : undefined}>
      {cur.error ? <Card><p className="text-sm font-bold text-bad">{friendly(cur.error)}</p></Card> : null}

      {d && <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[[t("إجمالي", "Total"), d.total ?? 0], [t("تم جرده", "Counted"), d.counted ?? 0],
          [t("لسه", "Pending"), d.pending_count ?? 0],
          [open ? t("عجز", "Shortage") : t("عجز بعد الإقفال", "Shortage"), d.shortage_total ?? 0]].map(([k, v], i) => (
          <Card key={i}><div className="text-xs font-bold text-mute">{k as string}</div>
            <div className="num mt-1 text-2xl font-extrabold" data-st-counter={i}>{i === 3 ? money(v as number) : (v as number)}</div></Card>
        ))}
      </div>}

      {open && <Card title={t("امسح أو اكتب الكود", "Scan or type the code")}>
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-[240px] flex-1">
            <Field label={t("الشاسيه أو اللوحة أو كود الصنف", "Chassis, plate or item code")}>
              <Input value={code} onChange={(e) => setCode(e.target.value)} autoFocus data-st-code
                onKeyDown={(e) => { if (e.key === "Enter") scan(); }} placeholder={t("امسح بالكاميرا أو اكتب", "Scan with the camera or type")} />
            </Field>
          </div>
          <Btn onClick={scan} disabled={busy} data-st-scan>{t("جرد", "Count")}</Btn>
          <Btn kind="ghost" onClick={() => setExtra({ code: "", note: "" })} data-st-extra>+ {t("عربية غير مسجلة", "Unlisted car")}</Btn>
        </div>
        {msg && <div className="mt-2 flex flex-wrap items-center gap-2">
          <p className={cx("text-sm font-bold", msg.ok ? "text-ok" : "text-bad")} data-st-msg>{msg.text}</p>
          {missed && <Btn kind="ghost" size="sm" data-st-unlisted onClick={() => setExtra({ code: missed, note: "" })}>
            {t("سجّلها كعربية غير مسجلة", "Record it as unlisted")}</Btn>}
        </div>}
      </Card>}

      {d?.id !== undefined && <Card className="mt-3" title={open ? t("عربيات الجرد", "Cars in this stocktake") : t("آخر جرد", "Last stocktake")}>
        <div className="mb-3 max-w-[320px]">
          <Field label={t("بحث في القايمة", "Filter the list")}>
            <Input value={q} onChange={(e) => setQ(e.target.value)} data-st-search />
          </Field>
        </div>
        <Table head={[t("العربية", "Car"), t("الكود", "Code"), t("الشاسيه", "Chassis"), t("اللوحة", "Plate"), t("الحالة", "Status"), t("الجرد", "Counted")]}>
          {shown.map((c) => (
            <tr key={c.product_id} data-st-row={c.product_id}>
              <Td className="font-bold">{c.display_name || c.name}</Td>
              <Td className="num">{c.code}</Td>
              <Td className="num">{c.chassis_no || "—"}</Td>
              <Td className="num">{c.plate_no || "—"}</Td>
              <Td>{c.status_label || "—"}</Td>
              <Td className={c.counted ? "font-bold text-ok" : "text-mute"}>{c.counted ? t("اتجردت", "Counted") : t("لسه", "Pending")}</Td>
            </tr>
          ))}
        </Table>
        {shown.length === 0 && <p className="py-6 text-center text-sm text-mute" data-st-empty>{t("مفيش عربيات مطابقة", "No matching cars")}</p>}
        {open && <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-mute">{t("العجز بيتحسب بعد الإقفال، ومش بيعدّل أي حاجة لوحده.", "Shortage is calculated after closing, and nothing is changed automatically.")}</span>
          <Btn kind="ghost" onClick={() => setCloseOpen(true)} disabled={busy} data-st-close-open>{t("إقفال الجرد", "Close the stocktake")}</Btn>
        </div>}
        {!open && (d.shortage?.length ?? 0) > 0 && <div className="mt-3">
          <div className="mb-1 text-xs font-bold text-mute">{t("العجز المسجل", "Recorded shortage")}</div>
          <Table head={[t("العربية", "Car"), t("الشاسيه", "Chassis"), t("التكلفة", "Cost")]}>
            {(d.shortage ?? []).map((s) => <tr key={s.product_id} data-st-short={s.product_id}>
              <Td className="font-bold">{s.display_name || s.name}</Td><Td className="num">{s.chassis_no || "—"}</Td>
              <Td className="num">{money(s.cost)}</Td></tr>)}
          </Table>
        </div>}
      </Card>}

      <Modal open={closeOpen} onClose={() => setCloseOpen(false)} title={t("تأكيد إقفال الجرد", "Confirm closing")}>
        <p className="text-sm">{t(`لسه ${d?.pending_count ?? 0} عربية ما اتجردتش. لو أقفلت، دول بيتسجلوا عجز — والإقفال مش بيتكرر.`,
                                 `${d?.pending_count ?? 0} cars are still not counted. Closing records them as shortage, and it cannot be undone.`)}</p>
        <div className="mt-4 flex justify-end gap-2">
          <Btn kind="ghost" onClick={() => setCloseOpen(false)}>{t("رجوع", "Back")}</Btn>
          <Btn onClick={close} disabled={busy} data-st-close>{t("أكّد الإقفال", "Close it")}</Btn>
        </div>
      </Modal>

      <Modal open={!!extra} onClose={() => setExtra(null)} title={t("عربية موجودة ومش مسجلة", "A car that is not in the system")}>
        <div className="grid gap-3">
          <Field label={t("الكود أو الشاسيه", "Code or chassis")}>
            <Input value={extra?.code ?? ""} onChange={(e) => setExtra({ code: e.target.value, note: extra?.note ?? "" })} data-st-extra-code />
          </Field>
          <Field label={t("ملاحظة", "Note")}>
            <Input value={extra?.note ?? ""} onChange={(e) => setExtra({ code: extra?.code ?? "", note: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setExtra(null)}>{t("إلغاء", "Cancel")}</Btn>
            <Btn onClick={addExtra} disabled={busy || !(extra?.code ?? "").trim()} data-st-extra-save>{t("سجّلها", "Record it")}</Btn>
          </div>
        </div>
      </Modal>
    </Page>
  );
}
