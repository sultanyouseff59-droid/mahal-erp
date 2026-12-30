#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص أنماط Copy-Item الخطرة في سكربتات PowerShell.

القاعدة 1: Copy-Item بمصدر فيه wildcard (\* أو *) لازم الوجهة تكون فولدر موجود
           (New-Item -ItemType Directory -Force -Path $dest) قبل السطر — غير كده
           PowerShell بينسخ أول عنصر كملف باسم الفولدر ويرمي
           "Container cannot be copied onto existing leaf item".
القاعدة 2: Copy-Item -Recurse لفولدر كامل لازم -LiteralPath على المصدر والوجهة
           (المسارات العربية و[] بتكسر -Path).
الاستخدام: ps1-lint.py FILE.ps1 [FILE.ps1 ...]
"""
import re
import sys

WILDCARD = re.compile(r"(\\\*|/\*|'\*'|\"\*\")")
DEST_VAR = re.compile(r"-Destination\s+\$(\w+)")
DEST_JOIN = re.compile(r"-Destination\s+\(\s*Join-Path")
NEWITEM_VAR = re.compile(r"New-Item\b[^\n]*-Path\s+\$(\w+)")


def scan(path):
    problems = []
    with open(path, encoding="utf-8-sig") as fh:
        lines = fh.read().splitlines()
    created = set()
    for no, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for m in NEWITEM_VAR.finditer(line):
            created.add(m.group(1))
        if "Copy-Item" not in line:
            continue
        is_wild = bool(WILDCARD.search(line))
        if is_wild:
            dv = DEST_VAR.search(line)
            if dv:
                if dv.group(1) not in created:
                    problems.append(
                        (no, "wildcard-copy-no-mkdir",
                         f"نسخ محتويات لـ ${dv.group(1)} من غير New-Item قبلها"))
            elif DEST_JOIN.search(line):
                problems.append(
                    (no, "wildcard-copy-no-mkdir",
                     "نسخ محتويات لوجهة (Join-Path …) من غير فولدر متأكد إنه موجود"))
        if is_wild:
            continue  # wildcard لازم -Path، مش -LiteralPath
        if "-LiteralPath" not in line:
            if "-Recurse" in line:
                problems.append((no, "recurse-no-literalpath",
                                 "نسخ فولدر بـ-Recurse من غير -LiteralPath"))
            else:
                problems.append((no, "copy-no-literalpath",
                                 "نسخ من غير -LiteralPath (المسارات العربية بتكسر -Path)"))
    return problems


def main(argv):
    if len(argv) < 2:
        print("usage: ps1-lint.py FILE.ps1 ...", file=sys.stderr)
        return 2
    bad = 0
    for path in argv[1:]:
        problems = scan(path)
        for no, code, why in problems:
            print(f"FAIL {code}: {path}:{no} — {why}")
            bad = 1
    if bad:
        print("PS1-LINT FAILED — مفيش رفع")
        return 1
    print(f"PS1-LINT PASS files={len(argv) - 1}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
