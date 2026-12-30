"use client";
/* دفتر اليومية: كل قيد اترحّل من أي عملية في مكان واحد — بيع، شراء، خزينة، مصروف، تحصيل، شيك،
   مصروف عربية، مرتبات… بالتاريخ والحساب والمدين والدائن والبيان.
   الأرقام كلها من القيود المرحّلة نفسها، ومجاميع الفترة لازم تتساوى (مدين = دائن) — وده اللي
   بيتعرض تحت الجدول بدل ما المحاسب يجمع بإيده. القيد اليدوي بيمشي على نفس مسار الترحيل. */
import { useCallback, useEffect, useMemo, useState } from "react";
import Guard from "@/components/Guard";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, money, n } from "@/lib/format";
import { personCell } from "@/lib/names";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, Spinner, Table, Td, useAsync } from "@/components/ui";

type Line = { id: number; account: string; account_name: string; debit: number; credit: number; memo: string | null };
type Entry = { id: number; number: string; date: string; memo: string | null; source_type: string; source_id: number;
  status: string; status_label?: string | null; debit: number; credit: number; lines: Line[] };
type Res = { total: number; entries: Entry[]; totals?: { debit: number; credit: number; entries: number } };
type Acc = { id: number; code: string; name_ar: string };
type Draft = { id: number; date: string; memo: string; status: string; status_ar: string; total: number;
  created_by: string | null; entry_number: string | null; note?: string | null;
  lines: { account: string; debit: string; credit: string; memo: string | null }[] };

const SOURCE_AR: Record<string, string> = {
  sales_invoice: "فاتورة بيع", purchase_invoice: "فاتورة شراء", expense: "مصروف", manual: "قيد يدوي",
  reversal: "قيد عكسي", cheque: "شيك", customer_receipt: "سند قبض", supplier_payment: "سند صرف",
  sales_return: "مرتجع بيع", purchase_return: "مرتجع شراء", car_installment_interest: "فوايد تقسيط",
  car_expense: "مصروف عربية", payroll_entry: "مرتبات", asset: "أصل ثابت", advance: "سلفة",
  car_purchase: "شراء عربية", car_sale: "بيع عربية", trade_in: "استبدال", opening_balance: "رصيد افتتاحي",
};
const STATUS_AR: Record<string, string> = { posted: "مرحّل", draft: "مسودة", reversed: "معكوس" };
const srcAr = (s: string) => SOURCE_AR[s] ?? s;
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const monthStart = () => iso(new Date(new Date().getFullYear(), new Date().getMonth(), 1));

export default function JournalPage() {
  return (
    <Guard perm="accounting.view" what={{ ar: "القيود اليومية", en: "journal entries" }}>
      <JournalBody />
    </Guard>
  );
}

