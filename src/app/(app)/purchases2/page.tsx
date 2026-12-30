"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

/** The cashier-style purchases screen was removed at the owner's request.
 *  Anything still pointing here lands on the normal purchases screen. */
export default function Removed() {
  const router = useRouter();
  useEffect(() => { router.replace("/purchases"); }, [router]);
  return <div className="p-10 text-center text-mute">...</div>;
}
