"""قوايم صغيرة بيحررها المالك من الإعدادات (أسباب التسوية، إلخ).

بتتخزن في app_settings كـ JSON، فمفيش جدول جديد. القايمة الفاضية معناها «استخدم الافتراضي
اللي في الشاشة» — مش معناها إن المالك مسح كل حاجة."""
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import AppSetting, User

router = APIRouter(tags=["lists"])

ADJUST_KEY = "adjust_reasons"
MAX_ITEMS = 60
MAX_LEN = 80


def _read(db: Session, key: str) -> list[str]:
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None or not row.value:
        return []
    try:
        data = json.loads(row.value)
    except ValueError:
        return []
    return [str(x) for x in data] if isinstance(data, list) else []


def _write(db: Session, key: str, items: list[str]) -> None:
    raw = json.dumps(items, ensure_ascii=False)
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None:
        db.add(AppSetting(key=key, value=raw))
    else:
        row.value = raw
    db.commit()


def _clean(items) -> list[str]:
    if not isinstance(items, list):
        raise HTTPException(400, "items لازم تكون قايمة")
    out: list[str] = []
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        if len(text) > MAX_LEN:
            raise HTTPException(400, f"«{text[:20]}…» أطول من {MAX_LEN} حرف")
        if text not in out:
            out.append(text)
    if len(out) > MAX_ITEMS:
        raise HTTPException(400, f"الحد الأقصى {MAX_ITEMS} عنصر")
    return out


@router.get("/lists/adjust-reasons", response_model=list[str])
def adjust_reasons(db: Session = Depends(get_db), user: User = Depends(require_permission("stock.adjust"))):
    return _read(db, ADJUST_KEY)


@router.put("/lists/adjust-reasons", response_model=list[str])
def set_adjust_reasons(payload: dict, db: Session = Depends(get_db),
                       user: User = Depends(require_permission("stock.adjust"))):
    items = _clean(payload.get("items"))
    _write(db, ADJUST_KEY, items)
    return items
