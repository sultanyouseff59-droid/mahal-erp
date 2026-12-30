"""Phase 2A catalog API. Brand-scoped like every other module:
- products/variants are filtered by the caller's brand scope (out-of-scope = invisible 404,
  in-scope-but-not-writable = 403);
- categories/sizes/colors are company-level master data: everyone with products.view reads
  them, writing them needs company-wide products.create/update."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import shop_day_expr, shop_day_start, shop_today, tz_offset
from app.models import Brand, Category, Color, Product, ProductVariant, Size, User
from app.schemas.catalog import (CategoryCreate, CategoryOut, CategoryUpdate, ColorCreate,
                                 ColorOut, ColorUpdate, LookupOut, ProductCreate, ProductOut,
                                 ProductImageIn, ProductUpdate, QuickAddCreate, QuickAddOut, SizeCreate,
                                 SizeOut, SizeUpdate, VariantCreate, VariantOut, VariantUpdate)
from app.services.access import get_scope
from app.services.audit import log_audit, snapshot
from app.services.barcode import internal_barcode
from app.services.crud import flush_or_409
from app.services.scoping import visible_brand_ids

router = APIRouter(prefix="/products", tags=["products"])

VIEW = require_permission("products.view")
CREATE = require_permission("products.create")
UPDATE = require_permission("products.update")
CREATE_WIDE = require_permission("products.create", unrestricted=True)
UPDATE_WIDE = require_permission("products.update", unrestricted=True)


def _get(db: Session, model, obj_id: int, label: str | None = None):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(404, f"{label or model.__name__} not found")
    return obj


def _visible_brands(db: Session, user: User, perm: str = "products.view"):
    return visible_brand_ids(db, get_scope(db, user, perm))


def _brand_writable(db: Session, user: User, perm: str, brand_id: int) -> bool:
    scope = get_scope(db, user, perm)
    return scope.unrestricted or brand_id in scope.brand_ids


def _product_visible(db: Session, user: User, product_id: int) -> Product:
    obj = _get(db, Product, product_id, "Product")
    vis = _visible_brands(db, user)
    if vis is not None and obj.brand_id not in vis:
        raise HTTPException(404, "Product not found")
    return obj


def _product_for_write(db: Session, user: User, product_id: int, perm: str) -> Product:
    obj = _product_visible(db, user, product_id)
    if not _brand_writable(db, user, perm, obj.brand_id):
        raise HTTPException(403, "This product's brand is outside your write scope")
    return obj


def _finish_create(db, user, request, obj, entity, audit_scope):
    flush_or_409(db, obj)
    log_audit(db, user=user, action="create", entity=entity, entity_id=obj.id,
              after=snapshot(obj), request=request, **audit_scope)
    db.commit()
    db.refresh(obj)
    return obj


def _finish_update(db, user, request, obj, entity, before, audit_scope):
    flush_or_409(db, obj)
    log_audit(db, user=user, action="update", entity=entity, entity_id=obj.id,
              before=before, after=snapshot(obj), request=request, **audit_scope)
    db.commit()
    db.refresh(obj)
    return obj


def _auto_code(db: Session, model, company_id: int, prefix: str) -> str:
    """Next free sequential code (prefix1, prefix2, ...) for a company-scoped master table."""
    n = 1
    while db.scalar(select(model.id).where(model.company_id == company_id,
                                           model.code == f"{prefix}{n}")):
        n += 1
    return f"{prefix}{n}"


def _master(router, path, model, entity, create_schema, out_schema, update_schema, order_by,
            auto_prefix: str | None = None):
    """Register list/create/patch for a company-level master table."""

    @router.get(f"/{path}", response_model=list[out_schema], name=f"list_{path}")
    def list_(db: Session = Depends(get_db), _: User = Depends(VIEW)):
        return db.scalars(select(model).order_by(order_by, model.id)).all()

    @router.post(f"/{path}", response_model=out_schema, status_code=201, name=f"create_{path}")
    def create_(data: create_schema, request: Request, db: Session = Depends(get_db),
                user: User = Depends(CREATE_WIDE)):
        if model is Category and data.parent_id is not None:
            _get(db, Category, data.parent_id, "Parent category")
        company_id = db.scalar(select(Brand.company_id).limit(1))  # single-company system
        values = data.model_dump()
        if auto_prefix is not None and not values.get("code"):
            values["code"] = _auto_code(db, model, company_id, auto_prefix)
        obj = model(company_id=company_id, **values)
        return _finish_create(db, user, request, obj, entity, {})

    @router.patch(f"/{path}/{{obj_id}}", response_model=out_schema, name=f"update_{path}")
    def update_(obj_id: int, data: update_schema, request: Request,
                db: Session = Depends(get_db), user: User = Depends(UPDATE_WIDE)):
        obj = _get(db, model, obj_id)
        changes = data.model_dump(exclude_unset=True)
        if model is Category and "parent_id" in changes and changes["parent_id"] is not None:
            if changes["parent_id"] == obj.id:
                raise HTTPException(400, "A category cannot be its own parent")
            _get(db, Category, changes["parent_id"], "Parent category")
        before = snapshot(obj)
        for k, v in changes.items():
            setattr(obj, k, v)
        return _finish_update(db, user, request, obj, entity, before, {})


_master(router, "categories", Category, "categories", CategoryCreate, CategoryOut,
        CategoryUpdate, Category.code, auto_prefix="CT")
_master(router, "sizes", Size, "sizes", SizeCreate, SizeOut, SizeUpdate,
        Size.sort_order, auto_prefix="SZ")
_master(router, "colors", Color, "colors", ColorCreate, ColorOut, ColorUpdate, Color.code,
        auto_prefix="CL")


# ---- products ----
# Fields a shop may type into freely. The list is only a set of suggestions: whatever he types is
# stored as-is and comes back as a choice next time, scoped to his company.
TYPE_VALUE_FIELDS = ("season", "unit_of_sale", "device_condition", "simple_size", "material", "finish")


@router.get("/type-values/{field}")
def type_values(field: str, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """القيم اللي اتكتبت قبل كده في حقل من حقول النوع — عشان تبقى اختيارات في المرة الجاية."""
    if field not in TYPE_VALUE_FIELDS:
        raise HTTPException(400, "الحقل مش من حقول النوع")
    col = getattr(Product, field)
    rows = db.scalars(select(col).where(col.is_not(None), col != "").distinct().limit(200)).all()
    return {"field": field, "values": sorted({str(v) for v in rows if v})}


@router.get("/suggest")
def suggest(kind: str = Query(pattern="^(code|barcode)$"), count: int = Query(default=1, ge=1, le=200),
            brand_name: str | None = Query(default=None, max_length=80), taken: str | None = Query(default=None, max_length=4000),
            db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Unused code / barcode suggestions for the 'generate' buttons. 'taken' = values already typed in the open form
    (comma separated) so one click never repeats a value the user is about to save. Nothing is stored here."""
    import re, secrets
    skip = {x.strip().upper() for x in (taken or "").split(",") if x.strip()}
    out: list[str] = []
    if kind == "barcode":
        from app.services.barcode import ean13_check_digit
        while len(out) < count:
            base = "29" + "".join(str(secrets.randbelow(10)) for _ in range(10))
            bc = base + ean13_check_digit(base)
            if bc in skip or bc in out or db.scalar(select(ProductVariant.id).where(ProductVariant.barcode == bc)):
                continue
            out.append(bc)
        return {"values": out}
    b = None
    if brand_name:
        b = db.scalar(select(Brand).where(func.lower(Brand.name) == brand_name.strip().lower()))
    prefix = (b.code if b else re.sub(r"[^A-Za-z0-9]", "", brand_name or "")[:4].upper()) or "ST"
    used = {c.upper() for c in db.scalars(select(Product.code)).all() if c}
    n = 1
    while len(out) < count:
        c = f"{prefix}-{n:03d}"
        if c.upper() not in used and c.upper() not in skip:
            out.append(c)
        n += 1
    return {"values": out}

