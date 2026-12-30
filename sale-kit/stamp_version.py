"""مصدر واحد لرقم النسخة: بيكتب الرقم في src/lib/build.ts قبل البناء.

الشريط الجانبي وصفحة التشخيص بيقروا الرقم من الملف ده، وscripts/verify-build.mjs بيتأكد إن
البيلد فيه نفس الرقم. عشان كده الترتيب الصح: ختم الرقم → next build → pack_release.

الاستخدام: python sale-kit/stamp_version.py v10.12.53-r226b
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUILD_TS = REPO / "src" / "lib" / "build.ts"


def stamp(version: str) -> str:
    """يكتب الرقم في build.ts ويرجّع الرقم اللي اتكتب (بعد التحقق من شكله)."""
    version = (version or "").strip()
    if not re.fullmatch(r"v\d+\.\d+\.\d+-r\d+[a-z]?", version):
        raise SystemExit(f"رقم نسخة غير صالح: {version!r} — الشكل الصح v10.12.53-r226b")
    text = BUILD_TS.read_text(encoding="utf-8")
    new, n = re.subn(r'BUILD\s*=\s*"[^"]*"', f'BUILD = "{version}"', text)
    if n == 0:
        new = f'export const BUILD = "{version}";\n'
    if new != text:
        BUILD_TS.write_text(new, encoding="utf-8")
    return version


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("الاستخدام: python sale-kit/stamp_version.py v10.12.53-r226b")
    print("build.ts -> " + stamp(sys.argv[1]))
