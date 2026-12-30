# سورس محل Showroom — v10.14.52-r400

ده أرشيف السورس الكامل للشجرة اللي طلع منها الإصدار **v10.14.52-r400**.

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
python3 sale-kit/pack_release.py v10.14.52-r400   # بيطلع الأبديت + نسخة المعرض النضيفة
```

## رقم النسخة
مصدر واحد بس: `src/lib/build.ts` (والنسخة اللي الباك إند بيقراها في `backend/app/__init__.py`).
الرقم في عنوان الملف ده اتكتب آلي من `src/lib/build.ts` وقت بناء الأرشيف.
