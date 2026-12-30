"""Inventory API: stock moves (receive/issue/adjust), warehouse transfers, stocktakes,
and per-warehouse balances. The stock engine (atomic moves, scope checks) lives in
app/services/stock.py and is shared with sales.

Moves are append-only and carry the audit entry; balances update in the same transaction
and can never go negative."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import business_date, shop_day_start_aware, tz_offset
from app.models import (Brand, Color, Product, ProductVariant, Size, StockBalance, StockMove,
                        Stocktake, StocktakeLine, StockTransfer, StockTransferLine, User, Warehouse)
from app.schemas.inventory import (MoveCreate, MoveOut, MoveResult, StockRow, StocktakeCreate,
                                   StocktakeOut, TransferCreate, TransferOut)
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services import reservations as resv
from app.services.stock import (ensure_variant_active, apply_move, balance_row, brand_scope, check_variant_scope,
                                check_warehouse_scope, get_warehouse, resolve_variant,
                                visible_warehouse_ids)

router = APIRouter(prefix="/inventory", tags=["inventory"])

VIEW = require_permission("inventory.view")
ADJUST = require_permission("inventory.adjust")
TRANSFER = require_permission("inventory.transfer")


@router.post("/moves", response_model=MoveResult, status_code=201)
def post_move(data: MoveCreate, request: Request, db: Session = Depends(get_db),
              user: User = Depends(ADJUST)):
    warehouse = get_warehouse(db, data.warehouse_id)
    check_warehouse_scope(db, user, "inventory.adjust", warehouse)
    variant = resolve_variant(db, data.variant_id, data.barcode)
    check_variant_scope(db, user, variant, brand_scope(db, user, "inventory.adjust"))

    signed = data.qty if data.kind in ("receive", "adjust") else -data.qty
    move, balance = apply_move(db, warehouse, variant, data.kind, signed, user, data.note)
    log_audit(db, user=user, action="create", entity="stock_moves", entity_id=move.id,
              after=snapshot(move), request=request)
    db.commit()
    db.refresh(move)
    return MoveResult(move=MoveOut.model_validate(move), on_hand=balance.on_hand)


@router.get("/totals")
def stock_totals_route(warehouse_id: int | None = None, db: Session = Depends(get_db),
                       user: User = Depends(VIEW)):
    """The same three numbers the stock screen prints, so the products screen header can print them
    too: one shop, one set of numbers. `warehouse_id` narrows it to the warehouse chosen in the top
    bar; without it the totals cover every warehouse the user may see."""
    from app.services.quantities import stock_totals
    wh_ids = visible_warehouse_ids(db, user, "inventory.view")
    brand_ids = brand_scope(db, user, "inventory.view")
    if warehouse_id is not None:
        check_warehouse_scope(db, user, "inventory.view", get_warehouse(db, warehouse_id))
        ids: list[int] | None = [warehouse_id]
    else:
        ids = sorted(wh_ids) if wh_ids is not None else None
    return stock_totals(db, warehouse_ids=ids, brand_ids=brand_ids)


@router.get("/stock", response_model=list[StockRow])
def list_stock(warehouse_id: int, include_zero: bool = False, include_archived: bool = False,
               db: Session = Depends(get_db), user: User = Depends(VIEW)):
    warehouse = get_warehouse(db, warehouse_id)
    check_warehouse_scope(db, user, "inventory.view", warehouse)
    brand_ids = brand_scope(db, user, "inventory.view")
    if include_zero:
        # The count sheet has to list every item the shop actually has, including the ones with
        # nothing on hand right now (and ones with no balance row at all), so its item count is the
        # real number of items and not only the ones holding stock. Pieces stay the sum of on_hand.
        stmt = (select(StockBalance, ProductVariant, Product, Size.name, Color.name, Brand.name)
                .select_from(ProductVariant)
                .outerjoin(Product, Product.id == ProductVariant.product_id)
                .outerjoin(StockBalance, and_(StockBalance.variant_id == ProductVariant.id,
                                              StockBalance.warehouse_id == warehouse_id))
                .outerjoin(Size, Size.id == ProductVariant.size_id)
                .outerjoin(Color, Color.id == ProductVariant.color_id)
                .outerjoin(Brand, Brand.id == Product.brand_id)
                .order_by(Product.name, Product.code, ProductVariant.sku))
    else:
        stmt = (select(StockBalance, ProductVariant, Product, Size.name, Color.name, Brand.name)
                .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
                .join(Product, Product.id == ProductVariant.product_id)
                .outerjoin(Size, Size.id == ProductVariant.size_id)
                .outerjoin(Color, Color.id == ProductVariant.color_id)
                .outerjoin(Brand, Brand.id == Product.brand_id)
                .where(StockBalance.warehouse_id == warehouse_id, StockBalance.on_hand != 0)
                .order_by(Product.code, ProductVariant.sku))
    if brand_ids is not None:
        stmt = stmt.where(Product.brand_id.in_(brand_ids))
    # عدد القطع في «المخزون» لازم يطابق «المنتجات»: المقاس أو الصنف المؤرشف مالوش لازمة في عدّاد
    # المعروض، ولو سيبنا رصيده هنا الشاشتين بيفرقوا قطعة. الجرد اليدوي بيطلب include_archived=true
    # لو عايز يشوف المؤرشف كمان.
    if not include_archived:
        stmt = stmt.where(ProductVariant.is_active.is_(True),
                          or_(Product.is_active.is_(True), Product.id.is_(None)))
    # The brand beside the item name is the catalogue brand itself, never something parsed out
    # of the product name or the code.
    return [StockRow(variant_id=v.id, sku=v.sku, barcode=v.barcode,
                     product_code=(p.code if p is not None else None),
                     product_name=(p.name if p is not None else v.sku),
                     brand_id=(p.brand_id if p is not None else None), brand_name=bname,
                     size_name=sname, color_name=cname,
                     on_hand=(b.on_hand if b is not None else 0))
            for b, v, p, sname, cname, bname in db.execute(stmt).all()]


@router.get("/moves", response_model=list[MoveOut])
def list_moves(warehouse_id: int, variant_id: int | None = None, limit: int = 100,
               db: Session = Depends(get_db), user: User = Depends(VIEW)):
    warehouse = get_warehouse(db, warehouse_id)
    check_warehouse_scope(db, user, "inventory.view", warehouse)
    brand_ids = brand_scope(db, user, "inventory.view")
    stmt = (select(StockMove).where(StockMove.warehouse_id == warehouse_id)
            .order_by(StockMove.id.desc()).limit(min(limit, 500)))
    if variant_id is not None:
        stmt = stmt.where(StockMove.variant_id == variant_id)
    if brand_ids is not None:
        stmt = (select(StockMove)
                .join(ProductVariant, ProductVariant.id == StockMove.variant_id)
                .join(Product, Product.id == ProductVariant.product_id)
                .where(StockMove.warehouse_id == warehouse_id, Product.brand_id.in_(brand_ids))
                .order_by(StockMove.id.desc()).limit(min(limit, 500)))
        if variant_id is not None:
            stmt = stmt.where(StockMove.variant_id == variant_id)
    return db.scalars(stmt).all()


def _resolve_lines(db: Session, user: User, perm: str, lines) -> list[tuple[ProductVariant, object]]:
    """Resolve each line's variant (one row per variant) and scope-check."""
    brand_ids = brand_scope(db, user, perm)
    seen: set[int] = set()
    resolved = []
    for line in lines:
        variant = resolve_variant(db, line.variant_id, line.barcode)
        if variant.id in seen:
            raise HTTPException(422, "Duplicate variant in lines")
        seen.add(variant.id)
        check_variant_scope(db, user, variant, brand_ids)
        ensure_variant_active(db, variant)
        resolved.append((variant, line))
    return resolved


