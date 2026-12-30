"""Excel/CSV product import: preview first (nothing is saved), then confirm. Each row becomes
one product with a variant per size/colour, exactly like quick-add (same codes, barcodes, audit)."""
import base64
import binascii
import re
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import products as products_api
from app.core.database import get_db
from app.models import Brand, Category, User
from app.schemas.catalog import QuickAddCreate
from app.services.access import get_scope
from app.services.xlsx import build_xlsx
from app.services.xlsx_read import read_rows

router = APIRouter(prefix="/products", tags=["products"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HEADER = ["الاسم", "البراند", "الفئة", "السعر", "المقاسات", "الألوان"]
MAX_ROWS = 300


class ImportIn(BaseModel):
    filename: str
    content_b64: str
    confirm: bool = False


@router.get("/import-template.xlsx")
def import_template(user: User = Depends(products_api.CREATE)):
    rows = [["هودي أوفرسايز (مثال)", "OTTO", "", 850, "M, L, XL", "أسود, أبيض"]]
    return Response(build_xlsx("import-template", HEADER, rows, rtl=True), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="import-template.xlsx"'})


def _split(v: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,،;/|]", v) if p.strip()]


@router.post("/import")
def import_products(data: ImportIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(products_api.CREATE)):
    try:
        raw = base64.b64decode(data.content_b64, validate=True)
        rows = read_rows(data.filename, raw)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(400, str(e) if isinstance(e, ValueError) else "Bad file") from None
    if len(rows) < 2:
        raise HTTPException(400, "The file has no product rows")
    if len(rows) - 1 > MAX_ROWS:
        raise HTTPException(400, f"Too many rows (max {MAX_ROWS})")
    if not get_scope(db, user, "products.create").unrestricted:
        raise HTTPException(403, "Import needs company-wide products.create")
    brands = db.scalars(select(Brand).where(Brand.is_active.is_(True))).all()
    by_brand = {}
    for b in brands:
        by_brand[b.code.lower()] = b
        by_brand[b.name.lower()] = b
    report, payloads, seen = [], [], set()
    for n, row in enumerate(rows[1:], start=2):
        row = (row + [""] * 6)[:6]
        name, brand_s, cat_s, price_s, sizes_s, colors_s = row
        if not any(row):
            continue
        errs = []
        if not name:
            errs.append("الاسم فاضي")
        brand = by_brand.get(brand_s.lower())
        if brand is None:
            errs.append(f"البراند غير معروف: {brand_s or '-'}")
        cat_id = None
        if cat_s:
            cat = db.scalar(select(Category).where(func.lower(Category.name) == cat_s.lower()).limit(1))
            if cat is None:
                errs.append(f"الفئة غير موجودة: {cat_s}")
            else:
                cat_id = cat.id
        try:
            price = Decimal(price_s.replace(",", ".") or "0")
            if price < 0:
                raise InvalidOperation
        except InvalidOperation:
            errs.append(f"السعر غير صحيح: {price_s}")
            price = Decimal(0)
        key = (name.lower(), brand.id if brand else None)
        if name and key in seen:
            errs.append("منتج مكرر في الملف")
        seen.add(key)
        sizes, colors = _split(sizes_s), _split(colors_s)
        if brand and name and db.scalar(select(func.count()).select_from(products_api.Product).where(
                products_api.Product.brand_id == brand.id, func.lower(products_api.Product.name) == name.lower())):
            errs.append("المنتج موجود بالفعل في البراند ده")
        n_var = max(len(sizes), 1) * max(len(colors), 1)
        report.append({"row": n, "name": name, "brand": brand_s, "variants": n_var, "errors": errs})
        if not errs:
            payloads.append(QuickAddCreate(brand_id=brand.id, name=name, category_id=cat_id,
                                           retail_price=price, size_names=sizes, color_names=colors))
    bad = [r for r in report if r["errors"]]
    result = {"rows": report, "ok_count": len(payloads), "error_count": len(bad), "created": 0}
    if not data.confirm or bad or not payloads:
        return result  # preview only: nothing saved. Any error blocks the whole file.
    for p in payloads:
        products_api.quick_add(p, request, db, user)
    result["created"] = len(payloads)
    return result
