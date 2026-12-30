"""أوامر سطر الأوامر: التهيئة الأولية (seed) بعد التركيب."""
import sys

from app.core.database import SessionLocal, engine
from app.services.seed import run_seed


def _ensure_schema() -> None:
    """قاعدة نضيفة: بنعمل الجداول الأول قبل أي قراية.

    من غير كده `python -m app.cli seed` كان بيفشل (no such table: permissions) لو اتشغل
    قبل ما السيرفر يشتغل مرة واحدة — والتركيب القياسي بيشغّل seed قبل السيرفر.
    """
    import app.models  # noqa: F401  (بيلفّ كل الموديلات على الـmetadata)
    from app.models.base import Base
    Base.metadata.create_all(engine)


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] != "seed":
        print("usage: python -m app.cli seed")
        raise SystemExit(1)
    _ensure_schema()
    with SessionLocal() as db:
        run_seed(db)
        # نوع النشاط بيتسجل من غير ما البروفايل يتطبق، فالشركة كانت تفضل بـ٣٠ حساب
        # وحسابات التقسيط (١٢١٠/١٢١٥) ناقصة والتقسيط يرجع 500. بنطبّق البروفايل هنا.
        try:
            from app.models import AppSetting
            from sqlalchemy import select as _select
            from app.services.industry import TYPE_KEY, _module_accounts, _apply_profile
            row = db.scalar(_select(AppSetting).where(AppSetting.key == TYPE_KEY))
            key = (row.value or "").strip() if row is not None else ""
            if key and key != "general":
                from app.services.modules import set_enabled
                set_enabled(db, key, True, None)     # النشاط مفعّل من أول تركيب، مش محتاج ضغطة
                _module_accounts(db, key)
                _apply_profile(db, key, None)
                db.commit()
                print(f"Applied the {key} profile accounts.")
        except Exception as exc:  # التهيئة ما تفشلش عشان خطوة اختيارية
            print(f"profile apply skipped: {exc}")
    print("Seed complete.")


if __name__ == "__main__":
    main()