@router.post("/transfers", response_model=TransferOut, status_code=201)
def post_transfer(data: TransferCreate, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(TRANSFER)):
    """Dispatch a transfer: the units leave the sending warehouse now and are on the way.

    They are NOT in the destination yet. The branch receives them with /transfers/{id}/receive,
    which is the only thing that puts them in. If the goods never arrive, cancel the transfer and
    the units go back to where they came from."""
    src = get_warehouse(db, data.from_warehouse_id)
    dst = get_warehouse(db, data.to_warehouse_id)
    if src.id == dst.id:
        raise HTTPException(422, "from and to warehouses must differ")
    check_warehouse_scope(db, user, "inventory.transfer", src)
    check_warehouse_scope(db, user, "inventory.transfer", dst)
    resolved = _resolve_lines(db, user, "inventory.transfer", data.lines)

    transfer = StockTransfer(company_id=src.company_id, from_warehouse_id=src.id,
                             to_warehouse_id=dst.id, note=data.note, created_by_id=user.id,
                             status="in_transit")
    flush_or_409(db, transfer)
    db.refresh(transfer)
    for variant, line in resolved:
        # a transfer may not ship pieces that a held sale has promised to a customer
        resv.ensure_available(db, src, variant, line.qty)
        out_move, _ = apply_move(db, src, variant, "transfer", -line.qty, user,
                                 f"transfer #{transfer.id} to {dst.code}")
        # in_move_id cannot be empty in a database installed before this update, so it holds the out
        # move until the branch receives the transfer and the real in move replaces it
        flush_or_409(db, StockTransferLine(transfer_id=transfer.id, variant_id=variant.id,
                                           qty=line.qty, out_move_id=out_move.id,
                                           in_move_id=out_move.id))
    log_audit(db, user=user, action="create", entity="stock_transfers", entity_id=transfer.id,
              after=snapshot(transfer), request=request)
    db.commit()
    return _transfer_out(db, transfer)


