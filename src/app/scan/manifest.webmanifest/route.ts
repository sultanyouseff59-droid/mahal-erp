// The home-screen app: tapping the icon opens /scan straight into the camera, with no address to
// type. start_url carries no token — the page remembers the pairing code the first time it is
// opened from the laptop's screen.
import { NextResponse } from "next/server";

export const dynamic = "force-static";

export function GET() {
  return NextResponse.json({
    name: "Mahal Scanner",
    short_name: "Mahal",
    description: "قارئ باركود محل — بيبعت القراءة للابتوب على نفس الواي فاي",
    start_url: "/scan",
    scope: "/scan",
    display: "standalone",
    orientation: "portrait",
    background_color: "#000000",
    theme_color: "#000000",
    lang: "ar",
    dir: "rtl",
    icons: [
      { src: "/scan-icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/scan-icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/scan-icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  }, { headers: { "Content-Type": "application/manifest+json", "Cache-Control": "public, max-age=300" } });
}
