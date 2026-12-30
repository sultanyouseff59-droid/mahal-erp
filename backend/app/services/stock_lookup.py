"""One scan, one answer: the piece, its model, and where the rest of it sits.

Shared by GET /api/v1/products/by-code/{code} and the phone bridge's /lookup, so the phone and
the API can never print two different numbers for the same barcode.

Stock is kept per warehouse (`stock_balances`), and a warehouse belongs to a branch, so "how many
in this branch" means "sum over that branch's warehouses". The caller may name a warehouse; when
it names none we use the main warehouse, which is deterministic (lowest id of type main), so a
scan always answers about the same place.
"""
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import (Brand, Branch, CarDetail, Color, Product, ProductVariant, Size,
                        StockBalance, Warehouse)

NO_COLOUR = "بدون لون"
NO_SIZE = "مقاس واحد"
MAIN_STORE = "المخزن الرئيسي"


def resolve_code(db: Session, code: str) -> ProductVariant | None:
    """Barcode first (that is what a scanner sends), then the SKU, then the SKU ignoring case."""
    key = (code or "").strip()
    if not key:
        return None
    variant = db.scalar(select(ProductVariant).where(ProductVariant.barcode == key))
    if variant is None:
        variant = db.scalar(select(ProductVariant).where(ProductVariant.sku == key))
    if variant is None:
        variant = db.scalar(
            select(ProductVariant).where(func.lower(ProductVariant.sku) == key.lower()))
    return variant


def default_warehouse(db: Session) -> Warehouse | None:
    warehouse = db.scalar(select(Warehouse).where(Warehouse.warehouse_type == "main")
                          .order_by(Warehouse.id))
    if warehouse is None:
        warehouse = db.scalar(select(Warehouse).order_by(Warehouse.id))
    return warehouse


def branch_label(db: Session, warehouse: Warehouse | None) -> str:
    if warehouse is None or warehouse.branch_id is None:
        return MAIN_STORE
    branch = db.get(Branch, warehouse.branch_id)
    return branch.name if branch is not None else MAIN_STORE


