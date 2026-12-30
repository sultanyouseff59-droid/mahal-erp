import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, sameOriginClient } from "@/lib/server";
export const dynamic = "force-dynamic";
export async function POST(req: NextRequest) {
  // الخروج لازم ينجح دايمًا: كان بيرجع 403 لو الـorigin مش مطابق (بيحصل في نسخة البرنامج
  // على 127.0.0.1)، والكوكي مابيتشالش، والميدلوير بيرجّع المستخدم للرئيسية — يعني «مش عارف يطلع».
  // مسح كوكي الجلسة مش عملية خطرة، فمفيش سبب نرفضها.
  void sameOriginClient;
  const out = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
  out.cookies.set(SESSION_COOKIE, "", { path: "/", maxAge: 0, httpOnly: true, sameSite: "lax" });
  out.cookies.delete(SESSION_COOKIE);
  return out;
}
