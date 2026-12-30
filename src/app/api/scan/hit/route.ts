import { NextRequest, NextResponse } from "next/server";
import { API_URL, TIMEOUT_MS } from "@/lib/server";

export const dynamic = "force-dynamic";

// The phone has no login: it proves itself with the pairing token the laptop shows. This route only
// forwards that one call to the bridge, which checks the token and whether the scanner is switched on.
export async function POST(req: NextRequest) {
  let body = "";
  try { body = await req.text(); } catch { return NextResponse.json({ detail: "بدن غير مقروء" }, { status: 400 }); }
  try {
    const res = await fetch(`${API_URL}/api/v1/scan-bridge/hit`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body,
      cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    const text = await res.text();
    return new NextResponse(text, { status: res.status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ detail: "اللابتوب مش واصل" }, { status: 502 });
  }
}
