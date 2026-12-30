// The laptop's own root certificate, handed to the phone as a file. iOS installs it once and
// from then on the https page is trusted, which is the only way Safari opens a live camera.
import { NextResponse } from "next/server";
import { API_URL, TIMEOUT_MS } from "@/lib/server";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const res = await fetch(`${API_URL}/api/v1/scan-bridge/ca`, { cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!res.ok) return NextResponse.json({ detail: "الشهادة لسه ما اتعملتش" }, { status: 404 });
    const body = await res.arrayBuffer();
    return new NextResponse(body, {
      status: 200,
      headers: {
        "Content-Type": "application/x-x509-ca-cert",
        "Content-Disposition": 'attachment; filename="mahal-ca.crt"',
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return NextResponse.json({ detail: "الشهادة لسه ما اتعملتش" }, { status: 404 });
  }
}