function JournalBody() {
  const { t, can, toast, err, me } = useApp();
  const [from, setFrom] = useState(monthStart);
  const [to, setTo] = useState(() => iso(new Date()));
  const [account, setAccount] = useState("");
  const [source, setSource] = useState("");
  const [q, setQ] = useState("");
  const [data, setData] = useState<Res | null>(null);
  const [accs, setAccs] = useState<Acc[]>([]);
  const [busy, setBusy] = useState(false);
  // رفض السيرفر بيتفضل مكتوب جوه الفورم — التوست بيطير واللي بيقيّد بيفضل مش عارف السبب
  const [postErr, setPostErr] = useState("");
  const [bumpDrafts, setBumpDrafts] = useState(0);

  // القيد اليدوي
  const canPost = !!me?.is_superuser || can("accounting.post");
  // اعتماد قيد مسودة: الاعتماد مش إنشاء — القيد المرحّل ما بيتعدلش بعد كده
  const approve = async (id: number) => {
    try {
      await api(`accounting/entries/${id}/approve`, { method: "POST" });
      toast(t("اتعتمد القيد", "Entry approved"));
      load();
    } catch (e) { err(e); }
  };
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ entry_date: iso(new Date()), memo: "",
    lines: [{ account: "", debit: "", credit: "" }, { account: "", debit: "", credit: "" }] });

  const load = useCallback(async () => {
    setData(null);
    try {
      setData(await api<Res>("accounting/entries", { query: {
        start: from, end: to, account: account || undefined, source_type: source || undefined,
        q: q.trim() || undefined, limit: 200 } }));
    } catch (e) { setData({ total: 0, entries: [] }); err(e); }
  }, [from, to, account, source, q, err]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { (async () => { try { setAccs(await api<Acc[]>("accounts")); } catch { setAccs([]); } })(); }, []);

  const rows = data?.entries ?? [];
  const totals = data?.totals;
  const sumD = n(totals?.debit), sumC = n(totals?.credit);
  const balanced = Math.abs(sumD - sumC) < 0.005;

  const manD = useMemo(() => form.lines.reduce((a, l) => a + n(l.debit), 0), [form]);
  const manC = useMemo(() => form.lines.reduce((a, l) => a + n(l.credit), 0), [form]);
  const manDiff = manD - manC;
  const manOk = form.memo.trim().length >= 2 && manD > 0 && Math.abs(manDiff) < 0.005;
  // المسودات في جدول مستقل — مابتلمسش اليومية ولا أي رصيد لحد ما تتعتمد
  const drafts = useCallback(async () => {
    try { return await api<{ drafts: Draft[]; counts: Record<string, number> }>("accounting/drafts"); }
    catch { return { drafts: [], counts: {} }; }
  }, []);
  const draftRes = useAsync<{ drafts: Draft[]; counts: Record<string, number> }>(drafts, [bumpDrafts]);
  const draftRows = draftRes.data?.drafts ?? [];
  const draftCounts = draftRes.data?.counts ?? {};

  async function saveDraft() {
    setBusy(true);
    try {
      await api("accounting/drafts", { method: "POST", body: {
        entry_date: form.entry_date, memo: form.memo.trim(),
        lines: form.lines.filter((l) => l.account && (n(l.debit) > 0 || n(l.credit) > 0))
          .map((l) => ({ account: l.account, debit: n(l.debit), credit: n(l.credit) })) } });
      toast(t("اتحفظت مسودة — محتاجة اعتماد قبل ما تنزل اليومية", "Saved as a draft - needs approval"), "ok");
      setOpen(false); setBumpDrafts((x) => x + 1);
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function decideDraft(id: number, approve: boolean) {
    try {
      await api(`accounting/drafts/${id}/${approve ? "approve" : "reject"}`, { method: "POST" });
      toast(approve ? t("اتعتمد القيد ونزل اليومية", "Approved and posted") : t("اترفضت المسودة", "Draft rejected"), "ok");
      setBumpDrafts((x) => x + 1); void load();
    } catch (e) { err(e); }
  }

  async function postManual() {
    setBusy(true); setPostErr("");
    try {
      await api("accounting/entries", { method: "POST", body: {
        entry_date: form.entry_date, memo: form.memo.trim(),
        lines: form.lines.filter((l) => l.account && (n(l.debit) > 0 || n(l.credit) > 0))
          .map((l) => ({ account: l.account, debit: n(l.debit), credit: n(l.credit) })) } });
      toast(t("اترحّل القيد", "Entry posted"), "ok");
      setOpen(false); setPostErr("");
      setForm({ entry_date: iso(new Date()), memo: "",
        lines: [{ account: "", debit: "", credit: "" }, { account: "", debit: "", credit: "" }] });
      void load();
    } catch (e) { setPostErr(friendly(e)); } finally { setBusy(false); }
  }

  const setLine = (i: number, patch: Partial<{ account: string; debit: string; credit: string }>) =>
    setForm((f) => ({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) }));

  return (
    <Page title={t("القيود اليومية", "Journal entries")}
      sub={t("كل قيد مرحّل من أي عملية — بيع، شراء، خزينة، مصروف، تحصيل، شيك — بالتاريخ والحساب والمدين والدائن",
             "Every posted entry from any operation - date, account, debit, credit")}
      action={<div className="flex flex-wrap items-center gap-2">
        <Btn kind="ghost" onClick={() => void load()}>{t("تحديث", "Refresh")}</Btn>
        {canPost && <Btn data-j-new onClick={() => setOpen(true)}>{t("قيد يدوي", "Manual entry")}</Btn>}
      </div>}>
      <Card>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          <Field label={t("من تاريخ", "From")}>
            <Input data-j-from type="date" dir="ltr" value={from} onChange={(e) => setFrom(latinDigits(e.target.value))} />
          </Field>
          <Field label={t("إلى تاريخ", "To")}>
            <Input data-j-to type="date" dir="ltr" value={to} onChange={(e) => setTo(latinDigits(e.target.value))} />
          </Field>
          <Field label={t("الحساب", "Account")}>
            <Select data-j-account value={account} onChange={(e) => setAccount(e.target.value)}>
              <option value="">{t("كل الحسابات", "All accounts")}</option>
              {accs.map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}
            </Select>
          </Field>
          <Field label={t("نوع العملية", "Source")}>
            <Select data-j-source value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">{t("كل العمليات", "All sources")}</option>
              {Object.entries(SOURCE_AR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
          </Field>
          <Field label={t("بحث", "Search")}>
            <Input data-j-q value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("رقم القيد أو البيان", "Entry no. or description")} />
          </Field>
        </div>
      </Card>

      <Card>
        {data === null ? <Spinner /> : rows.length === 0 ? (
          <Empty>{t("مفيش قيود في الفترة دي", "No entries in this period")}</Empty>
        ) : <>
          <Table head={[t("التاريخ", "Date"), t("القيد", "Entry"), t("الحساب", "Account"),
                        t("مدين", "Debit"), t("دائن", "Credit"), t("البيان", "Description"),
                        t("العملية", "Source"), t("أنشأه", "Created by"), t("الحالة", "Status"), t("إجراء", "Action")]}
                 widths={[96, 96, 170, 92, 92, "auto", 80, 88, 72, 104]} wrap={[2, 5, 6, 7]}>
            {rows.map((e) => e.lines.map((l, i) => (
              <tr key={`${e.id}-${l.id}`} data-j-row={e.id} className={i === 0 ? "border-t-2 border-line" : ""}>
                <Td>{i === 0 ? <span className="num">{e.date}</span> : ""}</Td>
                <Td>{i === 0 ? <span className="num font-bold">{e.number}</span> : ""}</Td>
                <Td><span className="num text-xs text-mute">{l.account}</span> <span className="font-bold">{l.account_name}</span></Td>
                <Td>{n(l.debit) > 0 ? money(l.debit) : ""}</Td>
                <Td>{n(l.credit) > 0 ? money(l.credit) : ""}</Td>
                <Td>{l.memo || (i === 0 ? e.memo ?? "" : "")}</Td>
                <Td>{i === 0 ? <span className="text-xs">{srcAr(e.source_type)}</span> : ""}</Td>
                <Td>{i === 0 ? <span className="text-xs text-mute">{personCell((e as Entry & { created_by_name?: string | null }).created_by_name)}</span> : ""}</Td>
                <Td>{i === 0 ? <Badge kind={e.status === "posted" ? "ok" : e.status === "reversed" ? "bad" : "mute"}>
                  {e.status_label || STATUS_AR[e.status] || e.status}</Badge> : ""}</Td>
                <Td>{i === 0 ? <span className="flex items-center gap-2">
                  {(e as Entry & { source_url?: string | null }).source_url &&
                    <a className="text-xs font-bold text-accent hover:underline" href={(e as Entry & { source_url?: string | null }).source_url!}
                       data-j-source={e.id}>{t("المستند", "Document")}</a>}
                  {e.status === "draft" && canPost &&
                    <Btn size="sm" onClick={() => approve(e.id)} data-j-approve={e.id}>{t("اعتماد", "Approve")}</Btn>}
                </span> : ""}</Td>
              </tr>
            )))}
          </Table>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-panel2 px-4 py-3 text-sm">
            <span>{t("عدد القيود", "Entries")}: <span className="num font-bold">{totals?.entries ?? data.total}</span></span>
            <span>{t("مجموع المدين", "Total debit")}: <span className="num font-bold" data-j-total-d>{money(sumD)}</span></span>
            <span>{t("مجموع الدائن", "Total credit")}: <span className="num font-bold" data-j-total-c>{money(sumC)}</span></span>
            <Badge kind={balanced ? "ok" : "bad"}>{balanced ? t("الدفتر متوازن", "Books balance") : t("في فرق بين المدين والدائن", "Debit and credit differ")}</Badge>
          </div>
          {data.total > rows.length && <div className="mt-2 text-xs text-mute">
            {t(`معروض ${rows.length} من ${data.total} قيد — ضيّق الفترة أو اختار حساب`, `Showing ${rows.length} of ${data.total} entries`)}
          </div>}
        </>}
      </Card>

      <Card className="mt-3" title={t("مسودات قيد يدوي", "Manual entry drafts")}
        action={<span className="text-xs text-mute">
          {t(`بانتظار الاعتماد ${draftCounts.pending ?? 0}`, `${draftCounts.pending ?? 0} pending`)}</span>}>
        {draftRows.length === 0
          ? <p className="py-4 text-center text-sm text-mute" data-jd-empty>
              {t("مفيش مسودات — «حفظ كمسودة» في القيد اليدوي بيحفظها هنا من غير ما تنزل اليومية.", "No drafts yet.")}</p>
          : <Table head={[t("التاريخ", "Date"), t("البيان", "Description"), t("المبلغ", "Amount"),
                          t("أنشأها", "Created by"), t("الحالة", "Status"), t("إجراء", "Action")]}
                   widths={[96, "auto", 110, 120, 128, 168]} wrap={[1, 3]}>
              {draftRows.map((d) => (
                <tr key={d.id} data-jd-row={d.id}>
                  <Td className="num">{d.date}</Td>
                  <Td>{d.memo}</Td>
                  <Td className="num">{money(d.total)}</Td>
                  <Td className="text-xs text-mute">{personCell(d.created_by)}</Td>
                  <Td><Badge kind={d.status === "approved" ? "ok" : d.status === "rejected" ? "bad" : "mute"}>{d.status_ar}</Badge>
                    {d.note && <div className="mt-1 text-[11px] text-mute" data-jd-note={d.id}>{d.note}</div>}</Td>
                  <Td>{d.status === "pending" && canPost ? <span className="flex gap-1">
                    <Btn size="sm" onClick={() => decideDraft(d.id, true)} data-jd-approve={d.id}>{t("اعتماد", "Approve")}</Btn>
                    <Btn size="sm" kind="ghost" onClick={() => decideDraft(d.id, false)} data-jd-reject={d.id}>{t("رفض", "Reject")}</Btn>
                  </span> : <span className="text-xs text-mute">{d.entry_number || "—"}</span>}</Td>
                </tr>))}
            </Table>}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title={t("قيد يدوي", "Manual entry")} wide>
        <div className="space-y-3">
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label={t("التاريخ", "Date")}>
              <Input data-j-date type="date" dir="ltr" value={form.entry_date} onChange={(e) => setForm({ ...form, entry_date: latinDigits(e.target.value) })} />
            </Field>
            <Field label={t("البيان", "Description")}>
              <Input data-j-memo value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
            </Field>
          </div>
          <div className="space-y-2">
            {form.lines.map((l, i) => (
              <div key={i} className="grid gap-2 sm:grid-cols-[1fr_120px_120px_40px]">
                <Select data-j-line value={l.account} onChange={(e) => setLine(i, { account: e.target.value })}>
                  <option value="">{t("اختار الحساب", "Pick account")}</option>
                  {accs.map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}
                </Select>
                <Input data-j-debit dir="ltr" inputMode="decimal" placeholder={t("مدين", "Debit")} value={l.debit}
                  onChange={(e) => setLine(i, { debit: latinDigits(e.target.value), credit: "" })} />
                <Input data-j-credit dir="ltr" inputMode="decimal" placeholder={t("دائن", "Credit")} value={l.credit}
                  onChange={(e) => setLine(i, { credit: latinDigits(e.target.value), debit: "" })} />
                <Btn kind="ghost" onClick={() => setForm((f) => ({ ...f, lines: f.lines.filter((_, j) => j !== i) }))}
                  disabled={form.lines.length <= 2}>×</Btn>
              </div>
            ))}
          </div>
          <Btn kind="ghost" size="sm" onClick={() => setForm((f) => ({ ...f, lines: [...f.lines, { account: "", debit: "", credit: "" }] }))}>
            {t("+ سطر", "+ Line")}
          </Btn>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-panel2 px-4 py-3 text-sm">
            <span>{t("مدين", "Debit")}: <span className="num font-bold">{money(manD)}</span></span>
            <span>{t("دائن", "Credit")}: <span className="num font-bold">{money(manC)}</span></span>
            <Badge kind={Math.abs(manDiff) < 0.005 && manD > 0 ? "ok" : "warn"} data-j-balance>
              {Math.abs(manDiff) < 0.005 ? (manD > 0 ? t("متوازن", "Balanced") : t("لسه فاضي", "Empty")) : t(`الفرق ${money(Math.abs(manDiff))}`, `Difference ${money(Math.abs(manDiff))}`)}
            </Badge>
          </div>
          {!manOk && !postErr && <p className="rounded-lg bg-warn/10 px-2 py-1 text-xs font-bold text-warn" data-j-blocked>
            {form.memo.trim().length < 2 ? t("اكتب البيان الأول (حرفين على الأقل)", "Write the description first (2 characters at least)")
              : manD <= 0 ? t("اكتب سطرين فيهما مبالغ", "Enter two lines with amounts")
              : t(`الزرار مقفول لأن المدين مش مساوي للدائن — الفرق ${money(Math.abs(manDiff))}`,
                  `The button is disabled because debit does not equal credit - difference ${money(Math.abs(manDiff))}`)}</p>}
          {postErr && <p className="rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-j-error>
            {postErr}</p>}
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => { setOpen(false); setPostErr(""); }}>{t("إلغاء", "Cancel")}</Btn>
            <Btn kind="ghost" data-j-draft disabled={!manOk || busy} onClick={() => void saveDraft()}>{t("حفظ كمسودة", "Save as draft")}</Btn>
            <Btn data-j-save disabled={!manOk || busy} onClick={() => void postManual()}>{t("رحّل القيد", "Post entry")}</Btn>
          </div>
        </div>
      </Modal>
    </Page>
  );
}
