// The phone link as a QR the settings screen shows. Generated here, on this machine, with no
// outside service: a code the phone can read without anyone typing forty characters by hand.
import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  // Same-origin proxy call: it already carries the session cookie, so the code works whatever
  // port the backend listens on.
  const reqUrl = new URL(req.url);
  const origin = reqUrl.origin;
  const port = reqUrl.searchParams.get("port") || "";
  const what = reqUrl.searchParams.get("what") || "scan";
  // One machine can hold several addresses; the card gives each its own code, so the code has to
  // be asked for by address, never assumed to be the first one.
  const wantIp = reqUrl.searchParams.get("ip") || "";
  const cookie = req.headers.get("cookie") || "";
  let url = "";
  try {
    const q = port ? "?port=" + encodeURIComponent(port) : "";
    const r = await fetch(origin + "/api/proxy/scan-bridge/info" + q, { headers: { cookie, "x-mam-client": "web" }, cache: "no-store" });
    if (r.ok) {
      const j = await r.json();
      // "scan" prefers the https page: that is the one iOS lets open a live camera. It falls
      // back to the plain http page whenever the secure door is not up.
      // Two codes, two doors: "lan" is the shop's own network (always there), "net" is the
      // internet link that gives the iPhone a live camera. "scan" keeps the old meaning: whichever
      // one is best right now.
      if (what === "ca") url = String(j.ca_url || "");
      else if (what === "lan") {
        const rows: any[] = Array.isArray(j.lan) ? j.lan : [];
        const hit = wantIp ? rows.find((r) => String(r.ip) === wantIp) : rows[0];
        const lan = String(hit?.url || j.url || "");
        // لو باب https شغال، كود الشبكة بيتعمل على الباب الآمن — ده اللي بيدي كاميرا مباشرة على آيفون.
        url = (j.https_ready && j.https_port && lan)
          ? lan.replace(/^http:\/\/([^/:]+)(:\d+)?/, "https://$1:" + j.https_port)
          : lan;
      }
      else if (what === "net") url = String(j.public_url || j.url_https || "");
      else if (what === "ts") url = String(j.ts_url || "");
      else if (what === "funnel") url = String(j.funnel_url || "");
      else url = String(j.public_url || j.url_https || j.url || "");
    }
  } catch { /* backend asleep */ }
  if (!url) return NextResponse.json({ url: "", svg: "" });
  try {
    const QR = require("qrcode");
    const svg = await QR.toString(url, { type: "svg", margin: 1, width: 220, errorCorrectionLevel: "M" });
    return NextResponse.json({ url, svg });
  } catch (e) {
    return NextResponse.json({ url, svg: "", error: String(e).slice(0, 120) });
  }
}
