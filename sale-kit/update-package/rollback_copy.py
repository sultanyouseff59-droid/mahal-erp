# -*- coding: utf-8 -*-
"""الرجوع لنسخة قبل التحديث: يرجّع مجلدات web و backend اللي التحديث سابها جانبًا.

التحديث بينقل القديم جانبًا باسم web.old-<التاريخ> و backend.old-<التاريخ> (أو web.pre-<التاريخ>
لو الفولدر كان مقفول وقت التحديث فاتنسخ بدل ما يتنقل). السكربت ده بيدوّر على أحدث نسخة
محفوظة لكل واحد، وبيرجّعها مكانها. المجلد الحالي بيتنقل جانبًا باسم web.rollback-<التاريخ>
عشان يفضل موجود لو احتاجه حد.

مفيش أي لمس لبيانات البرنامج: القاعدة والنسخ الاحتياطية و .env بره الفولدرين دول خالص.

الاستخدام:
  python rollback_copy.py --app <فولدر البرنامج> [--dry-run]
الخرج: سطر أخير SUMMARY restored=... skipped=...
كود الخروج: 0 = رجع (أو مفيش حاجة ترجع)، 2 = فشل نقل
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time

ROLES = ("web", "backend")
OLD_PREFIXES = {"web": ("web.old-", "web.pre-"), "backend": ("backend.old-", "backend.pre-")}


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def say(msg: str) -> None:
    try:
        print(msg, flush=True)
    except (UnicodeEncodeError, UnicodeError):
        print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def newest_backup(resources: str, role: str) -> str | None:
    """أحدث مجلد محفوظ للدور ده (بالتاريخ في الاسم، ولو مفيش بالتاريخ في الملفات)."""
    found = []
    try:
        entries = os.listdir(resources)
    except OSError:
        return None
    for name in entries:
        if name.endswith(".rolled"):     # نسخة اترجع لورا خلاص: مش مرشح تاني
            continue
        for prefix in OLD_PREFIXES[role]:
            if name.startswith(prefix):
                full = os.path.join(resources, name)
                if os.path.isdir(full):
                    # الترتيب بالطابع الزمني اللي بعد البادئة (20261224-090000) — مش بآخر جزء منه،
                    # وإلا كان بيقارن الساعات بس ويرجّع أقدم نسخة.
                    found.append((name[len(prefix):], full))
                break
    if not found:
        return None
    found.sort(key=lambda item: (item[0], os.path.getmtime(item[1])))
    return found[-1][1]


def move(src: str, dst: str) -> None:
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.move(src, dst)


def main() -> int:
    _utf8()
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True, help="فولدر البرنامج (اللي فيه resources)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    resources = os.path.join(args.app, "resources")
    if not os.path.isdir(resources):
        say("FAIL: مفيش فولدر resources جوه " + args.app)
        return 2
    stamp = time.strftime("%Y%m%d-%H%M%S")
    restored, skipped, failed = [], [], []
    for role in ROLES:
        backup = newest_backup(resources, role)
        current = os.path.join(resources, role)
        if not backup:
            skipped.append(role)
            say(f"skip {role}: مفيش نسخة محفوظة ({', '.join(OLD_PREFIXES[role])}*)")
            continue
        say(f"restore {role}: {os.path.basename(backup)} -> {role}")
        if args.dry_run:
            restored.append(role)
            continue
        try:
            if os.path.isdir(current):
                move(current, os.path.join(resources, f"{role}.rollback-{stamp}"))
            move(backup, current)
            restored.append(role)
            # النسخ الأقدم بتتحوّل لـ.rolled: تشغيل السكربت تاني ما ينزّلش المستخدم تحديثين لورا.
            for name in os.listdir(resources):
                for prefix in OLD_PREFIXES[role]:
                    if name.startswith(prefix) and os.path.isdir(os.path.join(resources, name)):
                        try:
                            os.rename(os.path.join(resources, name), os.path.join(resources, name + ".rolled"))
                        except OSError:
                            pass
                        break
        except OSError as exc:
            failed.append(f"{role}: {exc}")
            say(f"FAIL {role}: {exc}")
    say("")
    if failed:
        say("SUMMARY restored=" + (",".join(restored) or "-") + " failed=" + "; ".join(failed))
        return 2
    say("SUMMARY restored=" + (",".join(restored) or "-") + " skipped=" + (",".join(skipped) or "-"))
    if not restored:
        say("مفيش حاجة اترجعت — يمكن التحديث ما سابش نسخة قديمة على الجهاز ده.")
        return 0
    say("اترجعت النسخة القديمة. بياناتك ما اتلمستش. افتح البرنامج وجرّب.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
