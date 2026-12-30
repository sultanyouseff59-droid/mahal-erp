#!/usr/bin/env python3
"""يبني أرشيف سورس نضيف من الشجرة الحالية.

بياخد الأجزاء اللي بيتبني منها البرنامج بس (الفرونت، الباك إند، الشل، سكربتات البناء)
وبيسيب كل اللي مش سورس: node_modules، .next، dist، __pycache__، venv، أي قاعدة بيانات،
أي لوجات. رقم النسخة بيتقرأ من `src/lib/build.ts` — مش بيتكتب بإيد.

الاستخدام:
    python3 scripts/make-source-archive.py [--out /tmp] [--no-zip]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# الأجزاء اللي بتتوزّع كسورس
PARTS = [
    "src",
    "backend",
    "public",
    "desktop-shell",
    "sale-kit",
    "clean-kit",
    "update-package",
    "scripts",
]
# ملفات الإعداد في الجذر
ROOT_FILES = [
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "next.config.mjs",
    "next-env.d.ts",
    "tailwind.config.ts",
    "postcss.config.js",
    "MANIFEST.txt",
]
SKIP_DIRS = {
    "node_modules",
    ".next",
    "dist",
    "out",
    "build",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "venv",
    ".venv",
    "env",
    "backups",
    "backup",
    ".git",
    ".turbo",
    "coverage",
}
SKIP_SUFFIX = {
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".pyc",
    ".pyo",
    ".log",
    ".zip",
    ".7z",
    ".exe",
    ".dll",
    ".pyd",
}
SKIP_NAMES = {"tsconfig.tsbuildinfo", ".DS_Store", "Thumbs.db"}


def version() -> str:
    txt = (REPO / "src" / "lib" / "build.ts").read_text(encoding="utf-8")
    m = re.search(r'BUILD\s*=\s*"([^"]+)"', txt)
    if not m:
        raise SystemExit("مش لاقي رقم النسخة في src/lib/build.ts")
    return m.group(1)


def keep(p: Path) -> bool:
    if p.name in SKIP_NAMES:
        return False
    if p.suffix.lower() in SKIP_SUFFIX:
        return False
    return True


def collect() -> list[tuple[Path, str]]:
    """(المسار على الديسك، المسار جوه الأرشيف)"""
    items: list[tuple[Path, str]] = []
    for part in PARTS:
        base = REPO / part
        if not base.exists():
            continue
        if not base.is_dir():
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            if any(d in SKIP_DIRS for d in Path(root).relative_to(REPO).parts):
                continue
            for name in files:
                f = Path(root) / name
                if keep(f):
                    items.append((f, str(f.relative_to(REPO))))
    for name in ROOT_FILES:
        f = REPO / name
        if f.exists() and keep(f):
            items.append((f, name))
    return items


README = """# سورس محل Showroom — {ver}

ده أرشيف السورس الكامل للشجرة اللي طلع منها الإصدار **{ver}**.

## اللي جواه
- `src/` — الفرونت إند (Next.js App Router، TypeScript).
- `backend/` — الباك إند (FastAPI + SQLAlchemy + Alembic).
- `desktop-shell/` — شل الإلكترون (main.js / main-win.js، نوافذ البرنامج).
- `sale-kit/` — سكربتات البناء والتغليف (`pack_release.py`، `pack-check.sh`، `release-gate.js`، `verify-package.sh`، `build-update.sh`).
- `update-package/` — سكربت الأبديت اللي بيشتغل على جهاز العميل (`update.py`).
- `clean-kit/` — ملفات تجهيز الجهاز الجديد.
- `public/` — الصور والخطوط والأيقونات.
- `scripts/` — أدوات مساعدة (`verify-build.mjs`، `make-source-archive.py`).

## اللي مش جواه (بشكل مقصود)
`node_modules`، `.next`، `dist`، `__pycache__`، أي `venv`، أي قاعدة بيانات (`.db`)،
أي لوجات أو أرشيفات. مفيش أي بيانات عملاء ولا أي بيانات شغل.

## إزاي تبني منه
```
npm ci                     # أو npm install
npx tsc --noEmit           # لازم يعدي من غير أخطاء
npx next build             # بيطلع .next/standalone
python3 sale-kit/pack_release.py {ver}   # بيطلع الأبديت + نسخة المعرض النضيفة
```

## رقم النسخة
مصدر واحد بس: `src/lib/build.ts` (والنسخة اللي الباك إند بيقراها في `backend/app/__init__.py`).
الرقم في عنوان الملف ده اتكتب آلي من `src/lib/build.ts` وقت بناء الأرشيف.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp")
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()

    ver = version()
    items = collect()
    total = sum(f.stat().st_size for f, _ in items)

    stem = f"Mahal-Showroom-SOURCE-{ver}"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    zp = out / f"{stem}.zip"

    if not args.no_zip:
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.writestr(f"{stem}/SOURCE-README.md", README.format(ver=ver))
            for f, rel in sorted(items, key=lambda x: x[1]):
                z.write(f, f"{stem}/{rel}")

    print(f"VERSION={ver}")
    print(f"FILES={len(items)}")
    print(f"RAW_BYTES={total}")
    if not args.no_zip:
        size = zp.stat().st_size
        h = hashlib.sha256(zp.read_bytes()).hexdigest()
        print(f"ZIP={zp}")
        print(f"ZIP_BYTES={size}")
        print(f"ZIP_MB={size / (1024 * 1024):.2f}")
        print(f"SHA256={h}")


if __name__ == "__main__":
    main()