def _open_transfer(db: Session, transfer_id: int) -> StockTransfer:
    transfer = db.scalar(select(StockTransfer).where(StockTransfer.id == transfer_id).with_for_update())
    if transfer is None:
        raise HTTPException(404, "This transfer does not exist")
    return transfer


@router.post("/transfers/{transfer_id}/receive", response_model=TransferOut)
def receive_transfer(transfer_id: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(TRANSFER)):
    """The receiving side confirms: only now do the units enter the destination warehouse."""
    transfer = _open_transfer(db, transfer_id)
    if transfer.status == "received":
        raise HTTPException(409, "This transfer was already received")
    if transfer.status == "cancelled":
        raise HTTPException(409, "This transfer was cancelled, so it cannot be received")
    dst = get_warehouse(db, transfer.to_warehouse_id)
    src = get_warehouse(db, transfer.from_warehouse_id)
    check_warehouse_scope(db, user, "inventory.transfer", dst)
    lines = db.scalars(select(StockTransferLine).where(StockTransferLine.transfer_id == transfer.id)
                       .order_by(StockTransferLine.id)).all()
    for line in lines:
        variant = db.get(ProductVariant, line.variant_id)
        in_move, _ = apply_move(db, dst, variant, "transfer", line.qty, user,
                                f"transfer #{transfer.id} from {src.code}")
        line.in_move_id = in_move.id
        flush_or_409(db, line)
    transfer.status = "received"
    transfer.received_at = datetime.now(timezone.utc)
    transfer.received_by_id = user.id
    flush_or_409(db, transfer)
    log_audit(db, user=user, action="receive", entity="stock_transfers", entity_id=transfer.id,
              after=snapshot(transfer), request=request)
    db.commit()
    return _transfer_out(db, transfer)


@router.post("/transfers/{transfer_id}/cancel", response_model=TransferOut)
def cancel_transfer(transfer_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(TRANSFER)):
    """The goods did not arrive: put the units back in the sending warehouse."""
    transfer = _open_transfer(db, transfer_id)
    if transfer.status == "received":
        raise HTTPException(409, "This transfer was received, so it cannot be cancelled")
    if transfer.status == "cancelled":
        raise HTTPException(409, "This transfer is already cancelled")
    src = get_warehouse(db, transfer.from_warehouse_id)
    check_warehouse_scope(db, user, "inventory.transfer", src)
    lines = db.scalars(select(StockTransferLine).where(StockTransferLine.transfer_id == transfer.id)
                       .order_by(StockTransferLine.id)).all()
    for line in lines:
        variant = db.get(ProductVariant, line.variant_id)
        apply_move(db, src, variant, "transfer", line.qty, user, f"transfer #{transfer.id} cancelled")
    transfer.status = "cancelled"
    transfer.cancelled_at = datetime.now(timezone.utc)
    flush_or_409(db, transfer)
    log_audit(db, user=user, action="cancel", entity="stock_transfers", entity_id=transfer.id,
              after=snapshot(transfer), request=request)
    db.commit()
    return _transfer_out(db, transfer)


def _transfer_out(db: Session, transfer: StockTransfer) -> TransferOut:
    lines = db.scalars(select(StockTransferLine)
                       .where(StockTransferLine.transfer_id == transfer.id)
                       .order_by(StockTransferLine.id)).all()
    out = TransferOut.model_validate(transfer)
    out.lines = lines
    src, dst = db.get(Warehouse, transfer.from_warehouse_id), db.get(Warehouse, transfer.to_warehouse_id)
    out.from_warehouse = src.name if src else None
    out.to_warehouse = dst.name if dst else None
    return out


