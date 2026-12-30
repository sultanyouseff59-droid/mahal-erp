import type { Metadata } from "next";
import { cookies } from "next/headers";
import "./globals.css";
import localFont from "next/font/local";
// IBM Plex Sans Arabic, shipped inside the app (woff2, arabic subset) so it works with no internet.
// 800/900 point at the bold file: the screens use font-black a lot and a synthesised heavy weight
// looks wrong in Arabic. Every weight here is a real file.
const ui = localFont({
  src: [
    { path: "./fonts/plex-200.woff2", weight: "200", style: "normal" },
    { path: "./fonts/plex-300.woff2", weight: "300", style: "normal" },
    { path: "./fonts/plex-400.woff2", weight: "400", style: "normal" },
    { path: "./fonts/plex-500.woff2", weight: "500", style: "normal" },
    { path: "./fonts/plex-600.woff2", weight: "600", style: "normal" },
    { path: "./fonts/plex-700.woff2", weight: "700", style: "normal" },
    { path: "./fonts/plex-700.woff2", weight: "800", style: "normal" },
    { path: "./fonts/plex-700.woff2", weight: "900", style: "normal" },
  ],
  display: "swap", variable: "--font-ui",
});
import { AppProvider } from "@/lib/ctx";
import { ActionErrorBanner, Toasts } from "@/components/ui";
import ReadErrorBanner from "@/components/ReadErrorBanner";
import { SESSION_COOKIE } from "@/lib/server";
import { THEME_BOOT } from "@/lib/theme";
import QuitBackup from "@/components/QuitBackup";
import BackupBanner from "@/components/BackupBanner";

export const metadata: Metadata = { title: "Mahal", icons: { icon: "data:," } };
export const dynamic = "force-dynamic";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const authed = Boolean(cookies().get(SESSION_COOKIE)?.value);
  const lang = cookies().get("mam_lang")?.value === "en" ? "en" : "ar";
  return (
    <html lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>
      <head><script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} /></head>
      <body className={`min-h-screen ${ui.variable}`}><AppProvider authed={authed}><QuitBackup />{authed ? <BackupBanner /> : null}{children}<Toasts /><ActionErrorBanner /><ReadErrorBanner /></AppProvider></body>
    </html>
  );
}
