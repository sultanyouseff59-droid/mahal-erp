"""Label templates, the print log and barcode assignment for the barcode-printing section.

Nothing here touches stock, money or the ledger. Templates and the print log are small JSON
settings rows (app_settings), so the owner's database schema does not change. Barcode assignment
only fills a variant's empty barcode with its own in-store EAN-13 (200-series), the same number the
products screen already generates, and never overwrites a barcode that is already there.
"""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import AppSetting, ProductVariant, Supplier, User
from app.services.audit import log_audit
from app.services.barcode import internal_barcode

router = APIRouter(tags=["labels"])

class Sup(BaseModel):
    id: int
    name: str


TPL_KEY = "label_templates"
LOG_KEY = "label_print_log"
LOG_MAX = 500


class Tpl(BaseModel):
    """One label design. `layout` picks the arrangement; the flags say what goes on the label."""
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    layout: str = Field(default="classic", max_length=20)   # classic | price | barcode | two | stack
    w: str = "40"
    h: str = "25"
    fs: str = "9"
    align: str = "center"
    shop: bool = True
    name_on: bool = True
    brand: bool = False
    variant: bool = True
    price: bool = True
    digits: bool = True
    code: bool = False
    currency: str = ""


class TplIn(BaseModel):
    templates: list[Tpl]


DEFAULT_TEMPLATES = [
    {"id": "classic", "name": "كلاسيك", "layout": "classic", "w": "40", "h": "25", "fs": "8", "align": "center",
     "shop": True, "name_on": True, "brand": False, "variant": True, "price": True, "digits": True, "code": False, "currency": ""},
    {"id": "price", "name": "السعر كبير", "layout": "price", "w": "40", "h": "25", "fs": "8", "align": "center",
     "shop": False, "name_on": True, "brand": False, "variant": True, "price": True, "digits": True, "code": False, "currency": ""},
    {"id": "barcode", "name": "باركود أول", "layout": "barcode", "w": "40", "h": "25", "fs": "7", "align": "center",
     "shop": False, "name_on": True, "brand": False, "variant": True, "price": True, "digits": True, "code": False, "currency": ""},
    {"id": "two", "name": "سطرين", "layout": "two", "w": "40", "h": "25", "fs": "8", "align": "start",
     "shop": True, "name_on": True, "brand": False, "variant": True, "price": True, "digits": True, "code": False, "currency": ""},
    {"id": "stack", "name": "مركّز", "layout": "stack", "w": "40", "h": "25", "fs": "9", "align": "center",
     "shop": True, "name_on": True, "brand": True, "variant": True, "price": True, "digits": True, "code": False, "currency": ""},
]


def _get_json(db: Session, key: str):
    row = db.get(AppSetting, key)
    if row is None or not row.value:
        return None
    try:
        return json.loads(row.value)
    except Exception:
        return None


def _put_json(db: Session, key: str, value) -> None:
    text = json.dumps(value, ensure_ascii=False)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=text))
    else:
        row.value = text


@router.get("/labels/templates", response_model=list[Tpl])
def list_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    saved = _get_json(db, TPL_KEY)
    if isinstance(saved, list) and saved:
        out = []
        for t in saved:
            try:
                out.append(Tpl(**t))
            except Exception:
                continue
        if out:
            return out
    return [Tpl(**t) for t in DEFAULT_TEMPLATES]


@router.put("/labels/templates", response_model=list[Tpl])
def save_templates(body: TplIn, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("products.update"))):
    if not body.templates:
        raise HTTPException(422, "At least one design is needed")
    ids = [t.id for t in body.templates]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Two designs have the same id")
    _put_json(db, TPL_KEY, [t.model_dump() for t in body.templates])
    log_audit(db, user=user, action="update", entity="label_templates",
              after={"names": [t.name for t in body.templates]})
    db.commit()
    return body.templates


class LogItem(BaseModel):
    variant_id: int
    sku: str = ""
    label: str = ""
    count: int = 1


class LogIn(BaseModel):
    items: list[LogItem]
    template: str = ""


@router.get("/labels/print-log")
def get_log(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    saved = _get_json(db, LOG_KEY)
    entries = saved if isinstance(saved, list) else []
    printed = sorted({int(it["variant_id"]) for e in entries for it in (e.get("items") or [])
                      if isinstance(it, dict) and it.get("variant_id")})
    return {"entries": entries, "printed_variant_ids": printed}


@router.post("/labels/print-log")
def add_log(body: LogIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """One row per print run: who printed, when, which variants and how many labels each."""
    items = [i.model_dump() for i in body.items if i.count > 0]
    if not items:
        raise HTTPException(422, "Nothing to record")
    saved = _get_json(db, LOG_KEY)
    entries = saved if isinstance(saved, list) else []
    entries.append({"at": datetime.utcnow().isoformat(timespec="seconds"),
                    "by": user.full_name or user.username,
                    "template": body.template,
                    "count": sum(i["count"] for i in items),
                    "items": items})
    _put_json(db, LOG_KEY, entries[-LOG_MAX:])
    db.commit()
    return {"ok": True, "count": sum(i["count"] for i in items)}


class AssignIn(BaseModel):
    variant_ids: list[int]


@router.get("/labels/suppliers", response_model=list[Sup])
def suppliers(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """الموردين اللي بيتختار منهم في شاشة الباركود (فلتر الموردين)."""
    rows = db.scalars(select(Supplier).where(Supplier.is_active.is_(True)).order_by(Supplier.name)).all()
    return [Sup(id=r.id, name=r.name) for r in rows]


@router.post("/labels/assign-barcodes")
def assign_barcodes(body: AssignIn, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("products.update"))):
    """Fill the barcode of variants that have none with their own 200-series EAN-13.
    A variant that already has a barcode keeps it."""
    out = []
    for vid in body.variant_ids[:500]:
        v = db.get(ProductVariant, vid)
        if v is None:
            continue
        if not v.barcode:
            v.barcode = internal_barcode(v.id)
            out.append({"variant_id": v.id, "sku": v.sku, "barcode": v.barcode})
    if out:
        log_audit(db, user=user, action="update", entity="product_variants",
                  after={"barcodes_generated": len(out)})
    db.commit()
    return {"updated": out}


@router.get("/labels/missing-barcodes")
def missing_barcodes(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(ProductVariant.id, ProductVariant.sku)
                      .where(ProductVariant.is_active.is_(True),
                             (ProductVariant.barcode.is_(None)) | (ProductVariant.barcode == ""))).all()
    return {"count": len(rows), "rows": [{"variant_id": i, "sku": s} for i, s in rows]}