def lookup(db: Session, code: str, warehouse_id: int | None = None) -> dict:
    """Everything the phone screen needs for one scanned code.

    Returns {"found": False, "code": key} when nothing matches, so the caller can answer 404 or
    draw the "not found" card from the same shape.
    """
    key = (code or "").strip()
    variant = resolve_code(db, key)
    if variant is None:
        return {"found": False, "code": key}

    product = db.get(Product, variant.product_id)
    if product is None:
        return {"found": False, "code": key}

    warehouse = db.get(Warehouse, warehouse_id) if warehouse_id else default_warehouse(db)
    if warehouse is None:
        raise LookupError("no warehouse")

    rows = db.execute(
        select(ProductVariant.id, ProductVariant.sku, ProductVariant.size_id,
               ProductVariant.color_id, func.coalesce(StockBalance.on_hand, 0))
        .outerjoin(StockBalance, and_(StockBalance.variant_id == ProductVariant.id,
                                      StockBalance.warehouse_id == warehouse.id))
        .where(ProductVariant.product_id == product.id)
        .order_by(ProductVariant.id)).all()

    size_rows: dict = {}
    colour_rows: dict = {}
    here_total = Decimal(0)
    scanned_qty = Decimal(0)
    scanned_size = NO_SIZE
    scanned_colour = NO_COLOUR

    for vid, sku, size_id, color_id, qty in rows:
        q = Decimal(qty or 0)
        here_total += q
        size = db.get(Size, size_id) if size_id else None
        colour = db.get(Color, color_id) if color_id else None
        size_label = size.name if size is not None else NO_SIZE
        colour_label = colour.name if colour is not None else NO_COLOUR
        order = (size.sort_order if size is not None else 9999, size_label)
        size_rows.setdefault(size_label, order)

        bucket = colour_rows.setdefault(
            colour_label, {"name": colour_label,
                           "hex": (colour.hex_code if colour is not None else None),
                           "total": Decimal(0), "sizes": {}})
        bucket["total"] += q
        bucket["sizes"][size_label] = {"label": size_label, "qty": float(q),
                                       "variant_id": vid, "sku": sku, "order": order}

        if vid == variant.id:
            scanned_qty = q
            scanned_size = size_label
            scanned_colour = colour_label

    size_order = sorted(size_rows, key=lambda s: size_rows[s])
    colours = []
    for name in sorted(colour_rows):
        bucket = colour_rows[name]
        # every colour carries the model's whole size list, with a real 0 where the shop has no
        # such variant: the screen draws a size grid, and a missing cell would read as "unknown".
        cells = []
        for label in size_order:
            cell = bucket["sizes"].get(label)
            cells.append({"label": label, "qty": float(cell["qty"]) if cell else 0.0,
                          "variant_id": cell["variant_id"] if cell else None,
                          "sku": cell["sku"] if cell else None})
        colours.append({"name": bucket["name"], "hex": bucket["hex"],
                        "total": float(bucket["total"]), "sizes": cells})

    # Where else it sits: every other branch, summed over that branch's warehouses.
    elsewhere = []
    for branch_id, branch_name, total in db.execute(
            select(Warehouse.branch_id, Branch.name, func.coalesce(func.sum(StockBalance.on_hand), 0))
            .select_from(StockBalance)
            .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
            .join(Warehouse, Warehouse.id == StockBalance.warehouse_id)
            .outerjoin(Branch, Branch.id == Warehouse.branch_id)
            .where(ProductVariant.product_id == product.id)
            .group_by(Warehouse.branch_id, Branch.name)).all():
        if branch_id == warehouse.branch_id:
            continue                      # that is the place the scan is about
        qty = float(total or 0)
        if qty <= 0:
            continue
        elsewhere.append({"branch": branch_name or MAIN_STORE, "qty": qty})
    elsewhere.sort(key=lambda r: (-r["qty"], r["branch"]))

    brand_row = db.get(Brand, product.brand_id) if product.brand_id else None
    brand_name = brand_row.name if brand_row is not None else None

    # A product is a car only when it carries no size/colour of its own: an old car_details row on
    # a clothing item (leftover data, a shared demo base) must not turn the card into a car card.
    has_sizes_or_colours = any(size_id or color_id for _vid, _sku, size_id, color_id, _q in rows)
    car = (db.scalar(select(CarDetail).where(CarDetail.product_id == product.id))
           if not has_sizes_or_colours else None)

    total_here = float(here_total)
    out = {
        # the contract the existing phone page already reads
        "found": True,
        "code": key,
        "kind": "car" if car is not None else "product",
        "name": product.name,
        "brand": brand_name,
        "product_code": product.code,
        "price": float(variant.retail_price or 0),
        "total": total_here,
        "low": 0 < total_here <= 2,
        "out": total_here <= 0,
        "sizes": [{"label": label,
                   "v": sum(c["qty"] for c in colours_all_sizes(colour_rows, label))}
                  for label in size_order],
        "colours": [{"label": c["name"], "v": c["total"]} for c in colours],
        "barcode": key,
        # what the new screen uses
        "product": {"id": product.id, "name": product.name, "code": product.code,
                    "brand": brand_name, "image": product.image,
                    "has_image": bool(product.image)},
        "variant": {"id": variant.id, "sku": variant.sku, "barcode": variant.barcode,
                    "price": float(variant.retail_price or 0)},
        "scanned": {"colour": scanned_colour, "size": scanned_size, "qty": float(scanned_qty),
                    "variant_id": variant.id, "sku": variant.sku},
        "where": {"warehouse_id": warehouse.id, "warehouse": warehouse.name,
                  "branch": branch_label(db, warehouse)},
        "matrix": {"sizes": size_order, "colours": colours},
        "other_branches": elsewhere,
        "total_elsewhere": float(sum(r["qty"] for r in elsewhere)),
    }
    if car is not None:
        out.update({"plate": car.plate_no, "chassis": car.chassis_no, "status": car.status})
    return out


def colours_all_sizes(colour_rows: dict, size_label: str) -> list:
    """The cells of one size across every colour, for the flat per-size total."""
    cells = []
    for bucket in colour_rows.values():
        cell = bucket["sizes"].get(size_label)
        if cell is not None:
            cells.append(cell)
    return cells
