import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE } from "@/lib/server";

/** Rewrite instead of redirect: Next turns an absolute 127.0.0.1 redirect into localhost, which would split the session cookie between two hosts. */
const to = (req: NextRequest, path: string) => {
  const u = req.nextUrl.clone();
  u.pathname = path;
  // The phone reaches this server through an https tunnel while the server itself is plain http on
  // 127.0.0.1. A rewrite carrying https makes Next proxy to itself over TLS and fail (EPROTO, 500).
  // The internal target is always http; the browser keeps the public https address it typed.
  u.protocol = "http:";
  return NextResponse.rewrite(u);
};

/* The phone scanner page is opened on a phone that has no session; it proves itself with the pairing
   token instead, and only ever posts a barcode. Everything else still needs a signed-in desktop. */
// The scanner page and everything the phone needs to keep it on the home screen: the manifest and
// its icons are fetched by a phone that has no session, and a rewrite to /login would break the
// install (the icon would open the app's login instead of the camera).
const OPEN = new Set(["/login", "/scan", "/scan/manifest.webmanifest", "/scan-icon-192.png",
  "/scan-icon-512.png", "/scan-icon-180.png", "/manifest.webmanifest"]);

export function middleware(req: NextRequest) {
  const has = Boolean(req.cookies.get(SESSION_COOKIE)?.value);
  const p = req.nextUrl.pathname;
  // صفحة العربية العامة (/c/<code>) هي هدف الـQR اللي على الملصق: أي موبايل بيفتحها من غير حساب،
  // وقراءة فقط. أي مسار تاني بيفضل محتاج جلسة زي ما هو.
  const openCar = p === "/c" || p.startsWith("/c/");
  if (!has && !OPEN.has(p) && !openCar) return to(req, "/login");
  if (has && p === "/login") return to(req, "/");
  return NextResponse.next();
}
/* الملفات الثابتة اللي شاشة الدخول محتاجاها قبل أي جلسة: صور الخلفية والخطوط والأيقونات.
   من غير كده الطلب بيتحوّل لصفحة /login فالصورة والخط مبيوصلوش والشاشة تطلع فاضية. */
export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|brand|bg|fonts|icons|icons3d|i26|sounds).*)"],
};