@router.get("/transfers", response_model=list[TransferOut])
def list_transfers(warehouse_id: int | None = None, limit: int = 100,
                   db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(StockTransfer).order_by(StockTransfer.id.desc()).limit(min(limit, 500))
    if warehouse_id is not None:
        check_warehouse_scope(db, user, "inventory.view", get_warehouse(db, warehouse_id))
        stmt = stmt.where((StockTransfer.from_warehouse_id == warehouse_id) |
                          (StockTransfer.to_warehouse_id == warehouse_id))
    transfers = db.scalars(stmt).all()
    wh_ids = visible_warehouse_ids(db, user, "inventory.view")
    brand_ids = brand_scope(db, user, "inventory.view")
    out = []
    for transfer in transfers:
        result = _transfer_out(db, transfer)
        if wh_ids is not None and not ({transfer.from_warehouse_id, transfer.to_warehouse_id} <= wh_ids):
            continue
        if brand_ids is not None:
            line_brands = set(db.scalars(
                select(Product.brand_id).join(ProductVariant, ProductVariant.product_id == Product.id)
                .where(ProductVariant.id.in_([l.variant_id for l in result.lines]))))
            if not line_brands <= brand_ids:
                continue
        out.append(result)
    return out


@router.post("/stocktakes", response_model=StocktakeOut, status_code=201)
def post_stocktake(data: StocktakeCreate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(ADJUST)):
    warehouse = get_warehouse(db, data.warehouse_id)
    check_warehouse_scope(db, user, "inventory.adjust", warehouse)
    resolved = _resolve_lines(db, user, "inventory.adjust", data.lines)

    # أول جرد على مخزن لسه مفيش فيه أي حركة = ده رصيد افتتاحي، مش تسوية عجز/زيادة.
    opening_stock = (db.scalar(select(func.count(StockMove.id))
                               .where(StockMove.warehouse_id == warehouse.id)) or 0) == 0
    stocktake = Stocktake(company_id=warehouse.company_id, warehouse_id=warehouse.id,
                          note=data.note, created_by_id=user.id)
    flush_or_409(db, stocktake)
    db.refresh(stocktake)
    # The system quantity the count is compared against comes from the one calculation every
    # screen uses (app/services/quantities.py), not from a second read of StockBalance.
    from app.services.quantities import variant_stock
    sys_qty = variant_stock(db, warehouse_ids=[warehouse.id],
                            variant_ids=[v.id for v, _ in resolved])
    for variant, line in resolved:
        balance = balance_row(db, warehouse, variant)
        system_qty = sys_qty.get(variant.id, {}).get("on_hand", balance.on_hand)
        delta = line.counted_qty - system_qty
        move_id = None
        if delta != 0:
            move, _ = apply_move(db, warehouse, variant, "adjust", delta, user,
                                 f"stocktake #{stocktake.id}")
            move_id = move.id
        flush_or_409(db, StocktakeLine(stocktake_id=stocktake.id, variant_id=variant.id,
                                       counted_qty=line.counted_qty, system_qty=system_qty,
                                       delta=delta, move_id=move_id))
    # الجرد لازم يترحّل محاسبيًا: العجز خسارة على قائمة الدخل والمخزون ينقص بنفس القيمة.
    _post_stocktake_entry(db, stocktake, resolved, sys_qty, user, opening=opening_stock)
    log_audit(db, user=user, action="create", entity="stocktakes", entity_id=stocktake.id,
              after=snapshot(stocktake), request=request)
    db.commit()
    return _stocktake_out(db, stocktake)


def _post_stocktake_entry(db: Session, stocktake, resolved, sys_qty, user, opening: bool = False) -> None:
    """قيد تسوية المخزون: خسارة جرد (مدين) / مخزون (دائن)، والزيادة بالعكس — بمتوسط التكلفة الحالية."""
    from decimal import Decimal as _D
    from app.models import Company as _Company, VariantCost as _VC
    from app.services.ledger import Line as _Line, post_entry as _post, seed_ledger as _seed
    shortage = _D(0)
    surplus = _D(0)
    for variant, line in resolved:
        system_qty = sys_qty.get(variant.id, {}).get("on_hand", 0)
        delta = _D(str(line.counted_qty)) - _D(str(system_qty))
        if delta == 0:
            continue
        pool = db.scalar(select(_VC).where(_VC.variant_id == variant.id))
        qty = _D(str(getattr(pool, "costed_qty", 0) or 0))
        val = _D(str(getattr(pool, "costed_value", 0) or 0))
        avg = (val / qty) if qty > 0 else _D(0)
        if avg <= 0:
            # مفيش رصيد مكلف في البركة (عربية اتسجلت من غير فاتورة توريد): بناخد سعر الشراء المسجل
            avg = _D(str(getattr(variant, "wholesale_price", 0) or 0))
        if avg <= 0:
            continue
        if delta < 0:
            shortage += (-delta) * avg
        else:
            surplus += delta * avg
    shortage = shortage.quantize(_D("0.01"))
    surplus = surplus.quantize(_D("0.01"))
    if shortage <= 0 and surplus <= 0:
        return
    company = db.get(_Company, stocktake.company_id)
    if company is not None:
        _seed(db, company)
    lines = []
    if shortage > 0:
        lines.append(_Line("5210", debit=shortage))
        lines.append(_Line("1300", credit=shortage))
    if surplus > 0:
        # مخزن لسه مفيهوش أي حركة: كل اللي اتجرد رصيد افتتاحي للمخزون — بيتقابل مع رأس المال
        # (3000) مش مع «زيادة جرد» (5210)، وإلا أول جرد كان هيطلع ربح مش حقيقي في قائمة الدخل.
        lines.append(_Line("1300", debit=surplus))
        lines.append(_Line("3000" if opening else "5210", credit=surplus))
    if len(lines) >= 2:
        _post(db, company_id=stocktake.company_id, entry_date=business_date(), lines=lines,
              source_type="stocktake", source_id=stocktake.id,
              memo=(f"رصيد افتتاحي للمخزون — جرد #{stocktake.id}" if opening and shortage <= 0
                    else f"تسوية جرد #{stocktake.id}"), user_id=getattr(user, "id", None))


def _stocktake_out(db: Session, stocktake: Stocktake) -> StocktakeOut:
    lines = db.scalars(select(StocktakeLine)
                       .where(StocktakeLine.stocktake_id == stocktake.id)
                       .order_by(StocktakeLine.id)).all()
    out = StocktakeOut.model_validate(stocktake)
    out.lines = lines
    return out


@router.get("/stocktakes", response_model=list[StocktakeOut])
def list_stocktakes(warehouse_id: int, limit: int = 100,
                    db: Session = Depends(get_db), user: User = Depends(VIEW)):
    check_warehouse_scope(db, user, "inventory.view", get_warehouse(db, warehouse_id))
    brand_ids = brand_scope(db, user, "inventory.view")
    stocktakes = db.scalars(select(Stocktake).where(Stocktake.warehouse_id == warehouse_id)
                            .order_by(Stocktake.id.desc()).limit(min(limit, 500))).all()
    out = []
    for stocktake in stocktakes:
        result = _stocktake_out(db, stocktake)
        if brand_ids is not None:
            line_brands = set(db.scalars(
                select(Product.brand_id).join(ProductVariant, ProductVariant.product_id == Product.id)
                .where(ProductVariant.id.in_([l.variant_id for l in result.lines]))))
            if not line_brands <= brand_ids:
                continue
        out.append(result)
    return out


# ---------------- overview: one read-only list for the stock screen ----------------
from datetime import date, datetime, time, timedelta, timezone  # noqa: E402
from decimal import Decimal  # noqa: E402

from sqlalchemy import func  # noqa: E402

from app.models import Category, VariantCost, Warehouse  # noqa: E402
from app.services.valuation import unit_cost  # noqa: E402


@router.get("/overview")
def stock_overview(warehouse_id: int | None = None, category_id: int | None = None, status: str = "all",
                   q: str | None = None, as_of: date | None = None, page: int = 1, page_size: int = 5,
                   tz: int | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Every (item, warehouse) pair that holds stock, with quantity, average cost and value. Nothing here
    writes. `as_of` rewinds the quantity to the end of that day using the move ledger. Cost is the
    moving average of the costed units, else the last wholesale price; no cost known means no value."""
    page_size = max(1, min(page_size, 100))
    page = max(1, page)
    wh_ids = visible_warehouse_ids(db, user, "inventory.view")
    brand_ids = brand_scope(db, user, "inventory.view")
    if warehouse_id is not None:
        check_warehouse_scope(db, user, "inventory.view", get_warehouse(db, warehouse_id))
    stmt = (select(StockBalance, ProductVariant, Product, Size.name, Color.name, Warehouse.name)
            .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
            .join(Product, Product.id == ProductVariant.product_id)
            .join(Warehouse, Warehouse.id == StockBalance.warehouse_id)
            .outerjoin(Size, Size.id == ProductVariant.size_id)
            .outerjoin(Color, Color.id == ProductVariant.color_id))
    if warehouse_id is not None:
        stmt = stmt.where(StockBalance.warehouse_id == warehouse_id)
    if wh_ids is not None:
        stmt = stmt.where(StockBalance.warehouse_id.in_(wh_ids))
    if brand_ids is not None:
        stmt = stmt.where(Product.brand_id.in_(brand_ids))
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    rows = db.execute(stmt.order_by(Product.code, ProductVariant.sku, Warehouse.name)).all()
    after: dict[tuple[int, int], Decimal] = {}
    if as_of is not None:
        # the end of that day on the shop's clock, not at UTC midnight
        end = shop_day_start_aware(as_of + timedelta(days=1), tz_offset(tz))
        for wid, vid, s in db.execute(select(StockMove.warehouse_id, StockMove.variant_id, func.sum(StockMove.qty))
                                      .where(StockMove.created_at >= end).group_by(StockMove.warehouse_id, StockMove.variant_id)):
            after[(wid, vid)] = Decimal(s or 0)
    pools = {p.variant_id: p for p in db.scalars(select(VariantCost))}
    tokens = [t for t in (q or "").lower().split() if t]
    base = []
    for b, v, p, sname, cname, wname in rows:
        qty = Decimal(b.on_hand) - after.get((b.warehouse_id, v.id), Decimal(0))
        # An empty shelf stays visible: the owner's rule is that adding an item raises the count and
        # removing one lowers it, so the list and the «عدد الأصناف» number must never hide an item.
        # The one valuation rule (app/services/valuation.py): moving average of the costed units,
        # else the wholesale price, else no cost at all. The products screen reads the same rule.
        avg = unit_cost(pools.get(v.id), v)
        # physical, promised and sellable are three different numbers and the screen shows all three.
        # available never goes below zero: after a stocktake under a held sale it reads 0 and the
        # row is flagged, instead of showing a negative nobody can act on.
        # A promise to a held sale is a live fact. The move ledger can rewind a quantity to an old
        # date, but it cannot rebuild who was promised what back then, so `reserved` is always the
        # current reserved amount and `available` is the rewound quantity minus it (never below zero).
        reserved_qty = Decimal(b.reserved or 0)
        available_qty = max(Decimal(0), qty - reserved_qty)
        base.append({"variant_id": v.id, "product_id": p.id, "name": p.name, "code": p.code, "size": sname, "color": cname,
                     "sku": v.sku, "barcode": v.barcode, "warehouse_id": b.warehouse_id, "warehouse": wname,
                     "on_hand": str(qty), "reserved": str(reserved_qty), "available": str(available_qty),
                     "min_stock": str(v.min_stock) if v.min_stock is not None else None,
                     "over_reserved": bool(reserved_qty > qty),
                     "avg_cost": str(avg) if avg is not None else None,
                     "value": str((qty * avg).quantize(Decimal("0.01"))) if avg is not None else None,
                     "has_image": bool(p.image)})

    # An item that has never been received has no balance row at all: it must still appear, at zero,
    # otherwise creating an item would not change the number on the card.
    known = {(r["variant_id"], r["warehouse_id"]) for r in base}
    wh_scope = wh_ids if wh_ids is not None else [w.id for w in db.scalars(select(Warehouse).where(Warehouse.is_active.is_(True)))]
    target_whs = [warehouse_id] if warehouse_id is not None else wh_scope[:1]
    if target_whs:
        vq = (select(ProductVariant, Product, Size.name, Color.name, Warehouse.name)
              .join(Product, Product.id == ProductVariant.product_id)
              .join(Warehouse, Warehouse.id == target_whs[0])
              .outerjoin(Size, Size.id == ProductVariant.size_id)
              .outerjoin(Color, Color.id == ProductVariant.color_id))
        if brand_ids is not None:
            vq = vq.where(Product.brand_id.in_(brand_ids))
        if category_id is not None:
            vq = vq.where(Product.category_id == category_id)
        for v, p, sname, cname, wname in db.execute(vq).all():
            if (v.id, target_whs[0]) in known:
                continue
            avg = unit_cost(pools.get(v.id), v)
            base.append({"variant_id": v.id, "product_id": p.id, "name": p.name, "code": p.code, "size": sname, "color": cname,
                         "sku": v.sku, "barcode": v.barcode, "warehouse_id": target_whs[0], "warehouse": wname,
                         "on_hand": "0", "reserved": "0", "available": "0",
                         "min_stock": str(v.min_stock) if v.min_stock is not None else None,
                         "over_reserved": False,
                         "avg_cost": str(avg) if avg is not None else None,
                         "value": "0" if avg is not None else None,
                         "has_image": bool(p.image), "no_balance": True})

    # A product created without any size/colour yet is still an item the owner counted: show it and
    # count it, so creating an item moves the number immediately.
    if target_whs:
        pq = select(Product, Warehouse.name).join(Warehouse, Warehouse.id == target_whs[0])
        if brand_ids is not None:
            pq = pq.where(Product.brand_id.in_(brand_ids))
        if category_id is not None:
            pq = pq.where(Product.category_id == category_id)
        with_variants = set(db.scalars(select(ProductVariant.product_id)))
        for p, wname in db.execute(pq).all():
            if p.id in with_variants:
                continue
            base.append({"variant_id": None, "product_id": p.id, "name": p.name, "code": p.code, "size": None, "color": None,
                         "sku": None, "barcode": None, "warehouse_id": target_whs[0], "warehouse": wname,
                         "on_hand": "0", "reserved": "0", "available": "0", "min_stock": None,
                         "over_reserved": False, "avg_cost": None, "value": None,
                         "has_image": bool(p.image), "no_variant": True})

    def hit(r) -> bool:
        if not tokens:
            return True
        hay = " ".join(str(r.get(k) or "") for k in ("name", "code", "sku", "barcode", "size", "color")).lower()
        return all(t in hay for t in tokens)

    def keep(r) -> bool:
        on_hand, avail, res = Decimal(r["on_hand"]), Decimal(r["available"]), Decimal(r["reserved"])
        if status == "available":
            return avail > 0
        if status == "out":
            return on_hand <= 0
        if status == "zero_available":      # nothing left to sell, though the shelf may hold some
            return avail <= 0
        if status == "reserved":            # anything promised to a held sale
            return res > 0
        if status == "fully_reserved":      # every piece on the shelf is promised
            return res > 0 and avail <= 0
        if status == "low_available":       # at or under its own configured minimum, still sellable
            ms = r.get("min_stock")
            return ms is not None and Decimal(ms) > 0 and Decimal(0) < on_hand <= Decimal(ms) and avail > 0
        if status == "over_reserved":       # a stocktake left less than what is promised
            return r["over_reserved"]
        return True

    out = [r for r in base if hit(r) and keep(r)]
    total_value = sum((Decimal(r["value"]) for r in base if r["value"] is not None), Decimal(0))
    # the totals come from the one calculation in app/services/quantities.py, for exactly the cut
    # this screen is showing, so they equal the products screen and the stocktake sheet
    from app.services.quantities import stock_totals
    tot = stock_totals(db,
                       warehouse_ids=([warehouse_id] if warehouse_id is not None
                                      else (sorted(wh_ids) if wh_ids is not None else None)),
                       brand_ids=brand_ids, category_id=category_id, as_of=as_of, tz=tz)
    whs = db.scalars(select(Warehouse).where(Warehouse.is_active.is_(True))).all()
    n_wh = len([w for w in whs if wh_ids is None or w.id in wh_ids])
    start = (page - 1) * page_size
    chunk = out[start:start + page_size]
    imgs = {p.id: p.image for p in db.scalars(select(Product).where(Product.id.in_([r["product_id"] for r in chunk if r["has_image"]])))} if chunk else {}
    for r in chunk:
        r["image"] = imgs.get(r["product_id"])
    # مطابقة المخزون بالدفتر: القيمة اللي فوق محسوبة من حركة التكلفة، والدفتر له رقمه على 1300.
    # لو الاتنين مختلفين، الفرق بيتعرض مع مصادره — مش بيتخفي ولا بيتظبط بالتقريب.
    from app.models import Account as _Acc, JournalEntry as _JE, JournalLine as _JL
    led = db.execute(select(func.coalesce(func.sum(_JL.debit), 0), func.coalesce(func.sum(_JL.credit), 0))
                     .join(_JE, _JE.id == _JL.entry_id).join(_Acc, _Acc.id == _JL.account_id)
                     .where(_Acc.code == "1300")).one()
    ledger_value = Decimal(str(led[0] or 0)) - Decimal(str(led[1] or 0))
    diff = (total_value - ledger_value).quantize(Decimal("0.01"))
    sources = []
    if diff != 0:
        for st_, d, c in db.execute(
                select(_JE.source_type, func.coalesce(func.sum(_JL.debit), 0), func.coalesce(func.sum(_JL.credit), 0))
                .join(_JL, _JL.entry_id == _JE.id).join(_Acc, _Acc.id == _JL.account_id)
                .where(_Acc.code == "1300").group_by(_JE.source_type)).all():
            sources.append({"source": st_, "debit": str(d), "credit": str(c)})
    return {"total": len(out), "page": page, "page_size": page_size, "rows": chunk,
            "ledger": {"account": "1300", "value": str(ledger_value.quantize(Decimal("0.01"))),
                       "cost_value": str(total_value), "difference": str(diff), "sources": sources},
            # "أصناف" is the product models, the same number on every screen; the size/colour rows are
            # "قطع" and are counted on their own. Two numbers, two names, no overlap.
            "kpis": {"total_value": str(total_value), "items": len({r["product_id"] for r in base}),
                     # "قطع" is PIECES on the shelf (a sum of quantities), never a count of size/colour
                     # rows: the card next to it shows how many can be sold, so a count of rows read as
                     # pieces could come out larger than what is available. The rows are "variants".
                     "pieces": tot["pieces"],
                     "variants": len({r["variant_id"] for r in base if r["variant_id"]}), "warehouses": n_wh,
                     "unpriced": len([r for r in base if r["value"] is None]),
                     "negative": len([r for r in base if Decimal(r["on_hand"]) < 0]),
                     "reserved": tot["reserved"],
                     "available": tot["available"],
                     "fully_reserved": len([r for r in base if Decimal(r["reserved"]) > 0 and Decimal(r["available"]) <= 0]),
                     "zero_available": len([r for r in base if Decimal(r["available"]) <= 0]),
                     "over_reserved": len([r for r in base if r["over_reserved"]])}}


@router.post("/products/{product_id}/release-reservations")
def release_product_reservations(product_id: int, warehouse_id: int, request: Request,
                                 db: Session = Depends(get_db), user: User = Depends(ADJUST)):
    """The manager's one action on «محجوز أكبر من الموجود»: give back every promise this item still
    holds in that warehouse, so the numbers stop conflicting. The held sales themselves stay; if one
    is completed later it has to find its own stock, and the refusal names what is missing."""
    from app.models import Product, ProductVariant, SalesInvoice, StockReservation
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    warehouse = get_warehouse(db, warehouse_id)
    check_warehouse_scope(db, user, "inventory.adjust", warehouse)
    rows = db.execute(
        select(StockReservation, SalesInvoice.number)
        .join(ProductVariant, ProductVariant.id == StockReservation.variant_id)
        .join(SalesInvoice, SalesInvoice.id == StockReservation.sales_invoice_id)
        .where(StockReservation.status == "held", StockReservation.warehouse_id == warehouse.id,
               ProductVariant.product_id == product.id)).all()
    released, qty = 0, Decimal(0)
    for reservation, _number in rows:
        resv.release(db, reservation)
        released += 1
        qty += Decimal(reservation.qty or 0)
    if released:
        log_audit(db, user=user, action="release_reservations", entity="products", entity_id=product.id,
                  after={"warehouse_id": warehouse.id, "released": released, "qty": str(qty),
                         "invoices": sorted({n for _r, n in rows})}, request=request)
        db.commit()
    return {"released": released, "qty": str(qty),
            "invoices": sorted({n for _r, n in rows})}


@router.get("/products/{product_id}/availability")
def product_availability(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """One product's physical, reserved and available numbers, per warehouse, with the held sales
    that own the reservations. Everything is read from the balances and the reservations table."""
    from app.models import Product, SalesInvoice, SalesInvoiceLine, StockReservation
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    wh_ids = visible_warehouse_ids(db, user, "inventory.view")
    brand_ids = brand_scope(db, user, "inventory.view")
    if brand_ids is not None and product.brand_id not in brand_ids:
        raise HTTPException(403, "This product's brand is outside your scope")
    rows = db.execute(
        select(Warehouse.id, Warehouse.name, func.coalesce(StockBalance.on_hand, 0),
               func.coalesce(StockBalance.reserved, 0), ProductVariant.min_stock)
        .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
        .join(Warehouse, Warehouse.id == StockBalance.warehouse_id)
        .where(ProductVariant.product_id == product.id)).all()
    warehouses, tot_on, tot_res = [], Decimal(0), Decimal(0)
    for wid, wname, on_hand, reserved, vmin in rows:
        if wh_ids is not None and wid not in wh_ids:
            continue
        on_hand, reserved = Decimal(on_hand or 0), Decimal(reserved or 0)
        tot_on += on_hand
        tot_res += reserved
        warehouses.append({"warehouse_id": wid, "warehouse": wname, "on_hand": str(on_hand),
                           "reserved": str(reserved), "available": str(max(Decimal(0), on_hand - reserved)),
                           "over_reserved": bool(reserved > on_hand),
                           "min_stock": str(vmin) if vmin is not None else None})
    held = db.execute(
        select(SalesInvoice.number, SalesInvoice.created_at, StockReservation.qty,
               ProductVariant.sku, Warehouse.name)
        .join(StockReservation, StockReservation.sales_invoice_id == SalesInvoice.id)
        .join(ProductVariant, ProductVariant.id == StockReservation.variant_id)
        .join(Warehouse, Warehouse.id == StockReservation.warehouse_id)
        .where(StockReservation.status == "held", ProductVariant.product_id == product.id)
        .order_by(SalesInvoice.id)).all()
    held_sales = []
    for number, created_at, qty, sku, wname in held:
        held_sales.append({"number": number, "created_at": created_at.isoformat() if created_at else None,
                           "qty": str(Decimal(qty or 0)), "sku": sku, "warehouse": wname})
    return {"product_id": product.id, "name": product.name,
            "totals": {"on_hand": str(tot_on), "reserved": str(tot_res),
                       "available": str(max(Decimal(0), tot_on - tot_res)),
                       "over_reserved": bool(tot_res > tot_on)},
            "warehouses": warehouses, "held_sales": held_sales}
