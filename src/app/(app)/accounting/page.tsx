"use client";
/**
 * شاشة الحسابات: كروت فوق، وسبعة تبويبات بالترتيب المتفق عليه.
 * كل رقم هنا مقروء من القيود المرحّلة نفسها — مفيش رقم مخزّن ولا بيانات تجريبية.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import Guard from "@/components/Guard";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, num, money } from "@/lib/format";
import { Btn, Card, Empty, Field, Input, Modal, Page, Select, Spinner, Table, Td, cx } from "@/components/ui";
import Combo, { useSavedList } from "@/components/Combo";
import { StatCards } from "@/components/StatCards";

type Tab = "chart" | "entries" | "vouchers" | "statements" | "cheques" | "reports" | "closing" | "settings";
type Account = { id: number; code: string; name_ar: string; name_en: string; type: string; normal_side: string;
  parent_code: string | null; parent_name: string | null; balance: number; debit: number; credit: number;
  is_cash_like: boolean; is_system: boolean; is_active: boolean; type_label?: string | null;
  normal_side_label?: string | null };
type Line = { id: number; account: string; account_name: string; debit: number; credit: number; memo: string | null };
type Entry = { id: number; number: string; date: string; memo: string | null; source_type: string; source_id: number;
  status: string; status_label?: string | null; period_id: number | null; attachment_count: number; reversal_of_id: number | null;
  debit: number; credit: number; lines: Line[] };
type Cheque = { id: number; direction: "in" | "out"; number: string | null; bank: string | null; drawer: string;
  party: string | null; amount: number; due_on: string; status: string; status_label?: string | null; note: string | null;
  settled_on: string | null; overdue: boolean; days: number };
type Overview = { cash: number; receivables: number; payables: number; cheques_due_week: number;
  cheques_due_week_count: number; revenue: number; expense: number; net_profit: number;
  period: { start: string; end: string } };

const TYPE_AR: Record<string, string> = { asset: "أصول", liability: "التزامات", equity: "حقوق ملكية", revenue: "إيرادات", expense: "مصروفات" };
const SIDE_AR: Record<string, string> = { debit: "مدين", credit: "دائن" };
const STATUS_AR: Record<string, string> = { posted: "مرحّل", draft: "مسودة", reversed: "معكوس" };
const CHEQUE_AR: Record<string, string> = { postdated: "مؤجل", in_collection: "تحت التحصيل", collected: "محصّل", returned: "مرتجع", cancelled: "ملغي" };
const SOURCE_AR: Record<string, string> = {
  sales_invoice: "فاتورة بيع", purchase_invoice: "فاتورة شراء", expense: "مصروف", manual: "قيد يدوي",
  reversal: "قيد عكسي", cheque: "شيك", customer_receipt: "سند قبض", supplier_payment: "سند صرف",
  sales_return: "مرتجع بيع", purchase_return: "مرتجع شراء", car_installment_interest: "فوايد تقسيط",
  car_expense: "مصروف عربية", payroll_entry: "مرتبات", asset: "أصل ثابت", advance: "سلفة",
};
const dshort = (v?: string | null) => {
  if (!v) return "";
  const d = new Date(v);
  if (isNaN(+d)) return String(v);
  return `${d.getFullYear()}/${String(d.getMonth() + 1).padStart(2, "0")}/${String(d.getDate()).padStart(2, "0")}`;
};
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

const TYPE_LIST = [
  { value: "أصول", label: "أصول" }, { value: "التزامات", label: "التزامات" }, { value: "حقوق ملكية", label: "حقوق ملكية" },
  { value: "إيرادات", label: "إيرادات" }, { value: "مصروفات", label: "مصروفات" },
];
const SIDE_LIST = [{ value: "مدين", label: "مدين" }, { value: "دائن", label: "دائن" }];
const ENTRY_STATUS_LIST = [{ value: "مرحّل", label: "مرحّل" }, { value: "مسودة", label: "مسودة" }, { value: "مراجعة", label: "مراجعة" }];
const CHEQUE_STATUS_LIST = [{ value: "مؤجل", label: "مؤجل" }, { value: "تحت التحصيل", label: "تحت التحصيل" },
  { value: "محصّل", label: "محصّل" }, { value: "مرتجع", label: "مرتجع" }, { value: "ملغي", label: "ملغي" }];
const BANK_LIST = [{ value: "البنك الأهلي", label: "البنك الأهلي" }, { value: "بنك مصر", label: "بنك مصر" },
  { value: "بنك القاهرة", label: "بنك القاهرة" }, { value: "CIB", label: "CIB" }];
const TAX_LABEL_LIST = [{ value: "ضريبة قيمة مضافة", label: "ضريبة قيمة مضافة" },
  { value: "ضريبة جدول", label: "ضريبة جدول" }, { value: "خصم وإضافة", label: "خصم وإضافة" }];

function AccountingPageBody() {
  const { t, toast, err, me } = useApp();
  const admin = !!me?.is_superuser;
  const [tab, setTab] = useState<Tab>("chart");
  // ?tab=vouchers من زرار الخزينة: بيفتح التاب المطلوب على طول
  useEffect(() => {
    const want = new URLSearchParams(window.location.search).get("tab") as Tab | null;
    const ok: Tab[] = ["chart", "entries", "vouchers", "statements", "cheques", "reports", "closing", "settings"];
    if (want && ok.includes(want)) setTab(want);
  }, []);
  const [from, setFrom] = useState(() => iso(new Date(new Date().getFullYear(), new Date().getMonth(), 1)));
  const [to, setTo] = useState(() => iso(new Date()));
  const [q, setQ] = useState("");

  const [ov, setOv] = useState<Overview | null>(null);
  const [chart, setChart] = useState<Account[] | null>(null);
  const [entries, setEntries] = useState<{ total: number; entries: Entry[] } | null>(null);
  const [vouchers, setVouchers] = useState<any[] | null>(null);
  const [cheques, setCheques] = useState<Cheque[] | null>(null);
  const [periods, setPeriods] = useState<any[] | null>(null);
  const [closing, setClosing] = useState<{ closed_through: string | null; message: string; closed_count: number } | null>(null);
  // تأكيد الإقفال/الفتح: بنعرض الشهر وحركته الأول — الإقفال بيمنع تعديل الشهر بعد كده
  const [closeAsk, setCloseAsk] = useState<{ id: number; month: number; reopen: boolean; status: string } | null>(null);
  const [closeInfo, setCloseInfo] = useState<{ entries: number; total: string; drafts: number; starts_on: string; ends_on: string } | null>(null);
  const [closeErr, setCloseErr] = useState("");
  const [mappings, setMappings] = useState<any[] | null>(null);
  const [busy, setBusy] = useState(false);

  // ---- statement state
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [parties, setParties] = useState<{ customers: any[]; suppliers: any[] }>({ customers: [], suppliers: [] });
  const [stmtPick, setStmtPick] = useState<{ kind: "account" | "customer" | "supplier"; id: number | null }>({ kind: "account", id: null });
  const [stmt, setStmt] = useState<{ title: string; opening: number; closing: number; rows: any[] } | null>(null);
  const [stmtBusy, setStmtBusy] = useState(false);

  useEffect(() => {
    if (tab !== "statements") return;
    (async () => {
      try {
        const a = await api<Account[]>("accounts");
        setAccounts(a);
        if (!stmtPick.id && a.length) {
          setStmtPick({ kind: "account", id: a[0].id });
          await loadStatement({ kind: "account", id: a[0].id });
        }
        const [c, s] = await Promise.all([api<any[]>("customers"), api<any[]>("suppliers")]);
        setParties({ customers: c, suppliers: s });
      } catch { /* الشاشة بتفضل فاضية بهدوء */ }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const [bankAcc, setBankAcc] = useState<number | null>(null);

  const loadOverview = useCallback(async () => {
    try { setOv(await api<Overview>("accounting/overview", { query: { start: from, end: to } })); } catch { setOv(null); }
  }, [from, to]);
  const loadChart = useCallback(async () => {
    setChart(null);
    try { const r = await api<{ accounts: Account[] }>("accounting/chart", { query: { q: q || undefined } }); setChart(r.accounts); }
    catch (e) { setChart([]); err(e); }
  }, [q, err]);
  const loadEntries = useCallback(async () => {
    setEntries(null);
    try { setEntries(await api("accounting/entries", { query: { start: from, end: to, q: q || undefined, limit: 100 } })); }
    catch (e) { setEntries({ total: 0, entries: [] }); err(e); }
  }, [from, to, q, err]);
  const loadVouchers = useCallback(async () => {
    setVouchers(null);
    try { setVouchers((await api<{ vouchers: any[] }>("accounting/vouchers", { query: { start: from, end: to } })).vouchers); }
    catch { setVouchers([]); }
  }, [from, to]);
  const loadCheques = useCallback(async () => {
    setCheques(null);
    try { setCheques((await api<{ cheques: Cheque[] }>("accounting/cheques")).cheques); } catch { setCheques([]); }
  }, []);
  const loadCenters = useCallback(async () => {
    try {
      const r = await api<{ centers: any[] }>("accounting/cost-centers");
      setCenters(r.centers);
    } catch { setCenters([]); }
  }, []);
  const loadBranches = useCallback(async () => {
    try { setBranches(await api<any[]>("organization/branches")); } catch { setBranches([]); }
  }, []);
  const loadTax = useCallback(async () => {
    try {
      const cfg = await api<{ enabled: boolean; rate: number; registered: boolean }>("accounting/tax-settings");
      setTax(cfg);
      setTaxReport(await api("accounting/tax-report", { query: { start: from, end: to } }));
    } catch { setTax(null); }
  }, [from, to]);
  const loadBankRec = useCallback(async (accountId?: number | null) => {
    const id = accountId ?? bankAcc;
    if (!id) return;
    try { setBankRec(await api("accounting/bank-reconciliation", { query: { account_id: id, start: from, end: to } })); }
    catch { setBankRec(null); }
  }, [bankAcc, from, to]);
  const loadSettings = useCallback(async () => {
    try {
      const c = await api<{ closed_through: string | null; message: string; closed_count: number }>("accounting/closing");
      setClosing(c);
      const p = await api<{ years: any[] }>("accounting/periods");
      setPeriods(p.years);
      const m = await api<{ mappings: any[] }>("accounting/mappings");
      setMappings(m.mappings);
      setAccounts((prev) => (prev.length ? prev : []));
      const accs = await api<Account[]>("accounts");
      setAccounts(accs);
    } catch { setPeriods([]); setMappings([]); }
  }, []);

  useEffect(() => { void loadOverview(); }, [loadOverview]);
  useEffect(() => { void loadCenters(); void loadBranches(); }, [loadCenters, loadBranches]);
  useEffect(() => {
    if (tab === "chart") void loadChart();
    if (tab === "entries") void loadEntries();
    if (tab === "vouchers") void loadVouchers();
    if (tab === "cheques") void loadCheques();
    if (tab === "settings" || tab === "closing") { void loadSettings(); void loadTax(); }
    if (tab === "cheques") { void loadCheques(); void loadBankRec(); }
    if (tab === "reports") void loadTax();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, loadChart, loadEntries, loadVouchers, loadCheques, loadSettings]);

  async function loadStatement(pick = stmtPick) {
    if (!pick.id) return;
    setStmtBusy(true);
    try {
      const query: Record<string, number | string> = { start: from, end: to };
      if (pick.kind === "account") query.account_id = pick.id;
      if (pick.kind === "customer") query.customer_id = pick.id;
      if (pick.kind === "supplier") query.supplier_id = pick.id;
      setStmt(await api("accounting/statement", { query }));
    } catch (e) { setStmt(null); err(e); }
    finally { setStmtBusy(false); }
  }

  // ---- dialogs
  const [acctEdit, setAcctEdit] = useState<Account | null>(null);
  const [acctForm, setAcctForm] = useState({ code: "", name_ar: "", type: "asset", parent_code: "", normal_side: "debit",
    type_label: "", normal_side_label: "", is_active: true, is_cash_like: false });
  const [acctNew, setAcctNew] = useState(false);
  const [newEntry, setNewEntry] = useState(false);
  const [entryErr, setEntryErr] = useState("");
  const [entryForm, setEntryForm] = useState({ entry_date: iso(new Date()), memo: "", cost_center: "", branch: "", status_label: "",
    lines: [{ account: "", debit: "", credit: "" }, { account: "", debit: "", credit: "" }] });
  const [chequeForm, setChequeForm] = useState({ direction: "in", drawer: "", number: "", bank: "", amount: "", due_on: iso(new Date()), customer_id: "", supplier_id: "", method_id: "", note: "" });
  const [chequeOpen, setChequeOpen] = useState(false);
  const [payOpen, setPayOpen] = useState<{ kind: "customer" | "supplier" } | null>(null);
  const [payForm, setPayForm] = useState({ party_id: "", method_code: "cash", amount: "", paid_on: iso(new Date()), note: "" });
  const [payMethodName, setPayMethodName] = useState("نقدي");
  const [methods, setMethods] = useState<any[]>([]);
  const [typeList, addType] = useSavedList("acc_account_type", TYPE_LIST);
  const [sideList, addSide] = useSavedList("acc_normal_side", SIDE_LIST);
  const [entryStatusList, addEntryStatus] = useSavedList("acc_entry_status", ENTRY_STATUS_LIST);
  const [chequeStatusList, addChequeStatus] = useSavedList("acc_cheque_status", CHEQUE_STATUS_LIST);
  const [bankList, addBank] = useSavedList("acc_bank", BANK_LIST);
  const [taxLabelList, addTaxLabel] = useSavedList("acc_tax_label", TAX_LABEL_LIST);
  const [centers, setCenters] = useState<{ id: number; code: string; name: string }[]>([]);
  const [newCenter, setNewCenter] = useState("");
  const [centerList, addCenter] = useSavedList("acc_cost_center", []);
  const [branches, setBranches] = useState<{ id: number; name: string }[]>([]);
  const [branchList, addBranch] = useSavedList("acc_branch", []);
  const [tax, setTax] = useState<{ enabled: boolean; rate: number; registered?: boolean } | null>(null);
  const [taxLabel, setTaxLabel] = useState("ضريبة قيمة مضافة");
  const [taxReport, setTaxReport] = useState<any>(null);
  const [bankRec, setBankRec] = useState<any>(null);
  const [stmtLine, setStmtLine] = useState({ statement_date: iso(new Date()), description: "", money_in: "", money_out: "" });
  const [reports, setReports] = useState<"tb" | "is" | "bs" | "tax">("tb");
  const [report, setReport] = useState<any>(null);

  useEffect(() => { api<any[]>("payment-methods").then(setMethods).catch(() => setMethods([])); }, []);
  useEffect(() => {
    if (tab !== "reports") return;
    setReport(null);
    const path = reports === "tb" ? "accounting/trial-balance" : reports === "is" ? "accounting/income-statement" : "accounting/balance-sheet";
    api(path, { query: reports === "tb" ? { up_to: to } : { date_from: from, date_to: to } })
      .then(setReport).catch(() => setReport(null));
  }, [tab, reports, from, to]);

  async function saveAccount() {
    if (!acctEdit && !acctNew) return;
    setBusy(true);
    try {
      if (acctEdit) {
        await api(`accounting/chart/${acctEdit.id}`, { method: "PATCH", body: {
          code: acctForm.code || acctEdit.code, name_ar: acctForm.name_ar, type: acctForm.type,
          parent_code: acctForm.parent_code, normal_side: acctForm.normal_side, is_cash_like: acctForm.is_cash_like,
          type_label: acctForm.type_label, normal_side_label: acctForm.normal_side_label,
          is_active: acctForm.is_active } });
        toast(t("اتحفظ الحساب", "Account saved"), "ok");
      } else {
        await api("accounting/accounts", { method: "POST", body: {
          code: acctForm.code, name_ar: acctForm.name_ar, type: acctForm.type,
          parent_code: acctForm.parent_code || undefined, is_cash_like: acctForm.is_cash_like } });
        toast(t("اتضاف الحساب", "Account added"), "ok");
      }
      setAcctEdit(null); setAcctNew(false); void loadChart();
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function postEntry() {
    setBusy(true); setEntryErr("");
    try {
      const lines = entryForm.lines
        .filter((l) => l.account && (Number(l.debit) > 0 || Number(l.credit) > 0))
        .map((l) => ({ account: l.account, debit: Number(l.debit || 0), credit: Number(l.credit || 0) }));
      const ccId = entryForm.cost_center ? await ensureCenter(entryForm.cost_center) : null;
      const brId = entryForm.branch ? await ensureBranch(entryForm.branch) : null;
      await api("accounting/entries", { method: "POST", body: {
        entry_date: entryForm.entry_date, memo: entryForm.memo, status_label: entryForm.status_label || null,
        lines: lines.map((l) => ({ ...l, cost_center_id: ccId, branch_id: brId })) } });
      toast(t("اترحّل القيد", "Entry posted"), "ok");
      setNewEntry(false); setEntryErr("");
      setEntryForm({ entry_date: iso(new Date()), memo: "", cost_center: "", branch: "", status_label: "",
        lines: [{ account: "", debit: "", credit: "" }, { account: "", debit: "", credit: "" }] });
      void loadEntries(); void loadOverview();
    } catch (e) { setEntryErr(friendly(e)); } finally { setBusy(false); }
  }

  async function reverseEntry(e: Entry) {
    const reason = window.prompt(t("سبب العكس؟", "Reason for the reversal?"), "");
    if (!reason || reason.trim().length < 3) return;
    setBusy(true);
    try {
      await api(`accounting/entries/${e.id}/reverse`, { method: "POST", query: { reason: reason.trim() } });
      toast(t("اتعمل قيد عكسي", "Reversal posted"), "ok");
      void loadEntries(); void loadOverview();
    } catch (er) { err(er); } finally { setBusy(false); }
  }

  async function addCheque() {
    setBusy(true);
    try {
      await api("accounting/cheques", { method: "POST", body: {
        direction: chequeForm.direction, drawer: chequeForm.drawer, number: chequeForm.number || null,
        bank: chequeForm.bank || null, amount: Number(chequeForm.amount), due_on: chequeForm.due_on,
        customer_id: chequeForm.customer_id ? Number(chequeForm.customer_id) : null,
        supplier_id: chequeForm.supplier_id ? Number(chequeForm.supplier_id) : null,
        method_id: chequeForm.method_id ? Number(chequeForm.method_id) : null, note: chequeForm.note || null } });
      toast(t("اتسجل الشيك", "Cheque saved"), "ok");
      setChequeOpen(false);
      setChequeForm({ direction: "in", drawer: "", number: "", bank: "", amount: "", due_on: iso(new Date()), customer_id: "", supplier_id: "", method_id: "", note: "" });
      void loadCheques(); void loadOverview();
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function moveCheque(c: Cheque, status: string) {
    const method = c.direction === "in" ? (methods.find((m) => m.code === "cash") ?? methods[0]) : (methods.find((m) => m.code === "bank_transfer") ?? methods[0]);
    if (status === "collected" && !method) { toast(t("مفيش طريقة دفع متسجلة", "No payment method"), "bad"); return; }
    setBusy(true);
    try {
      await api(`accounting/cheques/${c.id}/move`, { method: "POST", body: { status, method_id: method?.id ?? null } });
      toast(t("اتحدّث الشيك", "Cheque updated"), "ok");
      void loadCheques(); void loadOverview();
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function savePayment() {
    if (!payOpen) return;
    setBusy(true);
    try {
      const path = payOpen.kind === "customer" ? `customers/${payForm.party_id}/receipts` : `suppliers/${payForm.party_id}/payments`;
      const method = methods.find((m) => m.name_ar === payMethodName) ?? methods.find((m) => m.code === payMethodName)
        ?? (await ensureMethod(payMethodName));
      if (!method) return;
      await api(path, { method: "POST", body: { method_code: method.code, amount: Number(payForm.amount), paid_on: payForm.paid_on, note: payForm.note || null } });
      toast(t("اتسجل السند", "Voucher saved"), "ok");
      setPayOpen(null);
      setPayForm({ party_id: "", method_code: "cash", amount: "", paid_on: iso(new Date()), note: "" });
      void loadVouchers(); void loadOverview();
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function ensureCenter(name: string): Promise<number | null> {
    const hit = centers.find((c) => c.name === name || c.code === name);
    if (hit) return hit.id;
    try {
      const r = await api<{ id: number }>("accounting/cost-centers", { method: "POST", body: { code: name.slice(0, 18), name } });
      await loadCenters();
      return r.id;
    } catch (e) { err(e); return null; }
  }
  async function ensureBranch(name: string): Promise<number | null> {
    const hit = branches.find((b) => b.name === name);
    if (hit) return hit.id;
    try {
      const code = (name.replace(/[^\p{L}\p{N}]+/gu, "").slice(0, 6) || "BR") + Date.now().toString().slice(-3);
      const r = await api<{ id: number }>("organization/branches", { method: "POST", body: { code, name } });
      await loadBranches();
      return r.id;
    } catch (e) { err(e); return null; }
  }
  async function ensureMethod(name: string): Promise<any | null> {
    const hit = methods.find((m) => m.name_ar === name || m.code === name);
    if (hit) return hit;
    try {
      const r = await api<any>("payment-methods", { method: "POST", body: { name } });
      setMethods(await api<any[]>("payment-methods"));
      return r;
    } catch (e) { err(e); return null; }
  }
  async function saveTax(enabled: boolean, rate: string, registered?: boolean) {
    setBusy(true);
    try {
      await api("accounting/tax-settings", { method: "PUT", body: { enabled, rate: Number(rate || 0), registered: registered ?? !!tax?.registered } });
      toast(t("اتحفظت إعدادات الضريبة", "Tax settings saved"), "ok");
      await loadTax();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function addStatementLine() {
    if (!bankAcc) { toast(t("اختار الحساب البنكي الأول", "Pick the bank account first"), "bad"); return; }
    setBusy(true);
    try {
      await api("accounting/bank-reconciliation/lines", { method: "POST", body: {
        account_id: bankAcc, statement_date: stmtLine.statement_date, description: stmtLine.description || null,
        money_in: Number(stmtLine.money_in || 0), money_out: Number(stmtLine.money_out || 0) } });
      setStmtLine({ statement_date: iso(new Date()), description: "", money_in: "", money_out: "" });
      await loadBankRec();
      toast(t("اتضاف سطر الكشف", "Statement line added"), "ok");
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function matchBankLine(lineId: number, journalLineId: number | null, ignored?: boolean) {
    setBusy(true);
    try {
      await api(`accounting/bank-reconciliation/lines/${lineId}/match`, { method: "POST", body: { journal_line_id: journalLineId, ignored } });
      await loadBankRec();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function closeBankRec() {
    if (!bankAcc) return;
    setBusy(true);
    try {
      await api("accounting/bank-reconciliation/close", { method: "POST", query: { account_id: bankAcc, start: from, end: to } });
      toast(t("اتقفلت التسوية", "Reconciliation closed"), "ok");
      await loadBankRec();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function setMapping(key: string, account: string) {
    setBusy(true);
    try {
      await api(`accounting/mappings/${key}`, { method: "PUT", body: { account } });
      toast(t("اتحفظ الربط", "Mapping saved"), "ok");
      void loadSettings();
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function askClose(id: number, month: number, reopen: boolean, status: string) {
    setCloseErr(""); setCloseInfo(null);
    setCloseAsk({ id, month, reopen, status });
    try {
      const r = await api<{ entries: number; total: string; drafts: number; starts_on: string; ends_on: string }>(
        `accounting/periods/${id}/summary`);
      setCloseInfo(r);
      if (!reopen && r.drafts > 0) setCloseErr(t(`فيه ${r.drafts} قيد مسودة في الشهر — رحّلهم أو امسحهم الأول`,
        `${r.drafts} draft entries in this month - post or delete them first`));
    } catch (e) { setCloseErr(friendly(e)); }
  }

  async function closePeriod(id: number, reopen: boolean) {
    setBusy(true);
    try {
      await api(`accounting/periods/${id}/${reopen ? "reopen" : "close"}`, { method: "POST" });
      toast(reopen ? t("اتفتحت الفترة", "Period reopened") : t("اتقفلت الفترة", "Period closed"), "ok");
      setCloseAsk(null); setCloseInfo(null); setCloseErr("");
      void loadSettings();
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  const entryTotals = useMemo(() => {
    const rows = entries?.entries ?? [];
    return { debit: rows.reduce((s, e) => s + Number(e.debit || 0), 0), credit: rows.reduce((s, e) => s + Number(e.credit || 0), 0) };
  }, [entries]);

  const tabs: [Tab, string][] = [["chart", t("دليل الحسابات", "Chart of accounts")], ["entries", t("القيود اليومية", "Journal entries")],
    ["vouchers", t("السندات", "Vouchers")], ["statements", t("كشوف الحسابات", "Statements")],
    ["cheques", t("الشيكات", "Cheques")], ["reports", t("التقارير", "Reports")],
    ["closing", t("إقفال الفترة", "Period closing")], ["settings", t("الإعدادات", "Settings")]];

  return (
    <Page title={t("الحسابات", "Accounting")} sub={t("دليل الحسابات، القيود، السندات، الكشوف، الشيكات والتقارير — كلها من نفس القيود المرحّلة", "Accounts, entries, vouchers, statements, cheques and reports from the same posted entries")}>
      {/* الفترة والبحث */}
      <div className="mb-4 flex flex-wrap items-end gap-2" data-acc-toolbar>
        <Field label={t("من", "From")}><Input type="date" dir="ltr" value={from} onChange={(e) => setFrom(e.target.value)} className="w-[150px]" /></Field>
        <Field label={t("إلى", "To")}><Input type="date" dir="ltr" value={to} onChange={(e) => setTo(e.target.value)} className="w-[150px]" /></Field>
        <Field label={t("بحث", "Search")}><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("حساب أو بيان أو رقم قيد", "Account, memo or entry no.")} className="w-[240px]" /></Field>
        <div className="mb-1 flex gap-2">
          <Btn kind="ghost" onClick={() => { void loadOverview(); if (tab === "chart") void loadChart(); if (tab === "entries") void loadEntries(); if (tab === "vouchers") void loadVouchers(); }}>
            {t("تحديث", "Refresh")}
          </Btn>
          {admin && tab === "entries" && <Btn data-acc-new-entry onClick={() => setNewEntry(true)}>{t("قيد جديد", "New entry")}</Btn>}
          {tab === "vouchers" && <>
            <Btn kind="soft" onClick={() => { setPayOpen({ kind: "customer" }); setPayForm({ party_id: "", method_code: "cash", amount: "", paid_on: iso(new Date()), note: "" }); }}>{t("سند قبض", "Receipt")}</Btn>
            <Btn kind="soft" onClick={() => { setPayOpen({ kind: "supplier" }); setPayForm({ party_id: "", method_code: "cash", amount: "", paid_on: iso(new Date()), note: "" }); }}>{t("سند صرف", "Payment")}</Btn>
          </>}
          {tab === "cheques" && <Btn data-acc-new-cheque onClick={() => setChequeOpen(true)}>{t("شيك جديد", "New cheque")}</Btn>}
        </div>
      </div>

      {/* الكروت الخمسة — كل كارت بلونه وشفافيته، أو من غير تلوين */}
      <StatCards dataAttr="acc" items={[
        { id: "acc.cash", label: t("النقدية والبنوك", "Cash and banks"), value: ov?.cash, sub: t("خزينة + بنك + محافظ", "Cash + bank + wallets") },
        { id: "acc.receivables", label: t("مدينون (لنا)", "Receivables"), value: ov?.receivables, sub: t("أرصدة العملاء", "Customer balances") },
        { id: "acc.payables", label: t("دائنون (علينا)", "Payables"), value: ov?.payables, sub: t("أرصدة الموردين", "Supplier balances") },
        { id: "acc.cheques", label: t("شيكات مستحقة الأسبوع", "Cheques due this week"), value: ov?.cheques_due_week,
          sub: ov ? `${num(ov.cheques_due_week_count)} ${t("شيك", "cheques")}` : "" },
        { id: "acc.profit", label: t("صافي ربح الفترة", "Net profit for the period"), value: ov?.net_profit,
          sub: ov ? `${t("إيراد", "Revenue")} ${num(ov.revenue)} − ${t("مصروف", "Expense")} ${num(ov.expense)}` : "",
          bad: Number(ov?.net_profit) < 0 },
      ]} />

      {/* التبويبات */}
      <div className="mb-3 inline-flex flex-wrap gap-1 rounded-xl border border-line bg-panel2 p-1" data-acc-tabs>
        {tabs.map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)} data-acc-tab={id}
            className={cx("rounded-lg px-3 py-1.5 text-[12px] font-extrabold transition", tab === id ? "bg-accent text-white shadow" : "text-mute hover:text-ink")}>
            {label}
          </button>
        ))}
      </div>

      {/* دليل الحسابات */}
      {tab === "chart" && <Card>
        {admin && <div className="mb-2 flex justify-end">
          <Btn onClick={() => { setAcctEdit(null); setAcctNew(true); setAcctForm({ code: "", name_ar: "", type: "asset",
            parent_code: "", normal_side: "debit", type_label: "", normal_side_label: "", is_active: true, is_cash_like: false }); }}>
            {t("حساب جديد", "New account")}</Btn>
        </div>}
        {chart === null ? <Spinner /> : chart.length === 0 ? <Empty>{t("مفيش حسابات مطابقة", "No matching accounts")}</Empty> : (
          <Table head={[t("الكود", "Code"), t("اسم الحساب", "Account name"), t("النوع", "Type"), t("طبيعة الرصيد", "Normal side"),
            t("الحساب الأب", "Parent"), t("الرصيد الحالي", "Balance"), t("الحالة", "Status"), t("إجراءات", "Actions")]}>
            {chart.map((a) => (
              <tr key={a.id} data-acc-row={a.code}>
                <Td className="num font-black">{a.code}</Td>
                <Td>{a.name_ar}</Td>
                <Td>{a.type_label || TYPE_AR[a.type] || a.type}</Td>
                <Td>{a.normal_side_label || SIDE_AR[a.normal_side] || a.normal_side}</Td>
                <Td>{a.parent_name ?? "—"}</Td>
                <Td className="num">{money(a.balance)}</Td>
                <Td>{a.is_active ? t("مفتوح", "Open") : t("مقفول", "Closed")}
                  {(a as any).source === "profile" && <div className="text-[10px] font-bold text-mute">
                    {(a as any).locked === "user" ? t("من البروفايل · عدّلته", "From profile · edited") : t("من البروفايل", "From profile")}</div>}</Td>
                <Td>{admin ? <button className="rounded-lg border border-accent/50 px-2 py-[2px] text-[10px] font-black text-accent"
                  onClick={() => { setAcctNew(false); setAcctEdit(a); setAcctForm({ code: a.code, name_ar: a.name_ar, type: a.type,
                    parent_code: a.parent_code ?? "", normal_side: a.normal_side, type_label: a.type_label ?? "",
                    normal_side_label: a.normal_side_label ?? "", is_active: a.is_active, is_cash_like: a.is_cash_like }); }}>
                  {t("تعديل", "Edit")}</button> : "—"}</Td>
              </tr>
            ))}
          </Table>)}
      </Card>}

      {/* القيود اليومية */}
      {tab === "entries" && <Card>
        {entries === null ? <Spinner /> : entries.entries.length === 0 ? <Empty>{t("مفيش قيود في الفترة دي", "No entries in this period")}</Empty> : <>
          <Table head={[t("رقم القيد", "Entry no."), t("التاريخ", "Date"), t("البيان", "Description"), t("المستند المصدر", "Source document"),
            t("مركز التكلفة", "Cost centre"), t("مدين", "Debit"), t("دائن", "Credit"), t("الحالة", "Status"), t("مرفقات", "Files"), t("إجراء", "Action")]}>
            {entries.entries.map((e) => (
              <tr key={e.id} data-acc-entry={e.number}>
                <Td className="num font-black">{e.number}</Td>
                <Td className="num"><span dir="ltr">{dshort(e.date)}</span></Td>
                <Td>{e.memo || "—"}<div className="mt-0.5 text-[10px] text-mute">{e.lines.map((l) => `${l.account} ${l.account_name}`).join(" · ")}</div></Td>
                <Td>{SOURCE_AR[e.source_type] ?? e.source_type}</Td>
                <Td>{e.lines.map((l: any) => l.cost_center_id).filter(Boolean).length
                  ? centers.filter((c) => e.lines.some((l: any) => l.cost_center_id === c.id)).map((c) => c.name).join(" · ")
                  : "—"}</Td>
                <Td className="num">{num(e.debit)}</Td>
                <Td className="num">{num(e.credit)}</Td>
                <Td>{e.status_label || STATUS_AR[e.status] || e.status}</Td>
                <Td className="num">{e.attachment_count || "—"}</Td>
                <Td>{admin && !e.reversal_of_id && e.source_type !== "reversal"
                  ? <button className="rounded-lg border border-bad/40 px-2 py-[2px] text-[10px] font-black text-bad" onClick={() => void reverseEntry(e)}>{t("عكس", "Reverse")}</button>
                  : "—"}</Td>
              </tr>
            ))}
          </Table>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[12px] font-bold text-mute">
            <span>{t("عدد القيود", "Entries")}: <span className="num">{num(entries.total)}</span></span>
            <span>{t("إجمالي مدين", "Total debit")}: <span className="num text-ink">{num(entryTotals.debit)}</span> · {t("إجمالي دائن", "Total credit")}: <span className="num text-ink">{num(entryTotals.credit)}</span></span>
          </div>
        </>}
      </Card>}

      {/* السندات */}
      {tab === "vouchers" && <Card>
        {vouchers === null ? <Spinner /> : vouchers.length === 0 ? <Empty>{t("مفيش سندات في الفترة دي", "No vouchers in this period")}</Empty> : (
          <Table head={[t("النوع", "Type"), t("التاريخ", "Date"), t("الطرف", "Party"), t("طريقة الدفع", "Method"), t("المبلغ", "Amount"), t("ملاحظة", "Note")]}>
            {vouchers.map((v) => (
              <tr key={`${v.kind}-${v.id}`}>
                <Td>{v.kind === "customer_receipt" ? t("سند قبض", "Receipt") : t("سند صرف", "Payment")}</Td>
                <Td className="num"><span dir="ltr">{dshort(v.date)}</span></Td>
                <Td>{v.party ?? "—"}</Td>
                <Td>{v.method ?? "—"}</Td>
                <Td className="num">{num(v.amount)}</Td>
                <Td>{v.note ?? "—"}</Td>
              </tr>
            ))}
          </Table>)}
      </Card>}

      {/* كشوف الحسابات */}
      {tab === "statements" && <Card>
        <div className="mb-3 flex flex-wrap items-end gap-2">
          <Field label={t("نوع الكشف", "Statement type")}>
            <Select value={stmtPick.kind} onChange={(e) => { const kind = e.target.value as any; const id = kind === "account" ? (accounts[0]?.id ?? null) : null; setStmtPick({ kind, id }); setStmt(null); }} className="w-[160px]">
              <option value="account">{t("حساب", "Account")}</option>
              <option value="customer">{t("عميل", "Customer")}</option>
              <option value="supplier">{t("مورد", "Supplier")}</option>
            </Select>
          </Field>
          <Field label={t("الاختيار", "Pick")}>
            <Select value={stmtPick.id ?? ""} onChange={(e) => { setStmtPick({ ...stmtPick, id: Number(e.target.value) }); setStmt(null); }} className="w-[240px]">
              <option value="">—</option>
              {(stmtPick.kind === "account" ? accounts : stmtPick.kind === "customer" ? parties.customers : parties.suppliers).map((x: any) => (
                <option key={x.id} value={x.id}>{stmtPick.kind === "account" ? `${x.code} — ${x.name_ar}` : x.name}</option>
              ))}
            </Select>
          </Field>
          <Btn onClick={() => void loadStatement()} className="mb-1">{t("اعرض", "Show")}</Btn>
        </div>
        {stmtBusy ? <Spinner /> : !stmt ? <Empty>{t("اختار حساب أو طرف واعرض الكشف", "Pick an account or party")}</Empty> : <>
          <div className="mb-2 text-[12px] font-black">{stmt.title}</div>
          <Table head={[t("التاريخ", "Date"), t("رقم القيد", "Entry"), t("البيان", "Description"), t("مدين", "Debit"), t("دائن", "Credit"), t("الرصيد", "Balance")]}>
            <tr className="bg-panel2/50"><Td>—</Td><Td>—</Td><Td>{t("رصيد افتتاحي", "Opening balance")}</Td><Td>—</Td><Td>—</Td><Td className="num">{num(stmt.opening)}</Td></tr>
            {stmt.rows.map((r: any, i: number) => (
              <tr key={i}><Td className="num"><span dir="ltr">{dshort(r.date)}</span></Td><Td className="num">{r.number}</Td><Td>{r.memo || "—"}</Td>
                <Td className="num">{num(r.debit)}</Td><Td className="num">{num(r.credit)}</Td><Td className="num">{num(r.balance_shown ?? r.balance)}</Td></tr>
            ))}
          </Table>
          <div className="mt-2 text-end text-[12px] font-black">{t("الرصيد الختامي", "Closing balance")}: <span className="num">{num(stmt.closing)}</span></div>
        </>}
      </Card>}

      {/* الشيكات */}
      {tab === "cheques" && <Card>
        {cheques === null ? <Spinner /> : cheques.length === 0 ? <Empty>{t("مفيش شيكات متسجلة", "No cheques recorded")}</Empty> : (
          <Table head={[t("الاتجاه", "Direction"), t("الرقم", "Number"), t("البنك", "Bank"), t("الساحب", "Drawer"), t("الطرف", "Party"),
            t("المبلغ", "Amount"), t("الاستحقاق", "Due"), t("الحالة", "Status"), t("إجراء", "Action")]}>
            {cheques.map((c) => (
              <tr key={c.id} className={c.overdue ? "bg-bad/5" : undefined}>
                <Td>{c.direction === "in" ? t("داخل", "In") : t("خارج", "Out")}</Td>
                <Td className="num">{c.number || "—"}</Td>
                <Td>{c.bank || "—"}</Td>
                <Td>{c.drawer}</Td>
                <Td>{c.party ?? "—"}</Td>
                <Td className="num">{num(c.amount)}</Td>
                <Td className="num"><span dir="ltr">{dshort(c.due_on)}</span></Td>
                <Td className={cx(c.overdue && "text-bad")}>{c.status_label || CHEQUE_AR[c.status] || c.status}{c.overdue ? ` · ${t("متأخر", "late")} ${num(-c.days)}${t(" يوم", "d")}` : ""}</Td>
                <Td>{admin && c.status !== "collected" && c.status !== "cancelled" ? <span className="flex gap-1">
                  <button className="rounded-lg border border-ok/40 px-2 py-[2px] text-[10px] font-black text-ok" onClick={() => void moveCheque(c, "collected")}>{t("تحصيل", "Collect")}</button>
                  <button className="rounded-lg border border-line px-2 py-[2px] text-[10px] font-black text-mute" onClick={() => void moveCheque(c, "returned")}>{t("إرجاع", "Return")}</button>
                </span> : "—"}</Td>
              </tr>
            ))}
          </Table>)}
        <div className="mt-4 rounded-xl border border-line bg-panel2 p-3" data-bank-rec>
          <div className="mb-2 flex flex-wrap items-end gap-2">
            <div className="text-[12px] font-black">{t("التسوية البنكية", "Bank reconciliation")}</div>
            <Field label={t("الحساب البنكي", "Bank account")}>
              <Select value={bankAcc ?? ""} onChange={(e) => { const id = Number(e.target.value); setBankAcc(id); void loadBankRec(id); }} className="w-[220px]">
                <option value="">—</option>
                {accounts.filter((a) => a.is_cash_like).map((a) => <option key={a.id} value={a.id}>{a.code} — {a.name_ar}</option>)}
              </Select>
            </Field>
            {bankRec && <div className="mb-1 flex flex-wrap gap-3 text-[11px] font-bold">
              <span>{t("رصيد الدفاتر", "Book")}: <span className="num" dir="ltr">{num(bankRec.book_balance)}</span></span>
              <span>{t("رصيد الكشف", "Statement")}: <span className="num" dir="ltr">{num(bankRec.statement_balance)}</span></span>
              <span className={Number(bankRec.difference) === 0 ? "text-ok" : "text-bad"}>{t("الفرق", "Difference")}: <span className="num" dir="ltr">{num(bankRec.difference)}</span></span>
            </div>}
            {bankRec && admin && <Btn className="mb-1" kind="soft" disabled={busy} onClick={() => void closeBankRec()}>{t("قفل التسوية", "Close reconciliation")}</Btn>}
          </div>
          {!bankRec ? <div className="text-[11px] text-mute">{t("اختار الحساب البنكي عشان تشوف الكشف والحركة", "Pick a bank account to see the statement and the book")}</div> : <>
            <div className="grid gap-2 sm:grid-cols-5">
              <Field label={t("التاريخ", "Date")}><Input type="date" dir="ltr" value={stmtLine.statement_date} onChange={(e) => setStmtLine({ ...stmtLine, statement_date: e.target.value })} /></Field>
              <Field label={t("البيان", "Description")}><Input value={stmtLine.description} onChange={(e) => setStmtLine({ ...stmtLine, description: e.target.value })} /></Field>
              <Field label={t("وارد", "In")}><Input dir="ltr" inputMode="decimal" value={stmtLine.money_in} onChange={(e) => setStmtLine({ ...stmtLine, money_in: e.target.value, money_out: "" })} /></Field>
              <Field label={t("صادر", "Out")}><Input dir="ltr" inputMode="decimal" value={stmtLine.money_out} onChange={(e) => setStmtLine({ ...stmtLine, money_out: e.target.value, money_in: "" })} /></Field>
              <div className="self-end"><Btn disabled={busy} onClick={() => void addStatementLine()}>{t("إضافة سطر", "Add line")}</Btn></div>
            </div>
            <div className="mt-2">
              <Table head={[t("تاريخ الكشف", "Statement date"), t("البيان", "Description"), t("وارد", "In"), t("صادر", "Out"), t("مطابقة مع حركة الدفاتر", "Match a book movement")]}>
                {(bankRec.statement_lines ?? []).map((sl: any) => (
                  <tr key={sl.id}>
                    <Td className="num"><span dir="ltr">{dshort(sl.date)}</span></Td>
                    <Td>{sl.description || "—"}</Td>
                    <Td className="num">{num(sl.money_in)}</Td>
                    <Td className="num">{num(sl.money_out)}</Td>
                    <Td>
                      {sl.ignored ? <span className="text-[11px] font-black text-mute">{t("متجاهل", "Ignored")}</span> :
                        <Select value={sl.journal_line_id ?? ""} onChange={(e) => void matchBankLine(sl.id, e.target.value ? Number(e.target.value) : null)}
                          className="w-[280px]">
                          <option value="">{t("لسه مش مطابق", "Not matched")}</option>
                          {(bankRec.book_lines ?? []).filter((b: any) => !b.matched || b.journal_line_id === sl.journal_line_id).map((b: any) => (
                            <option key={b.journal_line_id} value={b.journal_line_id}>
                              {`${dshort(b.date)} · ${b.number} · ${num(b.debit || b.credit)} · ${b.memo ?? ""}`}
                            </option>
                          ))}
                        </Select>}
                    </Td>
                  </tr>
                ))}
              </Table>
            </div>
          </>}
        </div>
      </Card>}

      {/* التقارير */}
      {tab === "reports" && <Card>
        <div className="mb-3 flex gap-1 rounded-xl border border-line bg-panel2 p-1">
          {([["tb", t("ميزان المراجعة", "Trial balance")], ["is", t("قائمة الدخل", "Income statement")], ["bs", t("الميزانية", "Balance sheet")], ["tax", t("الضريبة", "Tax")]] as [typeof reports, string][]).map(([id, label]) => (
            <button key={id} onClick={() => setReports(id)} className={cx("rounded-lg px-3 py-1.5 text-[12px] font-extrabold", reports === id ? "bg-accent text-white" : "text-mute hover:text-ink")}>{label}</button>
          ))}
        </div>
        {!report ? <Spinner /> : reports === "tb" ? (
          <Table head={[t("الكود", "Code"), t("الحساب", "Account"), t("مدين", "Debit"), t("دائن", "Credit")]}>
            {(report.rows ?? []).map((r: any, i: number) => (
              <tr key={i}><Td className="num">{r.code}</Td><Td>{r.name_ar}</Td><Td className="num">{num(r.debit)}</Td><Td className="num">{num(r.credit)}</Td></tr>
            ))}
            <tr className="bg-panel2/60 font-black"><Td /><Td>{t("الإجمالي", "Total")}</Td><Td className="num">{num(report.total_debit)}</Td><Td className="num">{num(report.total_credit)}</Td></tr>
          </Table>
        ) : reports === "tax" ? (
          <div className="space-y-2" data-tax-report>
            <Table head={[t("البند", "Item"), t("المبلغ", "Amount")]}>
              <tr><Td>{t("ضريبة مخرجات (على المبيعات)", "Output tax")}</Td><Td className="num">{num(taxReport?.output_tax ?? 0)}</Td></tr>
              <tr><Td>{t("ضريبة مدخلات (على المشتريات)", "Input tax")}</Td><Td className="num">{num(taxReport?.input_tax ?? 0)}</Td></tr>
              <tr className="bg-panel2/60 font-black"><Td>{t("صافي المستحق", "Net due")}</Td><Td className="num">{num(taxReport?.net_due ?? 0)}</Td></tr>
            </Table>
            <p className="text-[11px] font-bold text-mute">{tax?.enabled ? t("الضريبة مفتوحة", "Tax is on") : t("الضريبة مقفولة — مفيش أرقام بتتحرك", "Tax is off — nothing moves")}</p>
          </div>
        ) : reports === "is" ? (
          <Table head={[t("الحساب", "Account"), t("النوع", "Type"), t("المبلغ", "Amount")]}>
            {(report.lines ?? []).map((r: any, i: number) => (
              <tr key={i}><Td>{r.code} — {r.name_ar}</Td><Td>{TYPE_AR[r.type] ?? r.type}</Td><Td className="num">{num(r.amount)}</Td></tr>
            ))}
            {/* سطرين منفصلين: 4400/4950 إيرادات أخرى، و6900 مصاريف أخرى — مش مبيعات ومش مخصومة من المبيعات */}
            <tr><Td>{t("إيرادات أخرى", "Other income")}</Td><Td>{t("إيراد", "Revenue")}</Td><Td className="num">{num(report.other_income ?? 0)}</Td></tr>
            <tr><Td>{t("مصاريف أخرى", "Other expenses")}</Td><Td>{t("مصروف", "Expense")}</Td><Td className="num">{num(report.other_expenses ?? 0)}</Td></tr>
            <tr className="bg-panel2/60 font-black"><Td>{t("صافي الربح", "Net profit")}</Td><Td /><Td className="num">{num(report.net_profit)}</Td></tr>
          </Table>
        ) : (
          <Table head={[t("البند", "Section"), t("الحساب", "Account"), t("الرصيد", "Balance")]}>
            {["asset", "liability", "equity"].flatMap((sec) => (report[sec] ?? []).map((r: any, i: number) => (
              <tr key={`${sec}-${i}`}><Td>{TYPE_AR[sec]}</Td><Td>{r.code} — {r.name_ar}</Td><Td className="num">{num(r.balance ?? r.amount ?? 0)}</Td></tr>
            )))}
          </Table>
        )}
      </Card>}

      {/* الإعدادات */}
      {tab === "closing" && <div className="space-y-3" data-closing>
        <Card title={t("حالة الإقفال", "Closing status")}>
          <div className={cx("rounded-xl border p-3 text-sm font-black",
            closing?.closed_through ? "border-bad/40 bg-bad/10 text-bad" : "border-ok/40 bg-ok/10 text-ok")} data-closing-line>
            {closing ? closing.message : t("بجيب حالة الإقفال…", "Loading the closing status…")}
          </div>
          <p className="mt-2 text-xs font-bold text-mute">
            {t("الإقفال بيتعمل شهر بشهر. أي قيد بتاريخ جوه شهر مقفول بيترفض — يدوي أو تلقائي (بيع، شراء، خزينة، مصروف) — والسيرفر بيرجّع السبب بنصه على الشاشة. الفتح بيرجّع الشهر للتعديل تاني، وكل إقفال/فتح بيتسجل في التدقيق.",
               "Closing is done month by month. Any entry dated inside a closed month is refused - manual or automatic (sale, purchase, treasury, expense) - and the server returns the reason on screen. Reopening allows edits again, and every close/reopen is audited.")}
          </p>
        </Card>
        <Card title={t("الفترات الشهرية", "Monthly periods")}>
          {!periods ? <Spinner /> : periods.map((y) => (
            <div key={y.id} className="mb-3">
              <div className="mb-1 text-[12px] font-black">{y.name} · {dshort(y.starts_on)} — {dshort(y.ends_on)}</div>
              <Table head={[t("الشهر", "Month"), t("من", "From"), t("إلى", "To"), t("الحالة", "Status"), t("إجراء", "Action")]}>
                {(y.periods ?? []).map((p: any) => (
                  <tr key={p.id} data-closing-month={p.month}><Td className="num">{p.month}</Td>
                    <Td className="num"><span dir="ltr">{dshort(p.starts_on)}</span></Td>
                    <Td className="num"><span dir="ltr">{dshort(p.ends_on)}</span></Td>
                    <Td className={p.status === "closed" ? "text-bad" : "text-ok"}>{p.status === "closed" ? t("مقفولة", "Closed") : t("مفتوحة", "Open")}</Td>
                    <Td>{admin ? <button className="rounded-lg border border-line px-2 py-[2px] text-[10px] font-black"
                      data-closing-toggle={p.month}
                      onClick={() => void askClose(p.id, p.month, p.status === "closed", p.status)}>{p.status === "closed" ? t("فتح", "Reopen") : t("إقفال", "Close")}</button> : "—"}</Td></tr>
                ))}
              </Table>
            </div>
          ))}
        </Card>
      </div>}

      {tab === "settings" && <div className="space-y-3">
        <Card title={t("ضريبة المبيعات", "Sales tax")}>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
            <Field label={t("التشغيل", "Switch")}>
              <Select value={tax?.enabled ? "1" : "0"} onChange={(e) => void saveTax(e.target.value === "1", String(tax?.rate ?? 0))}>
                <option value="0">{t("مقفولة", "Off")}</option><option value="1">{t("مفتوحة", "On")}</option>
              </Select>
            </Field>
            <Field label={t("النسبة %", "Rate %")}>
              <Input dir="ltr" inputMode="decimal" key={`tax-${tax?.rate ?? "x"}`} defaultValue={String(tax?.rate ?? 0)} data-tax-rate
                onBlur={(e) => void saveTax(!!tax?.enabled, e.target.value)} />
            </Field>
            <Field label={t("مسجل في ض.ق.م؟", "VAT registered?")} hint={tax?.registered ? undefined : t("لا: الضريبة بتفضل جوه الإيراد/التكلفة ومفيش حساب ضريبة", "No: tax stays inside revenue/cost, no tax account")}>
              <Select value={tax?.registered ? "1" : "0"} onChange={(e) => void saveTax(!!tax?.enabled, String(tax?.rate ?? 0), e.target.value === "1")} data-vat-registered>
                <option value="0">{t("لا", "No")}</option><option value="1">{t("أيوه", "Yes")}</option>
              </Select>
            </Field>
            <Field label={t("التصنيف (اكتب اللي تحبه)", "Classification (type anything)")}>
              <Combo list={taxLabelList} add={addTaxLabel} value={taxLabel} onChange={setTaxLabel} label={t("التصنيف", "Classification")} />
            </Field>
            <div className="self-end rounded-xl border border-line bg-panel2 px-2 py-1 text-[11px] font-bold leading-5">
              {taxReport ? <div className="space-y-0.5 whitespace-nowrap">
                <div>{t("مخرجات", "Output")}: <span className="num" dir="ltr">{num(taxReport.output_tax)}</span></div>
                <div>{t("مدخلات", "Input")}: <span className="num" dir="ltr">{num(taxReport.input_tax)}</span></div>
                <div>{t("صافي المستحق", "Net due")}: <span className="num" dir="ltr">{num(taxReport.net_due)}</span></div>
              </div> : "—"}
            </div>
          </div>
          <p className="mt-2 text-[11px] font-bold text-mute">{t("الأسعار شاملة الضريبة: بتتجزّأ من إجمالي الفاتورة على حساب 2150، مش بتزوّد اللي العميل بيدفعه.", "Prices include the tax: it is carved out of the invoice total to account 2150, never added on top.")}</p>
        </Card>
        <Card title={t("مراكز التكلفة", "Cost centres")}>
          <div className="mb-2 flex flex-wrap items-end gap-2">
            <Field label={t("مركز جديد (اكتب الاسم)", "New cost centre (type the name)")}>
              <Combo list={centerList.concat(centers.map((c) => ({ value: c.name, label: c.name })))} add={addCenter}
                value={newCenter} onChange={setNewCenter} label={t("مركز التكلفة", "Cost centre")} />
            </Field>
            <Btn className="mb-1" disabled={busy || !newCenter.trim()} onClick={async () => {
              const id = await ensureCenter(newCenter.trim()); if (id) { setNewCenter(""); toast(t("اتضاف المركز", "Cost centre added"), "ok"); }
            }}>{t("إضافة", "Add")}</Btn>
          </div>
          {centers.length === 0 ? <Empty>{t("مفيش مراكز تكلفة بعد", "No cost centres yet")}</Empty> : (
            <Table head={[t("الكود", "Code"), t("الاسم", "Name")]}>
              {centers.map((c) => <tr key={c.id}><Td className="num">{c.code}</Td><Td>{c.name}</Td></tr>)}
            </Table>)}
        </Card>
        <Card title={t("ربط الحسابات", "Account mapping")}>
          {!mappings ? <Spinner /> : <Table head={[t("البند", "Key"), t("الحساب الحالي", "Current account"), t("تغيير", "Change")]}>
            {mappings.map((m) => (
              <tr key={m.key}><Td>{m.label_ar}</Td><Td className="num">{m.account} — {m.account_name}</Td>
                <Td>{admin ? <Select value={m.account} onChange={(e) => void setMapping(m.key, e.target.value)} className="w-[220px]">
                  {chart?.map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}
                </Select> : "—"}</Td></tr>
            ))}
          </Table>}
        </Card>
        <Card title={t("الفترات والإقفال", "Periods and closing")}>
          {!periods ? <Spinner /> : periods.map((y) => (
            <div key={y.id} className="mb-3">
              <div className="mb-1 text-[12px] font-black">{y.name} · {dshort(y.starts_on)} — {dshort(y.ends_on)}</div>
              <Table head={[t("الشهر", "Month"), t("من", "From"), t("إلى", "To"), t("الحالة", "Status"), t("إجراء", "Action")]}>
                {(y.periods ?? []).map((p: any) => (
                  <tr key={p.id}><Td className="num">{p.month}</Td><Td className="num"><span dir="ltr">{dshort(p.starts_on)}</span></Td><Td className="num"><span dir="ltr">{dshort(p.ends_on)}</span></Td>
                    <Td className={p.status === "closed" ? "text-bad" : "text-ok"}>{p.status === "closed" ? t("مقفولة", "Closed") : t("مفتوحة", "Open")}</Td>
                    <Td>{admin ? <button className="rounded-lg border border-line px-2 py-[2px] text-[10px] font-black"
                      onClick={() => void askClose(p.id, p.month, p.status === "closed", p.status)}>{p.status === "closed" ? t("فتح", "Reopen") : t("إقفال", "Close")}</button> : "—"}</Td></tr>
                ))}
              </Table>
            </div>
          ))}
        </Card>
      </div>}

      <Modal open={!!closeAsk} onClose={() => { setCloseAsk(null); setCloseErr(""); }}
        title={closeAsk?.reopen ? t("فتح الفترة للتعديل", "Reopen the period") : t("إقفال الفترة", "Close the period")}>
        {closeAsk && <div className="space-y-3 text-sm font-bold" data-closing-ask>
          <p>{t(`الشهر`, "Month")}: <b className="num">{closeAsk.month}</b>
            {closeInfo ? <span className="text-mute"> · <span dir="ltr">{dshort(closeInfo.starts_on)} — {dshort(closeInfo.ends_on)}</span></span> : null}</p>
          {!closeInfo ? <Spinner /> : <div className="rounded-xl border border-line bg-panel2/50 p-2 text-[12px]">
            <div>{t("قيود مرحّلة في الشهر", "Posted entries in the month")}: <b className="num" data-closing-count>{closeInfo.entries}</b></div>
            <div>{t("إجمالي المدين", "Total debit")}: <b className="num" data-closing-total>{money(Number(closeInfo.total))}</b></div>
            {closeInfo.drafts > 0 && <div className="text-bad" data-closing-drafts>{t(`مسودات لسه: ${closeInfo.drafts}`, `Drafts left: ${closeInfo.drafts}`)}</div>}
          </div>}
          <p className="text-xs text-mute">{closeAsk.reopen
            ? t("الفتح بيرجّع الشهر للتعديل تاني، والحركة اللي فيه هتبقى قابلة للتغيير.",
                "Reopening lets the month be edited again; its movement becomes changeable.")
            : t("بعد الإقفال، أي قيد بتاريخ جوه الشهر ده بيترفض (يدوي أو تلقائي)، ومينفعش يتعدل. العملية بتتسجل في التدقيق.",
                "After closing, any entry dated inside this month is refused (manual or automatic) and cannot be edited. The action is audited.")}</p>
          {closeErr && <p className="rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-closing-error>{closeErr}</p>}
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => { setCloseAsk(null); setCloseErr(""); }}>{t("إلغاء", "Cancel")}</Btn>
            <Btn data-closing-confirm disabled={busy || !closeInfo || (!!closeErr && !closeAsk.reopen)}
              onClick={() => void closePeriod(closeAsk.id, closeAsk.reopen)}>
              {closeAsk.reopen ? t("أيوه، افتح الشهر", "Yes, reopen") : t("أيوه، اقفل الشهر", "Yes, close")}</Btn>
          </div>
        </div>}
      </Modal>

      {/* تعديل حساب */}
      <Modal open={!!acctEdit || acctNew} onClose={() => { setAcctEdit(null); setAcctNew(false); }}
        title={acctEdit ? t("تعديل حساب", "Edit account") : t("حساب جديد", "New account")}>
        {(acctEdit || acctNew) && <div className="space-y-2">
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label={t("الكود", "Code")}><Input value={acctForm.code} dir="ltr"
              onChange={(e) => setAcctForm({ ...acctForm, code: e.target.value })} /></Field>
            <Field label={t("نوع الحساب المحاسبي", "Accounting type")}>
              <select className="w-full rounded-lg border px-2 py-1" value={acctForm.type}
                onChange={(e) => setAcctForm({ ...acctForm, type: e.target.value })}>
                {[["asset", t("أصول", "Assets")], ["liability", t("التزامات", "Liabilities")], ["equity", t("حقوق ملكية", "Equity")],
                  ["revenue", t("إيرادات", "Revenue")], ["expense", t("مصروفات", "Expenses")]].map(([v, l]) =>
                  <option key={v} value={v}>{l}</option>)}
              </select></Field>
            <Field label={t("الحساب الأب (كود)", "Parent (code)")}>
              <Input value={acctForm.parent_code} dir="ltr" list="acc-parents"
                onChange={(e) => setAcctForm({ ...acctForm, parent_code: e.target.value })} />
              <datalist id="acc-parents">{chart?.map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}</datalist>
            </Field>
            <label className="flex items-center gap-2 self-end text-sm font-bold"><input type="checkbox" checked={acctForm.is_cash_like}
              onChange={(e) => setAcctForm({ ...acctForm, is_cash_like: e.target.checked })} />{t("حساب نقدي/بنكي", "Cash or bank account")}</label>
          </div>
          <Field label={t("الاسم", "Name")}><Input value={acctForm.name_ar} onChange={(e) => setAcctForm({ ...acctForm, name_ar: e.target.value })} /></Field>
          <Field label={t("نوع الحساب (اكتب اللي تحبه)", "Account type (type anything)")}>
            <Combo list={typeList} add={addType} value={acctForm.type_label}
              onChange={(v) => setAcctForm({ ...acctForm, type_label: v })} label={t("النوع", "Type")} />
          </Field>
          <Field label={t("طبيعة الرصيد (اكتب اللي تحبه)", "Normal side (type anything)")}>
            <Combo list={sideList} add={addSide} value={acctForm.normal_side_label}
              onChange={(v) => setAcctForm({ ...acctForm, normal_side_label: v,
                normal_side: /دائن|credit|دائن/i.test(v) && !/مدين/.test(v) ? "credit" : acctForm.normal_side })} label={t("طبيعة الرصيد", "Normal side")} />
          </Field>
          <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" checked={acctForm.is_active} onChange={(e) => setAcctForm({ ...acctForm, is_active: e.target.checked })} />{t("الحساب مفتوح", "Account open")}</label>
          <div className="flex justify-end gap-2 pt-2"><Btn kind="ghost" onClick={() => { setAcctEdit(null); setAcctNew(false); }}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={() => void saveAccount()}>{t("حفظ", "Save")}</Btn></div>
        </div>}
      </Modal>

      {/* قيد جديد */}
      <Modal open={newEntry} onClose={() => setNewEntry(false)} title={t("قيد يدوي", "Manual entry")} wide>
        <div className="space-y-2">
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label={t("التاريخ", "Date")}><Input type="date" dir="ltr" value={entryForm.entry_date} onChange={(e) => setEntryForm({ ...entryForm, entry_date: e.target.value })} /></Field>
            <Field label={t("البيان", "Description")}><Input value={entryForm.memo} onChange={(e) => setEntryForm({ ...entryForm, memo: e.target.value })} /></Field>
            <Field label={t("مركز التكلفة (اكتب اللي تحبه)", "Cost centre (type anything)")}>
              <Combo list={centerList.concat(centers.map((c) => ({ value: c.name, label: c.name })))} add={addCenter}
                value={entryForm.cost_center} onChange={(v) => setEntryForm({ ...entryForm, cost_center: v })} label={t("مركز التكلفة", "Cost centre")} />
            </Field>
            <Field label={t("الفرع (اكتب اللي تحبه)", "Branch (type anything)")}>
              <Combo list={branchList.concat(branches.map((b) => ({ value: b.name, label: b.name })))} add={addBranch}
                value={entryForm.branch} onChange={(v) => setEntryForm({ ...entryForm, branch: v })} label={t("الفرع", "Branch")} />
            </Field>
            <Field label={t("حالة القيد (اكتب اللي تحبه)", "Entry status (type anything)")}>
              <Combo list={entryStatusList} add={addEntryStatus} value={entryForm.status_label}
                onChange={(v) => setEntryForm({ ...entryForm, status_label: v })} label={t("الحالة", "Status")} />
            </Field>
          </div>
          <Table head={[t("الحساب", "Account"), t("مدين", "Debit"), t("دائن", "Credit")]}>
            {entryForm.lines.map((l, i) => (
              <tr key={i}>
                <Td><Select value={l.account} onChange={(e) => { const ls = [...entryForm.lines]; ls[i] = { ...l, account: e.target.value }; setEntryForm({ ...entryForm, lines: ls }); }} className="w-full">
                  <option value="">—</option>{(chart ?? []).map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}
                </Select></Td>
                <Td><Input dir="ltr" inputMode="decimal" value={l.debit} onChange={(e) => { const ls = [...entryForm.lines]; ls[i] = { ...l, debit: e.target.value, credit: "" }; setEntryForm({ ...entryForm, lines: ls }); }} /></Td>
                <Td><Input dir="ltr" inputMode="decimal" value={l.credit} onChange={(e) => { const ls = [...entryForm.lines]; ls[i] = { ...l, credit: e.target.value, debit: "" }; setEntryForm({ ...entryForm, lines: ls }); }} /></Td>
              </tr>
            ))}
          </Table>
          <div className="flex justify-between">
            <Btn kind="ghost" onClick={() => setEntryForm({ ...entryForm, lines: [...entryForm.lines, { account: "", debit: "", credit: "" }] })}>{t("سطر إضافي", "Add line")}</Btn>
            <div className="flex items-center gap-3 text-[12px] font-black">
              <span>{t("مدين", "Debit")} <span className="num" dir="ltr">{num(entryForm.lines.reduce((s, l) => s + Number(l.debit || 0), 0))}</span></span>
              <span>{t("دائن", "Credit")} <span className="num" dir="ltr">{num(entryForm.lines.reduce((s, l) => s + Number(l.credit || 0), 0))}</span></span>
            </div>
          </div>
          {entryErr && <p className="rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-je-error>{entryErr}</p>}
          <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => { setNewEntry(false); setEntryErr(""); }}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={() => void postEntry()}>{t("ترحيل القيد", "Post entry")}</Btn></div>
        </div>
      </Modal>

      {/* شيك جديد */}
      <Modal open={chequeOpen} onClose={() => setChequeOpen(false)} title={t("شيك جديد", "New cheque")} wide>
        <div className="space-y-2">
          <div className="grid gap-2 sm:grid-cols-3">
            <Field label={t("الاتجاه", "Direction")}><Select value={chequeForm.direction} onChange={(e) => setChequeForm({ ...chequeForm, direction: e.target.value })}>
              <option value="in">{t("شيك داخل (من عميل)", "Incoming")}</option><option value="out">{t("شيك خارج (لمورد)", "Outgoing")}</option></Select></Field>
            <Field label={t("الرقم", "Number")}><Input dir="ltr" value={chequeForm.number} onChange={(e) => setChequeForm({ ...chequeForm, number: e.target.value })} /></Field>
            <Field label={t("البنك (اكتب اللي تحبه)", "Bank (type anything)")}>
              <Combo list={bankList} add={addBank} value={chequeForm.bank} onChange={(v) => setChequeForm({ ...chequeForm, bank: v })} label={t("البنك", "Bank")} />
            </Field>
            <Field label={t("الساحب / المستفيد", "Drawer")}><Input value={chequeForm.drawer} onChange={(e) => setChequeForm({ ...chequeForm, drawer: e.target.value })} /></Field>
            <Field label={t("المبلغ", "Amount")}><Input dir="ltr" inputMode="decimal" value={chequeForm.amount} onChange={(e) => setChequeForm({ ...chequeForm, amount: e.target.value })} /></Field>
            <Field label={t("تاريخ الاستحقاق", "Due date")}><Input type="date" dir="ltr" value={chequeForm.due_on} onChange={(e) => setChequeForm({ ...chequeForm, due_on: e.target.value })} /></Field>
            {chequeForm.direction === "in"
              ? <Field label={t("العميل", "Customer")}><Select value={chequeForm.customer_id} onChange={(e) => setChequeForm({ ...chequeForm, customer_id: e.target.value })}>
                <option value="">—</option>{parties.customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
              : <Field label={t("المورد", "Supplier")}><Select value={chequeForm.supplier_id} onChange={(e) => setChequeForm({ ...chequeForm, supplier_id: e.target.value })}>
                <option value="">—</option>{parties.suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>}
            <Field label={t("ملاحظة", "Note")}><Input value={chequeForm.note} onChange={(e) => setChequeForm({ ...chequeForm, note: e.target.value })} /></Field>
          </div>
          <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setChequeOpen(false)}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={() => void addCheque()}>{t("حفظ الشيك", "Save cheque")}</Btn></div>
        </div>
      </Modal>

      {/* سند قبض / صرف */}
      <Modal open={!!payOpen} onClose={() => setPayOpen(null)} title={payOpen?.kind === "customer" ? t("سند قبض", "Receipt voucher") : t("سند صرف", "Payment voucher")}>
        {payOpen && <div className="space-y-2">
          <Field label={payOpen.kind === "customer" ? t("العميل", "Customer") : t("المورد", "Supplier")}>
            <Select value={payForm.party_id} onChange={(e) => setPayForm({ ...payForm, party_id: e.target.value })}>
              <option value="">—</option>
              {(payOpen.kind === "customer" ? parties.customers : parties.suppliers).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </Field>
          <Field label={t("طريقة الدفع (اكتب اللي تحبه)", "Payment method (type anything)")}>
            <Combo list={methods.map((m) => ({ value: m.name_ar, label: m.name_ar }))} add={() => {}}
              value={payMethodName} onChange={(v) => setPayMethodName(v)} label={t("طريقة الدفع", "Payment method")} />
          </Field>
          <Field label={t("المبلغ", "Amount")}><Input dir="ltr" inputMode="decimal" value={payForm.amount} onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })} /></Field>
          <Field label={t("التاريخ", "Date")}><Input type="date" dir="ltr" value={payForm.paid_on} onChange={(e) => setPayForm({ ...payForm, paid_on: e.target.value })} /></Field>
          <Field label={t("ملاحظة", "Note")}><Input value={payForm.note} onChange={(e) => setPayForm({ ...payForm, note: e.target.value })} /></Field>
          <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setPayOpen(null)}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={() => void savePayment()}>{t("حفظ", "Save")}</Btn></div>
        </div>}
      </Modal>
    </Page>
  );
}

/** الحاجز المالي: الشاشة دي بتتعرض بس لو الصلاحية موجودة، وإلا «مالكش صلاحية». */
export default function AccountingPage() {
  return <Guard perm="accounting.view" what={{ ar: "الحسابات", en: "accounting" }}><AccountingPageBody /></Guard>;
}
