# -*- coding: utf-8 -*-
"""نسخ ملفات التحديث مع صبر على الملفات المقفولة (أنتي فيرس / عملية لسه ماسكة الملف).

الخطوة [5/6] كانت بتنسخ بـCopy-Item، وأول ملف مقفول كان بيوقّف التحديث كله ويرجّعه لورا.
هنا كل ملف بيتحاول كذا مرة، ولو فضل مقفول بنكتب النسخة الجديدة جنبه باسم <الملف>.mahalnew
وبنسجّلها، والشل بيبدّلها أول ما البرنامج يفتح (main-win.js → applyPendingFiles).

مفيش أي كتابة في فولدر البيانات. الملف ده بيتعامل مع ملفات البرنامج بس.

الاستخدام:
  python files_copy.py --src <مجلد> --dst <مجلد> [--pending <ملف>] [--label web]
الخرج: سطر أخير SUMMARY ok=N pending=N failed=N
كود الخروج: 0 = النسخ كمل (حتى لو فيه ملفات متأجلة)، 2 = فيه ملفات فشلت فعلاً
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

RETRIES = 6
BACKOFF = (0.15, 0.3, 0.6, 1.2, 2.0, 3.0)
PENDING_SUFFIX = ".mahalnew"


def _utf8_streams() -> None:
    """ويندوز بيشغّل بايثون على كود بيج مش UTF-8، وطباعة أي حرف عربي بتوقع
    UnicodeEncodeError في نص النسخ. بنحوّل المخارج لـUTF-8 مرة واحدة في الأول."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def say(msg: str) -> None:
    """Never raises: if the console still cannot take the text, it prints an ASCII-safe line."""
    try:
        print(msg, flush=True)
    except (UnicodeEncodeError, UnicodeError):
        try:
            print(msg.encode("ascii", "replace").decode("ascii"), flush=True)
        except Exception:
            pass


def _try_replace(src: str, dst: str) -> None:
    tmp = dst + PENDING_SUFFIX
    if os.path.exists(tmp):
        try:
            os.remove(tmp)
        except OSError:
            pass
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def copy_file(src: str, dst: str) -> str:
    last = None
    for i in range(RETRIES):
        try:
            os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
            _try_replace(src, dst)
            return "ok"
        except OSError as e:
            last = e
            time.sleep(BACKOFF[min(i, len(BACKOFF) - 1)])
    try:
        tmp = dst + PENDING_SUFFIX
        if os.path.exists(tmp):
            os.remove(tmp)
        shutil.copyfile(src, tmp)
        say("   locked: %s -> new copy saved next to it" % os.path.basename(dst))
        return "pending"
    except OSError as e:
        say("   failed: %s (%s | last error: %s)" % (os.path.basename(dst), e, last))
        return "failed"


def copy_tree(src: str, dst: str, pending: list):
    ok = pend = 0
    failed = []
    for base, _dirs, files in os.walk(src):
        rel = os.path.relpath(base, src)
        out = dst if rel == "." else os.path.join(dst, rel)
        try:
            os.makedirs(out, exist_ok=True)
        except OSError as e:
            failed.append((out, str(e)))
            continue
        for name in sorted(files):
            s = os.path.join(base, name)
            d = os.path.join(out, name)
            r = copy_file(s, d)
            if r == "ok":
                ok += 1
            elif r == "pending":
                pend += 1
                pending.append({"dst": d, "new": d + PENDING_SUFFIX})
            else:
                failed.append((d, "locked"))
    return ok, pend, failed


def main() -> int:
    _utf8_streams()
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--pending", default="")
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    if not os.path.isdir(args.src):
        say("source folder not found: " + args.src)
        say("SUMMARY ok=0 pending=0 failed=1")
        return 2

    label = ("[" + args.label + "] ") if args.label else ""
    say("%scopying to %s" % (label, args.dst))
    pending = []
    ok, pend, failed = copy_tree(args.src, args.dst, pending)

    if pending and args.pending:
        old = []
        try:
            with open(args.pending, encoding="utf-8") as f:
                old = json.load(f)
            if not isinstance(old, list):
                old = []
        except Exception:
            old = []
        seen = {p.get("dst") for p in old}
        merged = old + [p for p in pending if p.get("dst") not in seen]
        try:
            with open(args.pending, "w", encoding="utf-8") as f:
                json.dump(merged, f, ensure_ascii=False, indent=1)
        except OSError as e:
            say("   warning: cannot write the pending list (%s)" % e)

    say("%sdone: %d copied, %d deferred to next launch, %d failed" % (label, ok, pend, len(failed)))
    say("SUMMARY ok=%d pending=%d failed=%d" % (ok, pend, len(failed)))
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())
