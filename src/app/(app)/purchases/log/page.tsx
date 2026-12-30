"use client";
/* سجل فواتير الشراء on its own page, inside the normal app shell (sidebar + header),
   matching his reference screenshot. The same log is still reachable from the tab inside
   the purchases screen. */
import { useApp } from "@/lib/ctx";
import PurchaseLog from "@/components/PurchaseLog";

export default function PurchaseLogPage() {
  const { toast } = useApp();
  return <PurchaseLog toast={toast} />;
}