@router.get("", response_model=list[ProductOut])
def list_products(brand_id: int | None = None, category_id: int | None = None,
                  q: str | None = Query(default=None, max_length=100),
                  db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(Product).order_by(Product.id)
    vis = _visible_brands(db, user)
    if vis is not None:
        stmt = stmt.where(Product.brand_id.in_(list(vis)))
    if brand_id is not None:
        if vis is not None and brand_id not in vis:
            return []  # in-scope filter on an invisible brand: empty, not an error
        stmt = stmt.where(Product.brand_id == brand_id)
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(Product.name.ilike(like) | Product.code.ilike(like))
    return db.scalars(stmt).all()


def _auto_product_code(db: Session, brand: Brand) -> str:
    """Next free '<BRANDCODE>-NNN' code, e.g. OTTO-001. Codes are unique per company."""
    n = 1
    while db.scalar(select(Product.id).where(Product.company_id == brand.company_id,
                                             Product.code == f"{brand.code}-{n:03d}")):
        n += 1
    return f"{brand.code}-{n:03d}"


def _make_product(db: Session, user: User, brand: Brand, category_id: int | None,
                  code: str | None, name: str, description: str | None) -> Product:
    if category_id is not None:
        _get(db, Category, category_id, "Category")
    return Product(company_id=brand.company_id, brand_id=brand.id, category_id=category_id,
                   code=code.upper() if code else _auto_product_code(db, brand),
                   name=name, description=description)


@router.post("", response_model=ProductOut, status_code=201)
def create_product(data: ProductCreate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(CREATE)):
    brand = db.get(Brand, data.brand_id)
    if brand is None:
        raise HTTPException(400, "brand_id is invalid")
    if not _brand_writable(db, user, "products.create", brand.id):
        raise HTTPException(403, "brand_id is outside your scope")
    cat_id = data.category_id
    if cat_id is None and data.category_name:
        cat_id = _category_from_name(db, request, user, data.category_name)
    obj = _make_product(db, user, brand, cat_id, data.code, data.name, data.description)
    return _finish_create(db, user, request, obj, "products", {"brand_id": obj.brand_id})


def _resolve_or_create_master(db: Session, model, company_id: int, prefix: str,
                              names: list[str], request: Request, user: User,
                              entity: str) -> list:
    """Match each name case-insensitively to an existing master row (any active state, so a
    name is never duplicated); create the missing ones with auto codes, audited like the
    master endpoints. Request order and case-only duplicates are preserved/deduped."""
    resolved = []
    for raw in dict.fromkeys(names):
        obj = db.scalar(select(model).where(model.company_id == company_id,
                                            func.lower(model.name) == raw.lower())
                        .order_by(model.id).limit(1))
        if obj is None:
            obj = model(company_id=company_id, name=raw,
                        code=_auto_code(db, model, company_id, prefix))
            flush_or_409(db, obj)
            log_audit(db, user=user, action="create", entity=entity, entity_id=obj.id,
                      after=snapshot(obj), request=request)
        resolved.append(obj)
    return resolved


def _category_from_name(db: Session, request: Request, user: User, name: str) -> int:
    """A typed category: reuse the existing one (case-insensitive) or create it with an auto
    code. Creating a category is company-level master data, so it needs company-wide
    products.create (same rule as typed sizes and colors)."""
    name = name.strip()
    existing = db.scalar(select(Category).where(func.lower(Category.name) == name.lower())
                         .order_by(Category.id).limit(1))
    if existing is not None:
        return existing.id
    if not get_scope(db, user, "products.create").unrestricted:
        raise HTTPException(403, "Creating a category needs company-wide products.create")
    company_id = db.scalar(select(Brand.company_id).limit(1))
    return _resolve_or_create_master(db, Category, company_id, "CT", [name], request, user,
                                     "categories")[0].id


def _resolve_or_create_brand(db: Session, request: Request, user: User, raw: str) -> Brand:
    """A typed brand name: reuse the existing brand (case-insensitive, any active state) or
    create it. Creating a brand is company-level, so it needs the same rights as the
    organization page (company-wide organization.create AND products.create)."""
    existing = db.scalar(select(Brand).where(func.lower(Brand.name) == raw.strip().lower())
                         .order_by(Brand.id).limit(1))
    if existing is not None:
        return existing
    if not (get_scope(db, user, "organization.create").unrestricted
            and get_scope(db, user, "products.create").unrestricted):
        raise HTTPException(403, "Adding a new brand needs company-wide organization.create")
    company_id = db.scalar(select(Brand.company_id).limit(1))
    if company_id is None:
        from app.models import Company
        company_id = db.scalar(select(Company.id).limit(1))
    latin = "".join(ch for ch in raw.upper() if ch.isascii() and ch.isalnum())[:6]
    code = None
    if latin:
        n = 0
        while True:
            cand = latin if n == 0 else f"{latin[:5]}{n}"
            if not db.scalar(select(Brand.id).where(Brand.company_id == company_id, Brand.code == cand)):
                code = cand
                break
            n += 1
    if code is None:
        code = _auto_code(db, Brand, company_id, "BR")
    obj = Brand(company_id=company_id, name=raw.strip(), code=code)
    flush_or_409(db, obj)
    log_audit(db, user=user, action="create", entity="brands", entity_id=obj.id,
              after=snapshot(obj), request=request)
    return obj


@router.post("/quick-add", response_model=QuickAddOut, status_code=201)
def quick_add(data: QuickAddCreate, request: Request, db: Session = Depends(get_db),
              user: User = Depends(CREATE)):
    """Simple entry: one product plus a variant for every picked size/color combo.
    Product code, variant SKUs and barcodes are all generated automatically. Sizes and
    colors may be passed as existing ids and/or as names (created on first use); creating
    master rows by name follows the master-data rule: company-wide products.create only."""
    if data.brand_id is not None:
        brand = db.get(Brand, data.brand_id)
        if brand is None:
            raise HTTPException(400, "brand_id is invalid")
    else:
        brand = _resolve_or_create_brand(db, request, user, data.brand_name or "")
    if not _brand_writable(db, user, "products.create", brand.id):
        raise HTTPException(403, "brand_id is outside your scope")
    if (data.size_names or data.color_names) and not get_scope(db, user, "products.create").unrestricted:
        raise HTTPException(403, "Creating sizes/colors by name needs company-wide products.create")
    cat_id = data.category_id
    if cat_id is None and data.category_name:
        cat_id = _category_from_name(db, request, user, data.category_name)
    if (data.style_code or "").strip() and db.scalar(select(Product.id).where(func.lower(Product.code) == data.style_code.strip().lower())):
        raise HTTPException(409, f"Style code {data.style_code.strip()} already exists. Use another code or leave it empty.")
    product = _make_product(db, user, brand, cat_id, (data.style_code or "").strip() or None, data.name, data.description)
    flush_or_409(db, product)
    log_audit(db, user=user, action="create", entity="products", entity_id=product.id,
              after=snapshot(product), request=request, brand_id=product.brand_id)
    sizes = [_get(db, Size, sid, "Size") for sid in dict.fromkeys(data.size_ids)]
    sizes += _resolve_or_create_master(db, Size, brand.company_id, "SZ", data.size_names,
                                       request, user, "sizes")
    colors = [_get(db, Color, cid, "Color") for cid in dict.fromkeys(data.color_ids)]
    colors += _resolve_or_create_master(db, Color, brand.company_id, "CL", data.color_names,
                                        request, user, "colors")
    combos = [(s, c) for s in (sizes or [None]) for c in (colors or [None])]
    if data.min_price is not None and data.min_price > data.retail_price:
        raise HTTPException(422, "min_price cannot be above retail_price")
    typed = {}
    for vb in data.variant_barcodes:
        typed[((vb.size_name or "").strip().lower(), (vb.color_name or "").strip().lower())] = vb.barcode
    if len(set(typed.values())) != len(typed):
        raise HTTPException(422, "The same barcode is typed for two items")
    for bc in typed.values():
        if db.scalar(select(ProductVariant.id).where(ProductVariant.barcode == bc)):
            raise HTTPException(409, f"Barcode {bc} already belongs to another item")
    variants: list[ProductVariant] = []
    for size, color in combos:
        key = ((size.name if size else "").strip().lower(), (color.name if color else "").strip().lower())
        manual = typed.get(key)
        if manual is None and len(combos) == 1 and len(typed) == 1:
            manual = next(iter(typed.values()))
        obj = ProductVariant(product_id=product.id,
                             size_id=size.id if size else None,
                             color_id=color.id if color else None,
                             sku=_auto_sku(db, product, size, color), barcode=manual,
                             retail_price=data.retail_price, min_price=data.min_price,
                             wholesale_price=data.wholesale_price)
        flush_or_409(db, obj)
        if obj.barcode is None:
            obj.barcode = internal_barcode(obj.id)  # needs the id from the first flush
            flush_or_409(db, obj)
        log_audit(db, user=user, action="create", entity="product_variants", entity_id=obj.id,
                  after=snapshot(obj), request=request, brand_id=product.brand_id)
        variants.append(obj)
    db.commit()
    for obj in [product, *variants]:
        db.refresh(obj)
    return QuickAddOut(product=ProductOut.model_validate(product),
                       variants=[VariantOut.model_validate(v) for v in variants])


@router.get("/overview")
def overview(q: str | None = None, limit: int = 300, db: Session = Depends(get_db),
             user: User = Depends(VIEW)):
    """One list for the products screen: each product with its variants, prices, colour, size,
    barcode and total stock. Wholesale prices only for people allowed to see costs."""
    from app.api.purchases import cost_right
    from app.models import StockBalance
    show_cost = cost_right(db, user)
    vis = _visible_brands(db, user)
    stmt = (select(Product, Brand.name, Category.name)
            .join(Brand, Brand.id == Product.brand_id)
            .outerjoin(Category, Category.id == Product.category_id)
            .where(Product.is_active.is_(True)).order_by(Product.id.desc()).limit(min(max(limit, 1), 2000)))
    if vis is not None:
        stmt = stmt.where(Product.brand_id.in_(vis))
    for tok in (q or "").lower().split():
        like = f"%{tok}%"
        ids = (select(ProductVariant.product_id)
               .outerjoin(Size, Size.id == ProductVariant.size_id).outerjoin(Color, Color.id == ProductVariant.color_id)
               .where(func.lower(ProductVariant.sku).like(like) | ProductVariant.barcode.like(like)
                      | func.lower(Size.name).like(like) | func.lower(Color.name).like(like)))
        stmt = stmt.where(func.lower(Product.name).like(like) | func.lower(Product.code).like(like)
                          | func.lower(Brand.name).like(like) | Product.id.in_(ids))
    rows = db.execute(stmt).all()
    pids = [p.id for p, _, _ in rows]
    out = {p.id: {"product_id": p.id, "code": p.code, "name": p.name, "brand_id": p.brand_id,
                  "brand_name": bn, "category_id": p.category_id, "category_name": cn,
                  "has_image": bool(p.image), "variants": []} for p, bn, cn in rows}
    if pids:
        # One calculation for the whole app (app/services/quantities.py): the same numbers the stock
        # screen prints, cut per variant. This used to be its own SUM(on_hand) here, which is how the
        # two screens drifted one piece apart whenever a held sale had promised something.
        from app.services.quantities import variant_stock
        vq = variant_stock(db)
        stock = {vid: v["on_hand"] for vid, v in vq.items()}
        # What a held sale has promised, so the products screen can flag an item whose count fell
        # below its promises (the manager's «محجوز أكبر من الموجود — محتاج مراجعة»).
        promised = {vid: v["reserved"] for vid, v in vq.items()}
        # Same money as the inventory screen: one valuation rule for the whole app.
        from app.services.valuation import variant_costs, variant_quantities
        all_qty = variant_quantities(db)
        all_cost = variant_costs(db, list(all_qty.keys()) or None)
        vs = db.execute(select(ProductVariant, Size.name, Color.name)
                        .outerjoin(Size, Size.id == ProductVariant.size_id)
                        .outerjoin(Color, Color.id == ProductVariant.color_id)
                        .where(ProductVariant.product_id.in_(pids), ProductVariant.is_active.is_(True))
                        .order_by(ProductVariant.id)).all()
        for v, sn, cn in vs:
            qty = Decimal(str(stock.get(v.id) or 0))
            resv_qty = Decimal(str(promised.get(v.id) or 0))
            if resv_qty > qty:
                out[v.product_id]["over_reserved"] = True
            unit = all_cost.get(v.id)
            value = (qty * unit).quantize(Decimal("0.01")) if unit is not None else None
            out[v.product_id]["variants"].append({
                "variant_id": v.id, "sku": v.sku, "barcode": v.barcode, "size_name": sn, "color_name": cn,
                "retail_price": v.retail_price, "min_price": v.min_price,
                "wholesale_price": v.wholesale_price if show_cost else None,
                "unit_cost": str(unit) if unit is not None else None,
                "stock_value": str(value) if value is not None else None,
                "on_hand": stock.get(v.id) or 0, "reserved": str(resv_qty),
                "min_stock": str(v.min_stock) if v.min_stock is not None else None,
                "available": str(max(Decimal("0"), qty - resv_qty))})
    return list(out.values())


@router.get("/insights")
def insights(days: int = 30, tz: int | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Per-product selling picture for the products screen: pieces sold in the last N days,
    one daily series for the sparkline, and the last stock movement.

    The window and every day bucket run on the shop's own clock (`tz` = the viewer's UTC offset in
    minutes, like the dashboard). Counting them from UTC midnight pushed a 00:30 sale into yesterday."""
    from datetime import timedelta

    from app.models import SalesInvoice, SalesInvoiceLine, StockMove
    days = max(7, min(int(days or 30), 90))
    off = tz_offset(tz)
    today = shop_today(off)
    first_day = today - timedelta(days=days - 1)
    since = shop_day_start(first_day, off)
    vis = _visible_brands(db, user)
    vis_ids = select(Product.id).where(Product.brand_id.in_(vis)) if vis is not None else None

    sold: dict[int, float] = {}
    series: dict[int, dict[str, float]] = {}
    sq = (select(ProductVariant.product_id, shop_day_expr(db, SalesInvoice.created_at, off).label("d"),
                 func.sum(SalesInvoiceLine.qty))
          .join(SalesInvoiceLine, SalesInvoiceLine.variant_id == ProductVariant.id)
          .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
          .where(SalesInvoice.status == "posted", SalesInvoice.created_at >= since)
          .group_by(ProductVariant.product_id, "d"))
    if vis_ids is not None:
        sq = sq.where(ProductVariant.product_id.in_(vis_ids))
    for pid, d, qty in db.execute(sq).all():
        sold[pid] = sold.get(pid, 0.0) + float(qty or 0)
        series.setdefault(pid, {})[str(d)] = float(qty or 0)

    rn = (select(StockMove.variant_id, StockMove.kind, StockMove.qty, StockMove.created_at,
                 func.row_number().over(partition_by=StockMove.variant_id,
                                        order_by=StockMove.created_at.desc()).label("rn")).subquery())
    lq = (select(ProductVariant.product_id, rn.c.kind, rn.c.qty, rn.c.created_at)
          .join(rn, rn.c.variant_id == ProductVariant.id).where(rn.c.rn == 1))
    if vis_ids is not None:
        lq = lq.where(ProductVariant.product_id.in_(vis_ids))
    last: dict[int, dict] = {}
    for pid, kind, qty, at in db.execute(lq).all():
        cur = last.get(pid)
        if cur is None or (at is not None and (cur["raw"] is None or at > cur["raw"])):
            last[pid] = {"kind": kind, "qty": float(qty or 0), "raw": at}

    day_keys = [(first_day + timedelta(days=i)).isoformat() for i in range(days)]
    out = {}
    for pid in set(list(sold) + list(series) + list(last)):
        row = last.get(pid)
        out[str(pid)] = {
            "sold": sold.get(pid, 0.0),
            "series": [series.get(pid, {}).get(k, 0.0) for k in day_keys],
            "last": None if row is None else {
                "kind": row["kind"], "qty": row["qty"],
                "at": row["raw"].isoformat() if row["raw"] is not None else None},
        }
    return out


@router.get("/lookup", response_model=LookupOut)
def lookup(barcode: str | None = None, sku: str | None = None, include_archived: bool = False,
           db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Point-of-sale / scanner entry: find one variant by exact barcode or SKU."""
    if not barcode and not sku:
        raise HTTPException(400, "Pass barcode or sku")
    stmt = select(ProductVariant)
    if barcode:
        stmt = stmt.where(ProductVariant.barcode == barcode.strip())
    else:
        stmt = stmt.where(func.lower(ProductVariant.sku) == sku.strip().lower())
    variant = db.scalar(stmt)
    if variant is None:
        raise HTTPException(404, "No variant matches")
    product = _product_visible(db, user, variant.product_id)
    if not include_archived and (not variant.is_active or not product.is_active):
        raise HTTPException(409, "This item is archived")
    return LookupOut(variant=variant, product=product)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    return _product_visible(db, user, product_id)


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, data: ProductUpdate, request: Request,
                   db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    obj = _product_for_write(db, user, product_id, "products.update")
    changes = data.model_dump(exclude_unset=True)
    cname = changes.pop("category_name", None)
    if cname:
        changes["category_id"] = _category_from_name(db, request, user, cname)
    if "category_id" in changes and changes["category_id"] is not None:
        _get(db, Category, changes["category_id"], "Category")
    before = snapshot(obj)
    for k, v in changes.items():
        setattr(obj, k, v)
    return _finish_update(db, user, request, obj, "products", before, {"brand_id": obj.brand_id})


@router.patch("/{product_id}/image", response_model=ProductOut)
def set_product_image(product_id: int, data: ProductImageIn, request: Request,
                      db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    import base64, binascii, re as _re
    obj = _product_for_write(db, user, product_id, "products.update")
    from app.services.imagecheck import MAX_SIDE, image_dimensions

    def _check(img: str) -> None:
        m = _re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)", img)
        if not m or len(img) > 300_000:
            raise HTTPException(422, "Image must be a JPEG, PNG or WebP under about 200 KB")
        try:
            raw = base64.b64decode(m.group(2), validate=True)
        except binascii.Error:
            raise HTTPException(422, "Image data is not valid")
        try:
            w, h = image_dimensions(m.group(1), raw)
        except ValueError:
            raise HTTPException(422, "File content is not a complete image of that type")
        if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
            raise HTTPException(422, "Image dimensions are out of range (max 2000 px per side)")

    if data.revert:
        if not obj.image_original:
            raise HTTPException(409, "There is no saved original to go back to")
        new_image, new_original = obj.image_original, None
    else:
        new_image = data.image
        if new_image is not None:
            _check(new_image)
        new_original = data.original if new_image is not None else None
        if new_original is not None:
            _check(new_original)
    img = new_image
    before = snapshot(obj, {"has_image": obj.has_image})
    obj.image = img
    obj.image_original = new_original
    flush_or_409(db, obj)
    log_audit(db, user=user, action="update", entity="products", entity_id=obj.id, before=before,
              after=snapshot(obj, {"has_image": obj.has_image}), request=request, brand_id=obj.brand_id)
    db.commit()
    db.refresh(obj)
    return obj


def _variant_references(db: Session, variant_ids: list[int]) -> list[str]:
    """Names of tables that still reference these variants (stock balances only count when non-zero)."""
    from sqlalchemy import func as f
    from app.models.base import Base
    if not variant_ids:
        return []
    used = []
    for table in Base.metadata.sorted_tables:
        for fk in table.foreign_keys:
            if fk.column.table.name == "product_variants" and fk.column.name == "id":
                col = table.c[fk.parent.name]
                q = select(f.count()).select_from(table).where(col.in_(variant_ids))
                if table.name == "stock_balances":
                    q = q.where(table.c.on_hand != 0)
                if db.scalar(q):
                    used.append(table.name)
    return sorted(set(used))


@router.get("/{product_id}/delete-check")
def delete_check(product_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    obj = _product_for_write(db, user, product_id, "products.update")
    ids = list(db.scalars(select(ProductVariant.id).where(ProductVariant.product_id == obj.id)))
    used = _variant_references(db, ids)
    return {"can_delete": not used, "blocked_by": used, "can_archive": True}


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: int, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(UPDATE)):
    """Permanent delete, only for a product that was never used: no stock movement, sale, purchase,
    return, transfer or stocktake. Anything with history must be archived instead (is_active=false)."""
    obj = _product_for_write(db, user, product_id, "products.update")
    variants = list(db.scalars(select(ProductVariant).where(ProductVariant.product_id == obj.id)))
    used = _variant_references(db, [v.id for v in variants])
    if used:
        raise HTTPException(409, "This product has history (" + ", ".join(used) + "). Archive it instead of deleting.")
    from app.models import StockBalance
    before = snapshot(obj)
    for v in variants:
        for b in db.scalars(select(StockBalance).where(StockBalance.variant_id == v.id)):
            db.delete(b)
        db.delete(v)
    db.flush()
    db.delete(obj)
    log_audit(db, user=user, action="delete", entity="products", entity_id=product_id,
              before=before, after=None, request=request, brand_id=before.get("brand_id") if isinstance(before, dict) else None)
    db.commit()


# ---- variants ----
@router.get("/{product_id}/variants", response_model=list[VariantOut])
def list_variants(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    obj = _product_visible(db, user, product_id)
    return db.scalars(select(ProductVariant).where(ProductVariant.product_id == obj.id)
                      .order_by(ProductVariant.id)).all()


def _auto_sku(db: Session, product: Product, size: Size | None, color: Color | None) -> str:
    parts = [product.code]
    if size:
        parts.append(size.code)
    if color:
        parts.append(color.code)
    base = "-".join(parts)[:40]
    candidate, n = base, 2
    while db.scalar(select(ProductVariant.id).where(ProductVariant.sku == candidate)):
        candidate = f"{base[:36]}-{n}"
        n += 1
    return candidate


@router.post("/{product_id}/variants", response_model=VariantOut, status_code=201)
def create_variant(product_id: int, data: VariantCreate, request: Request,
                   db: Session = Depends(get_db), user: User = Depends(CREATE)):
    product = _product_for_write(db, user, product_id, "products.create")
    size = _get(db, Size, data.size_id, "Size") if data.size_id is not None else None
    color = _get(db, Color, data.color_id, "Color") if data.color_id is not None else None
    obj = ProductVariant(product_id=product.id, size_id=size.id if size else None,
                         color_id=color.id if color else None,
                         sku=data.sku or _auto_sku(db, product, size, color),
                         barcode=data.barcode, retail_price=data.retail_price,
                         min_price=data.min_price)
    flush_or_409(db, obj)
    if obj.barcode is None:  # needs the id, so it is assigned right after the first flush
        obj.barcode = internal_barcode(obj.id)
        flush_or_409(db, obj)
    log_audit(db, user=user, action="create", entity="product_variants", entity_id=obj.id,
              after=snapshot(obj), request=request, brand_id=product.brand_id)
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/variants/{variant_id}", response_model=VariantOut)
def update_variant(variant_id: int, data: VariantUpdate, request: Request,
                   db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    obj = _get(db, ProductVariant, variant_id, "Variant")
    product = _product_for_write(db, user, obj.product_id, "products.update")
    changes = data.model_dump(exclude_unset=True)
    if "size_id" in changes and changes["size_id"] is not None:
        _get(db, Size, changes["size_id"], "Size")
    if "color_id" in changes and changes["color_id"] is not None:
        _get(db, Color, changes["color_id"], "Color")
    rp = changes.get("retail_price", obj.retail_price)
    mp = changes.get("min_price", obj.min_price)
    if mp is not None and rp is not None and mp > rp:
        raise HTTPException(422, "min_price cannot be above retail_price")
    before = snapshot(obj)
    for k, v in changes.items():
        setattr(obj, k, v)
    return _finish_update(db, user, request, obj, "product_variants", before,
                          {"brand_id": product.brand_id})
