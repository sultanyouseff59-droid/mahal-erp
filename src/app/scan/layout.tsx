// The phone page as an app on the home screen. iOS only opens a web page full screen — no Safari
// bars, straight into the scanner — when the page declares itself a web app and the user adds it
// to the home screen. Everything here is for that one purpose.
import type { Metadata, Viewport } from "next";

export const metadata: Metadata = {
  title: "Mahal Scanner",
  applicationName: "Mahal",
  manifest: "/scan/manifest.webmanifest",
  appleWebApp: { capable: true, statusBarStyle: "black-translucent", title: "Mahal" },
  icons: { icon: "/scan-icon-192.png", apple: "/scan-icon-180.png" },
  other: { "mobile-web-app-capable": "yes" },
};

export const viewport: Viewport = {
  themeColor: "#000000",
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
  userScalable: false,
  viewportFit: "cover",
};

export default function ScanLayout({ children }: { children: React.ReactNode }) {
  return children;
}
