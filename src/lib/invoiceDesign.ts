"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export type InvoiceDesign = {
  logo: string; logoH: number;
  showCompany: boolean; companyName: string; headerExtra: string;
  showTitle: boolean; showNumber: boolean; showDate: boolean;
  showVip: boolean; showCustomerName: boolean; showCustomerPhone: boolean;
  showCode: boolean; showColor: boolean; showSize: boolean;
  showNotes: boolean; showPayment: boolean;
  showFooter: boolean; footerText: string; showBrand: boolean; extraText: string;
  fontScale: number;
};
export const DEFAULT_DESIGN: InvoiceDesign = {
  logo: "", logoH: 56, showCompany: true, companyName: "", headerExtra: "",
  showTitle: true, showNumber: true, showDate: true, showVip: true, showCustomerName: true, showCustomerPhone: true,
  showCode: true, showColor: true, showSize: true, showNotes: true, showPayment: true,
  showFooter: true, footerText: "", showBrand: true, extraText: "", fontScale: 1,
};
export const mergeDesign = (x: any): InvoiceDesign => ({ ...DEFAULT_DESIGN, ...(x && typeof x === "object" ? x : {}) });

let cache: InvoiceDesign | null = null;
export function setDesignCache(d: InvoiceDesign) { cache = d; }
export function useInvoiceDesign(): InvoiceDesign {
  const [d, setD] = useState<InvoiceDesign>(cache ?? DEFAULT_DESIGN);
  useEffect(() => { let on = true; api<any>("settings/invoice-design").then((r) => { cache = mergeDesign(r?.design); if (on) setD(cache); }).catch(() => {}); return () => { on = false; }; }, []);
  return d;
}
