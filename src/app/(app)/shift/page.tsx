"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Badge, Btn, Card, Empty, Field, Input, Page, Select, Spinner, Table, Td, useAsync } from "@/components/ui";
import { useFeatures } from "@/lib/features";

function fmtDT(v?: string | null) {
  if (!v) return "-";
  const d = new Date(v);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

const NOTES = [200, 100, 50, 20, 10, 5, 1];

export default function Shift() {
  const { t, lang, toast } = useApp();
  const ar = lang === "ar";
  const feat = useFeatures();
  const enabled = feat.enabled("shift_close");
  const cur = useAsync<any>(() => api("shifts/current"), []);
  const branches = useAsync<any[]>(() => api("organization/branches").catch(() => []), []);
  const hist = useAsync<any[]>(() => api("shifts", { query: { limit: 50 } }), []);

  const [opening, setOpening] = useState("");
  const [branch, setBranch] = useState("");
  const [dens, setDens] = useState<Record<number, string>>({});
  const [coins, setCoins] = useState("");
  const [others, setOthers] = useState<Record<number, string>>({});
  const [note, setNote] = useState("");
  const [floatNext, setFloatNext] = useState("");
  const [approver, setApprover] = useState("");
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState({ status: "", cashier: "" });

  const sh = cur.data?.shift;
  const lines: any[] = cur.data?.lines ?? [];
  const cfg = cur.data?.settings ?? { reason_required_above: "50", approve_above: "500", next_float_default: "0" };
  const cash = lines.find((l) => l.is_cash);
  const cashCounted = useMemo(
    () => NOTES.reduce((s, d) => s + d * Number(dens[d] || 0), 0) + Number(coins || 0),
    [dens, coins]);
  const countedOf = (l: any) => (l.is_cash ? cashCounted : Number(others[l.method_id] ?? l.expected ?? 0));
  const varianceOf = (l: any) => countedOf(l) - Number(l.expected ?? 0);
  const worst = lines.reduce((m, l) => Math.max(m, Math.abs(varianceOf(l))), 0);
  const needReason = worst > Number(cfg.reason_required_above);
  const needApproval = worst > Number(cfg.approve_above);
  const handed = cashCounted - Number(floatNext || 0);

  // Enter يروح للخانة اللي بعدها، والتركيز يبدأ على أول خانة
  const formRef = useRef<HTMLDivElement | null>(null);
  const onKey = useCallback((e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    const inputs = Array.from(formRef.current?.querySelectorAll<HTMLInputElement>("input[data-count]") ?? []);
    const i = inputs.indexOf(e.currentTarget);
    if (i >= 0 && i + 1 < inputs.length) { e.preventDefault(); inputs[i + 1].focus(); inputs[i + 1].select(); }
    else e.currentTarget.blur();
  }, []);
  useEffect(() => {
    if (!sh) return;
    const el = formRef.current?.querySelector<HTMLInputElement>("input[data-count]");
    el?.focus();
  }, [sh?.id]);

  async function openShift() {
    setBusy(true);
    try {
      await api("shifts/open", { method: "POST", body: { opening_cash: opening || "0", branch_id: branch ? Number(branch) : null } });
      toast(t("الوردية اتفتحت", "Shift opened"), "ok");
      cur.reload(); hist.reload(); setOpening("");
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  async function closeShift() {
    if (needReason && !note.trim()) { toast(t("الفرق كبير — اكتب السبب الأول", "The variance is large — write the reason first"), "bad"); return; }
    if (needApproval && !approver.trim()) { toast(t("الفرق كبير — محتاج موافقة مدير", "The variance is large — a manager must approve"), "bad"); return; }
    if (!confirm(t("إقفال الوردية وترحيل القيود؟", "Close the shift and post the entries?"))) return;
    setBusy(true);
    try {
      const counts = lines.map((l) => ({
        method_id: l.method_id,
        amount: String(countedOf(l)),
        denominations: l.is_cash ? NOTES.filter((d) => Number(dens[d] || 0) > 0).map((d) => ({ denomination: d, qty: Number(dens[d]) })) : [],
      }));
      const r = await api<any>(`shifts/${sh.id}/close`, {
        method: "POST",
        body: { counts, note: note || null, float_next: floatNext || "0", approved_by_username: approver || null },
      });
      toast(t("الوردية اتقفلت — المسلّم للخزينة ", "Shift closed — handed to treasury ") + r.handed, "ok");
      setDens({}); setCoins(""); setOthers({}); setNote(""); setApprover(""); setFloatNext("");
      cur.reload(); hist.reload();
      window.location.href = `/print/shift/${r.shift_id}`;
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  function exportCsv() {
    const rows = [["id", "cashier", "status", "opened_at", "closed_at", "opening", "handed", "float_next"]];
    (hist.data ?? []).forEach((r: any) => rows.push([r.id, r.cashier, r.status, r.opened_at, r.closed_at ?? "", r.opening_cash, r.handed_cash, r.float_next]));
    const blob = new Blob(["\uFEFF" + rows.map((r) => r.join(",")).join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "shifts.csv"; a.click(); URL.revokeObjectURL(a.href);
  }

  if (feat.loading || cur.loading) return <Spinner />;

  if (!enabled) {
    return (
      <Page title={t("إقفال الوردية", "Close shift")} sub={t("عهدة الكاشير وتوريد النقدية", "Cashier float and cash handover")}>
        <Card title={t("الشاشة دي غير مفعّلة لنشاط المحل", "This screen is not enabled for this activity")}>
          <p className="text-sm leading-7 text-mute">
            {t("إقفال الوردية بيتفعّل من بروفايل النشاط (متجر ملابس). كلّم المسؤول عن التنصيب لو محتاجه.",
               "Shift close is turned on by the activity profile (clothing store). Ask whoever set the system up if you need it.")}
          </p>
        </Card>
      </Page>
    );
  }

  const shown = (hist.data ?? []).filter((r: any) =>
    (!filter.status || r.status === filter.status) &&
    (!filter.cashier || String(r.cashier || "").toLowerCase().includes(filter.cashier.toLowerCase())));

  return (
    <Page title={t("إقفال الوردية", "Close shift")} sub={t("عهدة الكاشير، الدرج، والتوريد للخزينة", "Cashier float, drawer and treasury handover")}
      action={<div className="flex gap-2"><Btn kind="ghost" size="sm" onClick={exportCsv}>{t("تصدير CSV", "Export CSV")}</Btn></div>}>

      {!sh && (
        <Card title={t("افتح وردية", "Open a shift")}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t("عهدة البداية", "Opening float")}>
              <Input data-count inputMode="decimal" value={opening} onChange={(e) => setOpening(e.target.value.replace(/[^0-9.]/g, ""))} onKeyDown={onKey} placeholder="0" />
            </Field>
            <Field label={t("الصندوق (الفرع)", "Register (branch)")}>
              <Select value={branch} onChange={(e) => setBranch(e.target.value)}>
                <option value="">{t("كل الفروع", "All branches")}</option>
                {(branches.data ?? []).map((b: any) => <option key={b.id} value={b.id}>{ar ? b.name : b.name_en || b.name}</option>)}
              </Select>
            </Field>
            <div className="flex items-end"><Btn className="w-full" disabled={busy} onClick={openShift}>{t("افتح الوردية", "Open shift")}</Btn></div>
          </div>
          <p className="mt-2 text-xs text-mute">{t("العهدة بتتحوّل من الخزينة للدرج بقيد (مدين 1005 / دائن 1000).", "The float moves from the treasury to the drawer with an entry (Dr 1005 / Cr 1000).")}</p>
        </Card>
      )}

      {sh && (
        <>
          <Card title={t("الوردية الحالية", "Current shift")} action={<Badge kind="accent">#{sh.id}</Badge>}>
            <div className="grid gap-2 text-sm sm:grid-cols-4">
              <div><span className="text-mute">{t("الكاشير", "Cashier")}</span><div className="font-bold">{sh.cashier}</div></div>
              <div><span className="text-mute">{t("فتح", "Opened")}</span><div className="num">{fmtDT(sh.opened_at)}</div></div>
              <div><span className="text-mute">{t("عهدة البداية", "Opening float")}</span><div className="num font-bold">{Number(sh.opening_cash).toLocaleString("en-US", { minimumFractionDigits: 2 })}</div></div>
              <div><span className="text-mute">{t("فواتير", "Invoices")}</span><div className="num font-bold">{cur.data?.invoices ?? 0}</div></div>
            </div>
          </Card>

          <div ref={formRef}>
            <Card className="mt-4" title={t("العدّ", "Counting")}>
              <Table head={[t("الطريقة", "Method"), t("المتوقع", "Expected"), t("المعدود", "Counted"), t("الفرق", "Variance")]}>
                {lines.map((l) => {
                  const v = varianceOf(l);
                  const cls = v === 0 ? "" : v < 0 ? "text-red-500 font-bold" : "text-emerald-500 font-bold";
                  return (
                    <tr key={l.method_id}>
                      <Td>{ar ? l.name_ar : l.name_en}</Td>
                      <Td className="num">{Number(l.expected).toLocaleString("en-US", { minimumFractionDigits: 2 })}</Td>
                      <Td>
                        {l.is_cash
                          ? <span className="num font-bold">{cashCounted.toLocaleString("en-US", { minimumFractionDigits: 2 })}</span>
                          : <Input data-count inputMode="decimal" className="num w-32" value={others[l.method_id] ?? l.expected}
                              onChange={(e) => setOthers({ ...others, [l.method_id]: e.target.value.replace(/[^0-9.]/g, "") })} onKeyDown={onKey} />}
                      </Td>
                      <Td className={`num ${cls}`}>{v === 0 ? "0.00" : (v > 0 ? "+" : "") + v.toLocaleString("en-US", { minimumFractionDigits: 2 })}</Td>
                    </tr>
                  );
                })}
              </Table>
            </Card>

            {cash && (
              <Card className="mt-4" title={t("فئات النقدية", "Cash denominations")}>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {NOTES.map((d) => (
                    <label key={d} className="text-sm">
                      <span className="text-mute">{d}</span>
                      <Input data-count inputMode="numeric" className="num" value={dens[d] ?? ""} placeholder="0"
                        onChange={(e) => setDens({ ...dens, [d]: e.target.value.replace(/[^0-9]/g, "") })} onKeyDown={onKey} />
                    </label>
                  ))}
                  <label className="text-sm">
                    <span className="text-mute">{t("معدن (فكة)", "Coins")}</span>
                    <Input data-count inputMode="decimal" className="num" value={coins} placeholder="0"
                      onChange={(e) => setCoins(e.target.value.replace(/[^0-9.]/g, ""))} onKeyDown={onKey} />
                  </label>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-4 text-sm">
                  <span>{t("إجمالي النقدي المعدود", "Counted cash")}: <b className="num">{cashCounted.toLocaleString("en-US", { minimumFractionDigits: 2 })}</b></span>
                  <span>{t("الفرق", "Variance")}: <b className={`num ${cashCounted - Number(cash.expected) === 0 ? "" : cashCounted - Number(cash.expected) < 0 ? "text-red-500" : "text-emerald-500"}`}>
                    {(cashCounted - Number(cash.expected)).toLocaleString("en-US", { minimumFractionDigits: 2 })}</b></span>
                </div>
              </Card>
            )}

            <Card className="mt-4" title={t("التسليم", "Handover")}>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label={t("عهدة الوردية القادمة", "Next shift float")}>
                  <Input inputMode="decimal" className="num" value={floatNext} placeholder="0"
                    onChange={(e) => setFloatNext(e.target.value.replace(/[^0-9.]/g, ""))} />
                </Field>
                <Field label={t("المسلّم للخزينة", "Handed to treasury")}>
                  <div className="num rounded-xl border border-line bg-bg px-3 py-2.5 text-sm font-bold">
                    {handed.toLocaleString("en-US", { minimumFractionDigits: 2 })}
                  </div>
                </Field>
                <Field label={needApproval ? t("موافقة مدير (مطلوبة)", "Manager approval (required)") : t("موافقة مدير (اختياري)", "Manager approval (optional)")}>
                  <Input value={approver} onChange={(e) => setApprover(e.target.value)} placeholder={t("اسم المستخدم", "username")} />
                </Field>
              </div>
              <div className="mt-3">
                <Field label={needReason ? t("سبب الفرق (مطلوب)", "Reason for the variance (required)") : t("ملاحظة", "Note")}>
                  <Input value={note} onChange={(e) => setNote(e.target.value)} />
                </Field>
              </div>
              {needReason && !needApproval && <p className="mt-2 text-xs text-amber-500">{t("الفرق أكبر من ", "Variance above ")}{cfg.reason_required_above} — {t("السبب إلزامي.", "reason is required.")}</p>}
              {needApproval && <p className="mt-2 text-xs text-red-500">{t("الفرق أكبر من ", "Variance above ")}{cfg.approve_above} — {t("موافقة مدير بصلاحية اعتماد الفروق إلزامية.", "a manager with variance-approval permission is required.")}</p>}
              <div className="mt-4 flex justify-end">
                <Btn kind="danger" disabled={busy || handed < 0} onClick={closeShift}>{t("إقفال الوردية", "Close shift")}</Btn>
              </div>
            </Card>
          </div>
        </>
      )}

      <Card className="mt-4" title={t("سجل الورديات", "Shift history")} action={
        <div className="flex gap-2">
          <Select value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })} className="w-32">
            <option value="">{t("الكل", "All")}</option>
            <option value="open">{t("مفتوحة", "open")}</option>
            <option value="closed">{t("مقفولة", "closed")}</option>
          </Select>
          <Input value={filter.cashier} onChange={(e) => setFilter({ ...filter, cashier: e.target.value })} placeholder={t("كاشير", "cashier")} className="w-36" />
        </div>
      }>
        {!shown.length ? <Empty>{t("مفيش ورديات لسه", "No shifts yet")}</Empty> : (
          <Table head={["#", t("الكاشير", "Cashier"), t("الحالة", "Status"), t("فتح", "Opened"), t("قفل", "Closed"), t("مسلّم", "Handed"), ""]}>
            {shown.map((r: any) => (
              <tr key={r.id}>
                <Td className="num">{r.id}</Td>
                <Td>{r.cashier}</Td>
                <Td>{r.status === "open" ? <Badge kind="accent">{t("مفتوحة", "open")}</Badge> : <Badge kind="ok">{t("مقفولة", "closed")}</Badge>}</Td>
                <Td className="num">{fmtDT(r.opened_at)}</Td>
                <Td className="num">{fmtDT(r.closed_at)}</Td>
                <Td className="num">{Number(r.handed_cash || 0).toLocaleString("en-US", { minimumFractionDigits: 2 })}</Td>
                <Td><Link className="text-accent underline" href={`/print/shift/${r.id}`}>{t("طباعة Z", "Print Z")}</Link></Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </Page>
  );
}
