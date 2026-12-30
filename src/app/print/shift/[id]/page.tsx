"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";
import { ShiftReport } from "@/components/ShiftReport";
import { PrintBar } from "@/components/InvoiceSheet";

export default function PrintShift() {
  const { id } = useParams<{ id: string }>();
  const { t } = useApp();
  const d = useAsync<any>(() => api(`shifts/${id}`), [id]);
  const co = useAsync<any>(() => api("organization/company").catch(() => null), []);
  const [size, setSize] = useState<"80" | "a4">("80");
  if (!d.data) return <div className="p-8 text-center">...</div>;
  return (
    <div data-paper style={{ background: "#fff", minHeight: "100vh" }}>
      <div className="noprint mx-auto mt-4 flex max-w-[780px] gap-2" dir="rtl">
        <button onClick={() => setSize("80")} className={`rounded-xl px-4 py-2 text-sm font-bold ${size === "80" ? "bg-black text-white" : "border border-black bg-white text-black"}`}>
          {t("رول 80 مم", "80mm roll")}
        </button>
        <button onClick={() => setSize("a4")} className={`rounded-xl px-4 py-2 text-sm font-bold ${size === "a4" ? "bg-black text-white" : "border border-black bg-white text-black"}`}>
          {t("ورقة A4", "A4 sheet")}
        </button>
      </div>
      <ShiftReport d={d.data} shop={co.data?.name_ar || co.data?.name} size={size} />
      <PrintBar name={`Z-${id}`} />
    </div>
  );
}
