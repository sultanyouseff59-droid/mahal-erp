import { NextResponse } from "next/server";
import { API_URL, TIMEOUT_MS } from "@/lib/server";

export const dynamic = "force-dynamic";
const H = { "Cache-Control": "no-store" };

/** نشاط البرنامج والأنشطة المعتمدة — بتقراها شاشة الدخول قبل أي جلسة. */
export async function GET() {
  try {
    const res = await fetch(`${API_URL}/api/v1/auth/activity`, { cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS) });
    const data = await res.json().catch(() => null);
    if (!res.ok) return NextResponse.json({ current: "", build: "", options: [] }, { status: 200, headers: H });
    return NextResponse.json(data, { headers: H });
  } catch {
    return NextResponse.json({ current: "", build: "", options: [] }, { status: 200, headers: H });
  }
}
