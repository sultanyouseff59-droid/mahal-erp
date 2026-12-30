"use client";
/* سبب إلغاء مرتجع المورد: خانة إلزامية (أسباب جاهزة + «أخرى» بكتابة) قبل ما القيد يتعكس.
   الإلغاء بيحرّك مخزون ورصيد مورد وقيد، فالسجل لازم يقول ليه. */
import { useState } from "react";
import { Btn, Field, Input, Modal, Select } from "@/components/ui";
import { useApp } from "@/lib/ctx";

const REASONS = [
  ["wrong_qty", "كمية غلط في المرتجع"],
  ["wrong_item", "صنف أو عربية غلط"],
  ["not_returned", "البضاعة ما رجعتش فعلًا"],
  ["wrong_supplier", "المورد غلط"],
  ["other", "أخرى (اكتبها)"],
] as const;

export default function CancelReturnDialog({ open, number, busy, onClose, onConfirm }: {
  open: boolean; number: string; busy?: boolean;
  onClose: () => void; onConfirm: (reason: string) => void;
}) {
  const { t } = useApp();
  const [pick, setPick] = useState<string>("wrong_qty");
  const [text, setText] = useState("");
  const reason = pick === "other"
    ? text.trim()
    : (REASONS.find((r) => r[0] === pick)?.[1] ?? "");
  const okReason = reason.length >= 3;

  return (
    <Modal open={open} onClose={onClose} title={t(`إلغاء المرتجع ${number}`, `Cancel return ${number}`)}>
      <div className="space-y-3">
        <div className="rounded-xl border border-warn/40 bg-warn/10 px-3 py-2 text-[12.5px] font-bold text-warn">
          {t("الإلغاء بيعكس القيد ويرجّع الكمية للمخزن ويرجّع حالة العربية — والمستند بيفضل في السجل «ملغي».",
             "Cancelling reverses the entry, restores stock and the car status; the document stays as cancelled.")}
        </div>
        <Field label={t("سبب الإلغاء (إلزامي)", "Reason (required)")}>
          <Select data-cancel-reason value={pick} onChange={(e) => setPick(e.target.value)}>
            {REASONS.map(([k, ar]) => <option key={k} value={k}>{ar}</option>)}
          </Select>
        </Field>
        {pick === "other" && (
          <Field label={t("اكتب السبب", "Write the reason")}>
            <Input data-cancel-reason-text value={text} onChange={(e) => setText(e.target.value)}
              placeholder={t("مثال: المورد رفض الاستلام ورجّعنا الكمية", "e.g. supplier refused the return")} />
          </Field>
        )}
        <div className="flex justify-end gap-2">
          <Btn kind="ghost" onClick={onClose}>{t("رجوع", "Back")}</Btn>
          <Btn kind="danger" data-cancel-confirm disabled={!okReason || busy} onClick={() => onConfirm(reason)}>
            {t("أكّد الإلغاء", "Confirm cancel")}
          </Btn>
        </div>
      </div>
    </Modal>
  );
}
