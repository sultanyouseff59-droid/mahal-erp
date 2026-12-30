"""Phase 2D sales API: POS invoices. Posting an invoice deducts stock through the shared
ledger (kind 'sale') in the same transaction: no stock, no sale, and money, units and the
audit log always agree. Invoice numbers are sequential per company under a company row
lock, so concurrent posts cannot duplicate or skip under contention."""
import json
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import ConfigDict, BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import (Brand, Category, Color, Company, Customer, JournalEntry, Product, ProductVariant, SalesInvoice,
                        SalesInvoiceLine, SalesPayment, Size, StockBalance, StockReservation, User, Warehouse)
from app.schemas.sales import (CatalogProduct, CatalogVariant, InvoiceCreate, InvoiceOut, SaleLineOut,
                               ScanLookup, TenderIn)
from app.core.timeutil import business_date
from app.services.access import has_permission
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import money, post_entry
from app.services.posting import ZERO, allocate, resolve_tenders, sale_lines
from app.services import reservations as resv
from app.services.stock import (ensure_variant_active, apply_move, brand_scope, check_variant_scope, consume_cost_pool,
                                check_warehouse_scope, get_warehouse, resolve_variant,
                                visible_warehouse_ids)

router = APIRouter(prefix="/sales", tags=["sales"])

VIEW = require_permission("sales.view")
CREATE = require_permission("sales.create")

TWO_PLACES = Decimal("0.01")


def _money(x: Decimal) -> Decimal:
    return x.quantize(TWO_PLACES)


def _tradein_products(db: Session, product_ids) -> set[int]:
    """عربيات دخلت استبدال: تكلفتها في ١٣٢٠ مش ١٣٠٠ — والتكلفة بتتخصم من نفس الحساب لما تتباع."""
    from app.models import CarTradeIn
    ids = [i for i in product_ids if i]
    if not ids:
        return set()
    return {int(i) for i in db.scalars(select(CarTradeIn.tradein_product_id)
                                       .where(CarTradeIn.tradein_product_id.in_(ids))).all()}


def _invoices_out(db: Session, invoices: list[SalesInvoice]) -> list[InvoiceOut]:
    """نسخة مجمّعة من _invoice_out: 4 استعلامات لكل الصفحة بدل 4 لكل فاتورة.
    شاشة الفواتير كانت بتعمل ~600 استعلام على 200 فاتورة (7000 مللي)."""
    if not invoices:
        return []
    ids = [i.id for i in invoices]
    lines_by: dict[int, list] = {}
    for ln in db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id.in_(ids))
                         .order_by(SalesInvoiceLine.id)):
        lines_by.setdefault(ln.invoice_id, []).append(ln)
    pays_by: dict[int, list] = {}
    paid_by: dict[int, Decimal] = {}
    for p in db.scalars(select(SalesPayment).where(SalesPayment.invoice_id.in_(ids)).order_by(SalesPayment.id)):
        pays_by.setdefault(p.invoice_id, []).append(p)
        paid_by[p.invoice_id] = paid_by.get(p.invoice_id, Decimal(0)) + p.amount
    # المرتجع بيقلّل الفاتورة: المدفوع المعروض = المدفوعات − النقدي اللي رجع للعميل،
    # والمتبقي على (إجمالي الفاتورة − إجمالي المرتجع) ناقص المدفوع الصافي. نفس قاعدة ملف العميل.
    from app.models import SalesReturn
    refund_by: dict[int, Decimal] = {}
    cashback_by: dict[int, Decimal] = {}
    for iid, refund_total, cash_back in db.execute(
            select(SalesReturn.invoice_id, func.coalesce(func.sum(SalesReturn.refund_total), 0),
                   func.coalesce(func.sum(func.coalesce(SalesReturn.cash_refunded, 0)), 0))
            .where(SalesReturn.invoice_id.in_(ids)).group_by(SalesReturn.invoice_id)).all():
        refund_by[iid] = Decimal(str(refund_total or 0))
        cashback_by[iid] = Decimal(str(cash_back or 0))
    # الاستبدال سداد: قيمة عربية العميل بتقفل جزء من الفاتورة زي الكاش بالحرف.
    # من غيرها الفاتورة كانت بتفضل تقول «آجل 550,000» والعميل مش عليه حاجة.
    from app.services.tradein import settled_map
    tradein_by = settled_map(db, ids)
    seller_ids = {i.created_by_id for i in invoices if i.created_by_id}
    # الموظف المسؤول: نفس قاعدة _invoice_out — المحفوظ، وإلا اللي أنشأ الفاتورة
    sp_ids = {i.salesperson_id for i in invoices if getattr(i, "salesperson_id", None)}
    sp_users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(sp_ids | seller_ids)))} if (sp_ids or seller_ids) else {}
    sellers = {u.id: u for u in db.scalars(select(User).where(User.id.in_(seller_ids)))} if seller_ids else {}
    missing = {i.customer_id for i in invoices if i.customer_id and not (i.customer_name or "").strip()}
    cname = {c.id: c.name for c in db.scalars(select(Customer).where(Customer.id.in_(missing)))} if missing else {}
    out: list[InvoiceOut] = []
    for inv in invoices:
        row = InvoiceOut.model_validate(inv)
        row.lines = lines_by.get(inv.id, [])
        row.payments = pays_by.get(inv.id, [])
        row.refunded = refund_by.get(inv.id, Decimal(0))
        row.amount_paid = paid_by.get(inv.id, Decimal(0)) - cashback_by.get(inv.id, Decimal(0))
        row.tradein_settled = tradein_by.get(inv.id, Decimal(0))
        _net_total = inv.total - refund_by.get(inv.id, Decimal(0))
        row.balance_due = max(Decimal(0), _net_total - row.amount_paid - row.tradein_settled)
        seller = sellers.get(inv.created_by_id) if inv.created_by_id else None
        if seller is not None:
            row.sold_by_name = seller.full_name or seller.username
            row.sold_by_role = seller.username if (seller.full_name and seller.username != seller.full_name) else None
        _sp_id = getattr(inv, "salesperson_id", None) or inv.created_by_id
        row.salesperson_id = _sp_id
        _sp_name = (getattr(inv, "salesperson_name", None) or "").strip()
        if not _sp_name and _sp_id in sp_users:
            _u = sp_users[_sp_id]
            _sp_name = _u.full_name or _u.username
        row.salesperson_name = _sp_name or None
        if not (row.customer_name or "").strip() and inv.customer_id:
            row.customer_name = cname.get(inv.customer_id)
        out.append(row)
    return out


def _invoice_out(db: Session, invoice: SalesInvoice) -> InvoiceOut:
    lines = db.scalars(select(SalesInvoiceLine)
                       .where(SalesInvoiceLine.invoice_id == invoice.id)
                       .order_by(SalesInvoiceLine.id)).all()
    out = InvoiceOut.model_validate(invoice)
    out.lines = lines
    pays = db.scalars(select(SalesPayment).where(SalesPayment.invoice_id == invoice.id)
                      .order_by(SalesPayment.id)).all()
    out.payments = pays
    # نفس حساب القايمة: المدفوع الصافي بعد النقدي اللي رجع، والمتبقي على صافي الفاتورة بعد المرتجع
    from app.models import SalesReturn
    _refund, _back = db.execute(
        select(func.coalesce(func.sum(SalesReturn.refund_total), 0),
               func.coalesce(func.sum(func.coalesce(SalesReturn.cash_refunded, 0)), 0))
        .where(SalesReturn.invoice_id == invoice.id)).one()
    out.refunded = Decimal(str(_refund or 0))
    out.amount_paid = sum((p.amount for p in pays), Decimal(0)) - Decimal(str(_back or 0))
    from app.services.tradein import settled_for
    out.tradein_settled = settled_for(db, invoice.id)
    out.balance_due = max(Decimal(0), (invoice.total - out.refunded) - out.amount_paid - out.tradein_settled)
    # who rang it up: the invoices screen shows the cashier so a sale can be traced to a person
    seller = db.get(User, invoice.created_by_id) if invoice.created_by_id else None
    if seller is not None:
        out.sold_by_name = seller.full_name or seller.username
        out.sold_by_role = seller.username if (seller.full_name and seller.username != seller.full_name) else None
    # الموظف المسؤول: المحفوظ على الفاتورة، وإلا اللي أنشأها (الصفوف القديمة)
    from app.services import salesperson as sp_svc
    out.salesperson_id = sp_svc.effective_id(getattr(invoice, "salesperson_id", None), invoice.created_by_id)
    out.salesperson_name = sp_svc.name_for(db, getattr(invoice, "salesperson_id", None),
                                           getattr(invoice, "salesperson_name", None), invoice.created_by_id)
    # اسم العميل من ملفه لو الفاتورة محفوظة بالـid بس — الشاشات بتعرض «-» غير كده
    if not (out.customer_name or "").strip() and invoice.customer_id:
        buyer = db.get(Customer, invoice.customer_id)
        if buyer is not None:
            out.customer_name = buyer.name
    return out


CATALOG_MAX_VARIANTS = 50000


@router.get("/catalog", response_model=list[CatalogProduct])
def pos_catalog(warehouse_id: int, q: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Product cards for the POS screen: active products and variants only, limited to the
    caller's brand scope and the chosen warehouse's scope. Optional q filters by name/sku/barcode.
    The cap is a safety net (it used to be 2000 and silently dropped the rest of the alphabet)."""
    check_warehouse_scope(db, user, "sales.view", get_warehouse(db, warehouse_id))
    brand_ids = brand_scope(db, user, "sales.view")
    stmt = (select(ProductVariant, Product, Brand.name, Category.name, Size.name, Color.name,
                   StockBalance.on_hand)
            .join(Product, Product.id == ProductVariant.product_id)
            .join(Brand, Brand.id == Product.brand_id)
            .outerjoin(Category, Category.id == Product.category_id)
            .outerjoin(Size, Size.id == ProductVariant.size_id)
            .outerjoin(Color, Color.id == ProductVariant.color_id)
            .outerjoin(StockBalance, (StockBalance.variant_id == ProductVariant.id)
                       & (StockBalance.warehouse_id == warehouse_id))
            .where(Product.is_active.is_(True), ProductVariant.is_active.is_(True))
            .order_by(Product.name, ProductVariant.sku).limit(CATALOG_MAX_VARIANTS))
    if brand_ids is not None:
        stmt = stmt.where(Product.brand_id.in_(brand_ids))
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Product.name).like(like), func.lower(ProductVariant.sku).like(like),
                              ProductVariant.barcode.like(like)))
    from app.api.purchases import cost_right
    show_cost = cost_right(db, user)
    cards: dict[int, CatalogProduct] = {}
    for v, p, bname, cname, sname, colname, on_hand in db.execute(stmt).all():
        card = cards.get(p.id)
        if card is None:
            card = cards[p.id] = CatalogProduct(
                product_id=p.id, code=p.code, name=p.name, brand_id=p.brand_id, brand_name=bname,
                category_id=p.category_id, category_name=cname, image=p.image, variants=[])
        card.variants.append(CatalogVariant(
            variant_id=v.id, sku=v.sku, barcode=v.barcode, size_name=sname, color_name=colname,
            retail_price=v.retail_price, min_price=v.min_price,
            wholesale_price=v.wholesale_price if show_cost else None, on_hand=on_hand or 0))
    return list(cards.values())


@router.get("/lookup", response_model=ScanLookup)
def lookup_barcode(barcode: str, warehouse_id: int, db: Session = Depends(get_db),
                   user: User = Depends(VIEW)):
    check_warehouse_scope(db, user, "sales.view", get_warehouse(db, warehouse_id))
    row = (db.execute(select(ProductVariant, Product, Size.name, Color.name)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .outerjoin(Size, Size.id == ProductVariant.size_id)
                      .outerjoin(Color, Color.id == ProductVariant.color_id)
                      .where(ProductVariant.barcode == barcode.strip()))
           .first())
    if row is None:
        raise HTTPException(404, "No product has this barcode")
    variant, product, size_name, color_name = row
    brand_ids = brand_scope(db, user, "sales.view")
    if brand_ids is not None and product.brand_id not in brand_ids:
        raise HTTPException(404, "No product has this barcode")  # out of scope = invisible
    on_hand = db.scalar(select(StockBalance.on_hand).where(
        StockBalance.warehouse_id == warehouse_id, StockBalance.variant_id == variant.id)) or 0
    return ScanLookup(variant_id=variant.id, sku=variant.sku, barcode=variant.barcode,
                      product_name=product.name, size_name=size_name, color_name=color_name,
                      retail_price=variant.retail_price, on_hand=on_hand)


def _car_sale_guard(db: Session, resolved, confirm_loss: bool = False, warnings: list | None = None) -> None:
    """ضوابط البيع قبل أي قيد: العربية لازم تكون متاحة، والسعر ما ينزلش تحت تكلفتها الحقيقية.

    الحالة بتتمنع لأن عربية «مباعة» أو «محجوزة لحد تاني» أو «في الفحص» مش ملك للمعرض يبيعها،
    والتكلفة بتتحسب زي ملف العربية بالظبط (سعر الشراء + المصاريف المرسملة)، عشان السعر اللي
    بيتقال للعميل ما يطلعش خسارة مش محسوبة.
    """
    from app.models import CarDetail, CarExpense
    for variant, line in resolved:
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == variant.product_id))
        if detail is None:
            continue
        # «تحت الشراء» حالة عادية لأي عربية مسجلة لسه، والبيع منها مسموح. اللي بيتمنع:
        # مباعة، محجوزة لحد تاني، في الورشة/الفحص، أو مرتجعة.
        # أي حالة عربية بتتطبّع للكود الرسمي قبل الفحص: العربية كانت بتتحفظ بنص عربي
        # («جاهزة للبيع») فالبيع كان بيرفضها برسالة «حالتها جاهزة للبيع — مش جاهزة للبيع».
        from app.api.cars import normalize_status
        status = (normalize_status(detail.status) or "ready").strip().lower()
        # «ready» هي الحالة الرسمية بعد توحيد الحالات (0086)، وكانت ناقصة هنا فالعربية
        # الجاهزة كانت بتترفض في الفاتورة برسالة «حالتها ready — مش جاهزة للبيع».
        if status not in ("ready", "available", "under_purchase", "available_for_sale", ""):
            label = {"sold": "مباعة", "reserved": "محجوزة", "service": "في الفحص أو الورشة",
                     "repair": "في الفحص أو الورشة", "job": "في الفحص أو الورشة",
                     "hold": "محجوزة", "returned": "مرتجعة", "under_purchase": "تحت الشراء"}.get(status, status)
            raise HTTPException(422, f"العربية «{detail.brand_text or ''} {detail.model or ''}» حالتها {label} — "
                                     "مش جاهزة للبيع. غيّر حالتها من ملف العربية الأول.")
        price = money(Decimal(str(line.unit_price)))
        purchase = float(detail.purchase_price or 0)
        extras = float(db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                                 .where(CarExpense.product_id == variant.product_id,
                                        CarExpense.capitalised.is_(True))) or 0)
        floor = money(Decimal(str(round(purchase + extras, 2))))
        if floor > 0 and price < floor:
            # البيع بخسارة قرار صاحب المعرض، مش غلطة نمنعها: بنسأله مرة، ولو أكّد الفاتورة
            # بتتكتب والخسارة بتظهر في تقارير الربح زي أي بيع.
            loss = money(floor - price)
            msg = (f"البيع بأقل من التكلفة: سعر البيع {price} أقل من تكلفة العربية {floor} — "
                   f"خسارة {loss}. تكمّل؟")
            if not confirm_loss:
                raise HTTPException(409, msg)
            warnings.append(msg)


@router.post("/invoices", response_model=InvoiceOut, status_code=201)
def post_invoice(data: InvoiceCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(CREATE),
                 idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key")):
    warehouse = get_warehouse(db, data.warehouse_id)
    check_warehouse_scope(db, user, "sales.create", warehouse)
    # فاتورة من غير سطور مش بيع: بترجع 422 قبل أي صف يتكتب، فمفيش فاتورة بإجمالي صفر
    # بتتسجل وتظهر للعميل في «الفواتير».
    if not data.lines:
        raise HTTPException(422, "الفاتورة لازم يكون فيها صنف واحد على الأقل")
    brand_ids = brand_scope(db, user, "sales.create")
    seen: set[int] = set()
    resolved = []
    for line in data.lines:
        variant = resolve_variant(db, line.variant_id, line.barcode)
        if variant.id in seen:
            raise HTTPException(422, "نفس الصنف مكرر في أكتر من سطر — اجمعهم في سطر واحد")
        seen.add(variant.id)
        check_variant_scope(db, user, variant, brand_ids)
        ensure_variant_active(db, variant)
        if Decimal(line.qty) != Decimal(line.qty).to_integral_value():
            raise HTTPException(422, "qty must be a whole number: a shop sells whole pieces")
        resolved.append((variant, line))

    # A double click, a retry or a second cashier must never become a second sale: the till sends
    # one key per cart, and a key it already used returns the invoice that was already saved.
    # لما الدالة بتتنادى من كود تاني (زي الاستبدال) مش من HTTP، الـidempotency_key بيبقى
    # كائن Header مش نص — وده كان بيرمي AttributeError وبيوقّع الاستبدال بـ500.
    raw_key = idempotency_key if isinstance(idempotency_key, str) else None
    key = (raw_key or "").strip()[:64] or None
    if key:
        already = db.scalar(select(SalesInvoice).where(SalesInvoice.company_id == warehouse.company_id,
                                                       SalesInvoice.client_key == key))
        if already is not None:
            out = _invoice_out(db, already)
            out.already_saved = True
            return out

    # The shop's price floor. Below it is a manager decision, not a cashier one.
    below = [(v, l) for v, l in resolved
             if v.min_price is not None and Decimal(v.min_price) > 0
             and Decimal(l.unit_price) < Decimal(v.min_price)]
    warnings: list[str] = []
    if below and not has_permission(db, user, "sales.sell_below_min"):
        v, l = below[0]
        raise HTTPException(422, f"The price {_money(l.unit_price)} is below the minimum price "
                                  f"{_money(v.min_price)} for {v.sku}; only a manager can sell below the minimum price")
    for v, l in below:
        warnings.append(f"بيع تحت أقل سعر: {v.sku} بـ {_money(l.unit_price)} وأقل سعر {_money(v.min_price)}")

    # ضوابط بيع العربية: ممنوع بيع عربية مش جاهزة، والبيع تحت التكلفة بس بعد تأكيد صريح.
    _car_sale_guard(db, resolved, bool(getattr(data, "confirm_loss", False)), warnings)

    customer = None
    if data.customer_id is not None:
        customer = db.get(Customer, data.customer_id)
        if customer is None or not customer.is_active or customer.company_id != warehouse.company_id:
            raise HTTPException(422, "العميل اللي اخترته مش موجود أو موقوف — اختار عميل تاني")

    company = db.scalar(select(Company).where(Company.id == warehouse.company_id).with_for_update())
    # The number is allocated and the row inserted in one savepoint, retried on a collision: ten
    # tills posting at once get ten different numbers and none of them errors.
    # البياع: اللي اختاره المستخدم بنفسه، وإلا المستخدم اللي داخل (قرار صاحب المحل)
    from app.services import salesperson as sp_svc
    _sp_id, _sp_name = sp_svc.resolve(db, user, getattr(data, "salesperson_id", None),
                                      getattr(data, "salesperson_name", None))
    invoice = None
    for _attempt in range(30):
        seq = db.scalar(select(func.count(SalesInvoice.id))
                        .where(SalesInvoice.company_id == company.id)) + 1
        candidate = SalesInvoice(company_id=company.id, number=f"INV-{seq:06d}", warehouse_id=warehouse.id,
                                 customer_name=data.customer_name or (customer.name if customer else None),
                                 customer_id=customer.id if customer else None, discount=_money(data.discount),
                                 discount_pct=data.discount_pct, due_date=data.due_date,
                                 remind_every_days=data.remind_every_days, total=0, note=data.note,
                                 created_by_id=user.id, client_key=key,
                                 salesperson_id=_sp_id, salesperson_name=_sp_name,
                                 created_at=datetime.now(timezone.utc))
        sp = db.begin_nested()
        try:
            db.add(candidate)
            db.flush()
            # مهم: مفيش commit للـsavepoint هنا. في SQLAlchemy 2.0 الـsavepoint بيفتح المعاملة
            # الأصلية لو مش مفتوحة، وsp.commit() بيقفلها — يعني رقم الفاتورة كان بيتحفظ للأبد
            # قبل التحقق من السطور والمخزون، وده اللي كان بيسيب فاتورة بإجمالي صفر لما البيع يفشل.
            # الـsavepoint بيفضل مفتوح لحد الـcommit الأخير.
            invoice = candidate
            break
        except IntegrityError:
            sp.rollback()
            if key:
                dup = db.scalar(select(SalesInvoice).where(SalesInvoice.company_id == company.id,
                                                           SalesInvoice.client_key == key))
                if dup is not None:
                    out = _invoice_out(db, dup)
                    out.already_saved = True
                    return out
            continue
    if invoice is None:
        raise HTTPException(409, "Could not save the invoice; please retry")
    db.refresh(invoice)
    number = invoice.number

    subtotal = Decimal(0)
    gross_by_brand: dict[int, Decimal] = {}
    cogs_by_brand: dict[int, Decimal] = {}
    cogs_used_by_brand: dict[int, Decimal] = {}
    _tradein_pids = _tradein_products(db, {v.product_id for v, _l in resolved})
    for variant, line in resolved:
        line_total = _money(line.qty * line.unit_price)
        if data.hold:
            # Nothing leaves the shelf yet: the line is written and its quantity reserved.
            row = SalesInvoiceLine(invoice_id=invoice.id, variant_id=variant.id, qty=line.qty,
                                   unit_price=_money(line.unit_price), unit_cost=None, costed_qty=0,
                                   line_total=line_total, move_id=None,
                                   list_price=_money(line.list_price) if line.list_price is not None and line.list_price > line.unit_price else None,
                                   discount_amount=_money((line.list_price - line.unit_price) * line.qty) if line.list_price is not None and line.list_price > line.unit_price else 0,
                                   discount_pct=line.discount_pct if line.list_price is not None and line.list_price > line.unit_price else None,
                                   type_fields=json.dumps(line.type_fields, ensure_ascii=False) if line.type_fields else None)
            flush_or_409(db, row)
            resv.reserve_line(db, warehouse=warehouse, variant=variant, qty=line.qty,
                              invoice=invoice, line=row)
            subtotal += line_total
            continue
        # a walk-in sale may not take units that a held sale has promised to someone else
        resv.ensure_available(db, warehouse, variant, line.qty)
        move, _ = apply_move(db, warehouse, variant, "sale", -line.qty, user,
                             f"invoice {number}")
        subtotal += line_total
        costed, unit_cost = consume_cost_pool(db, variant.id, line.qty)
        brand_id = db.get(Product, variant.product_id).brand_id
        gross_by_brand[brand_id] = gross_by_brand.get(brand_id, ZERO) + line_total
        if unit_cost is not None:
            _bucket = cogs_used_by_brand if variant.product_id in _tradein_pids else cogs_by_brand
            _bucket[brand_id] = _bucket.get(brand_id, ZERO) + _money(costed * unit_cost)
        flush_or_409(db, SalesInvoiceLine(invoice_id=invoice.id, variant_id=variant.id,
                                          qty=line.qty, unit_price=_money(line.unit_price),
                                          unit_cost=_money(unit_cost) if unit_cost is not None else None,
                                          costed_qty=costed,
                                          line_total=line_total, move_id=move.id,
                                          list_price=_money(line.list_price) if line.list_price is not None and line.list_price > line.unit_price else None,
                                          discount_amount=_money((line.list_price - line.unit_price) * line.qty) if line.list_price is not None and line.list_price > line.unit_price else 0,
                                          discount_pct=line.discount_pct if line.list_price is not None and line.list_price > line.unit_price else None,
                                          type_fields=json.dumps(line.type_fields, ensure_ascii=False) if line.type_fields else None))
    if invoice.discount > subtotal:
        db.rollback()
        raise HTTPException(422, "الخصم أكبر من إجمالي الفاتورة")
    invoice.total = _money(subtotal - invoice.discount)
    if data.hold:
        invoice.status = "held"
        invoice.held_at = datetime.now(timezone.utc)
        flush_or_409(db, invoice)
        log_audit(db, user=user, action="hold", entity="sales_invoices", entity_id=invoice.id,
                  after=snapshot(invoice), request=request)
        db.commit()
        out = _invoice_out(db, invoice)
        out.warnings = warnings
        return out
    flush_or_409(db, invoice)
    try:
        tenders, unpaid = resolve_tenders(db, company.id, data.payments, invoice.total)
    except HTTPException:
        db.rollback()  # nothing of this document survives a refused payment
        raise
    if unpaid > 0 and customer is None:
        db.rollback()
        if data.payments:
            # دفع أقل من الإجمالي: المشكلة في المبلغ اللي اتقبض، مش في العميل
            raise HTTPException(422, f"المدفوع أقل من إجمالي الفاتورة بـ {unpaid} — كمّل المبلغ أو اختار عميل للباقي")
        raise HTTPException(422, "البيع الآجل أو المدفوع جزء منه محتاج عميل — اختار العميل من قايمة العملاء الأول")
    # إقفال الوردية مفعّل وفيه وردية مفتوحة: النقدي بيتحط في درج الكاشير لحد الإقفال
    from app.services import shift as shift_svc
    _drawer = shift_svc.drawer_account(db, company_id=company.id, cashier_id=user.id)
    if _drawer:
        _shift = shift_svc.current_shift(db, company_id=company.id, cashier_id=user.id)
        if _shift is not None:
            invoice.shift_id = _shift.id
            for _t in tenders:
                if _t[0].code == "cash":
                    _t.account_id = _drawer
                    _t.cashier_id = user.id
    for tender in tenders:
        method, amount = tender
        flush_or_409(db, SalesPayment(invoice_id=invoice.id, method_id=method.id, amount=amount,
                                      wallet_id=tender.wallet_id, created_at=datetime.now(timezone.utc)))
    # ضريبة المبيعات لو مفعّلة: بتتجزّأ من الإجمالي (الأسعار شاملة) وبتترحّل على حسابها.
    from app.api.accounting_ext import tax_cfg
    _net, _tax = tax_cfg(db).split(invoice.total)
    if hasattr(invoice, "tax_total"):
        invoice.tax_total = _tax
    revenue_by_brand = allocate(_net, gross_by_brand)
    entry_lines = sale_lines(revenue_by_brand=revenue_by_brand, cogs_by_brand=cogs_by_brand,
                             cogs_used_by_brand=cogs_used_by_brand,
                             tenders=tenders, unpaid=unpaid, customer_id=invoice.customer_id, tax=_tax)
    # A free giveaway with no cost moves no money, so there is nothing to post. Posting an empty
    # entry used to refuse the whole sale with an accounting message nobody at the till understood.
    if len([l for l in entry_lines if money(l.debit) > 0 or money(l.credit) > 0]) >= 2:
        post_entry(db, company_id=company.id, entry_date=business_date(),
                   lines=entry_lines,
                   source_type="sales_invoice", source_id=invoice.id, memo=f"فاتورة بيع {number}" + (f" — {_sp_name}" if _sp_name else ""), user_id=user.id)
    # عربية اتباعت من شاشة الكاشير (مسح باركود): تتقفل «مباعة» ويتعملها عقد بيع زي أي بيع عربية
    from app.api.cars import car_sold_from_invoice
    car_sold_from_invoice(db, invoice, user)
    log_audit(db, user=user, action="create", entity="sales_invoices", entity_id=invoice.id,
              after=snapshot(invoice), request=request)
    db.commit()
    out = _invoice_out(db, invoice)
    out.warnings = warnings
    return out


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(warehouse_id: int | None = None, status: str | None = None, limit: int = 100,
                  salesperson_id: int | None = None,
                  db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(SalesInvoice).order_by(SalesInvoice.id.desc()).limit(min(limit, 500))
    if salesperson_id is not None:
        # نفس خانة البياع: الموظف المسؤول، وإلا اللي أنشأ البيعة (البيوعات القديمة)
        stmt = stmt.where(func.coalesce(SalesInvoice.salesperson_id, SalesInvoice.created_by_id) == salesperson_id)
    if status in ("held", "posted", "voided"):
        stmt = stmt.where(SalesInvoice.status == status)
    if warehouse_id is not None:
        check_warehouse_scope(db, user, "sales.view", get_warehouse(db, warehouse_id))
        stmt = stmt.where(SalesInvoice.warehouse_id == warehouse_id)
    invoices = db.scalars(stmt).all()
    wh_ids = visible_warehouse_ids(db, user, "sales.view")
    brand_ids = brand_scope(db, user, "sales.view")
    out = []
    for invoice, result in zip(invoices, _invoices_out(db, invoices)):
        if wh_ids is not None and invoice.warehouse_id not in wh_ids:
            continue
        if brand_ids is not None:
            line_brands = set(db.scalars(
                select(Product.brand_id).join(ProductVariant, ProductVariant.product_id == Product.id)
                .where(ProductVariant.id.in_([l.variant_id for l in result.lines]))))
            if not line_brands <= brand_ids:
                continue
        out.append(result)
    return out


@router.get("/invoices/{invoice_id}/contract")
def invoice_contract(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """عقد البيع المرتبط بفاتورة، بصلاحية الفواتير. شاشة طباعة الفاتورة كانت بتنادي مسار
    السيارات (403) فالاستبدال ما كانش بيظهر وسطر الدفع ناقص."""
    from app.models.cars import CarSaleContract
    from app.api.cars import _contract_out
    row = db.scalar(select(CarSaleContract).where(CarSaleContract.sale_invoice_id == invoice_id)
                    .order_by(CarSaleContract.id.desc()))
    if row is None:
        raise HTTPException(404, "مفيش عقد على الفاتورة دي")
    return _contract_out(row)


@router.get("/contracts-map")
def contracts_map(limit: int = 2000, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """خريطة فاتورة → عقد بيع، لشاشة الفواتير: بتعرض «عقد البيع» بدل «طباعة» للفواتير اللي وراها عقد.
    كانت الشاشة بتنادي /cars/sale-contracts (صلاحية السيارات) وبتاخد 403 في البروفايلات التانية،
    فكانت بتعمل نداء فاشل مع كل فتحة للشاشة. النداء ده صلاحيته صلاحية الفواتير نفسها."""
    from app.models.cars import CarSaleContract
    rows = db.execute(select(CarSaleContract.sale_invoice_id, CarSaleContract.id)
                      .where(CarSaleContract.sale_invoice_id.is_not(None))
                      .order_by(CarSaleContract.id.desc()).limit(min(max(limit, 1), 5000))).all()
    return {"contracts": [{"sale_invoice_id": inv_id, "id": cid} for inv_id, cid in rows]}


@router.get("/invoices/next-number")
def next_invoice_number(warehouse_id: int | None = None, db: Session = Depends(get_db),
                        user: User = Depends(VIEW)):
    """The number the next saved invoice will get, so the till never shows a number it invented."""
    company_id = None
    if warehouse_id is not None:
        company_id = get_warehouse(db, warehouse_id).company_id
    if company_id is None:
        company_id = db.scalar(select(Company.id).order_by(Company.id))
    seq = db.scalar(select(func.count(SalesInvoice.id)).where(SalesInvoice.company_id == company_id)) + 1
    return {"number": f"INV-{seq:06d}"}


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    invoice = db.get(SalesInvoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    wh_ids = visible_warehouse_ids(db, user, "sales.view")
    if wh_ids is not None and invoice.warehouse_id not in wh_ids:
        raise HTTPException(404, "Invoice not found")  # out of scope = invisible
    result = _invoice_out(db, invoice)
    brand_ids = brand_scope(db, user, "sales.view")
    if brand_ids is not None:
        line_brands = set(db.scalars(
            select(Product.brand_id).join(ProductVariant, ProductVariant.product_id == Product.id)
            .where(ProductVariant.id.in_([l.variant_id for l in result.lines]))))
        if not line_brands <= brand_ids:
            raise HTTPException(404, "Invoice not found")
    return result


class HeldPostIn(BaseModel):
    """Completing a held sale: the money and the credit terms are decided now, the pieces were
    already promised when it was held."""
    payments: list[TenderIn] | None = Field(default=None, max_length=10)
    discount: Decimal | None = Field(default=None, ge=0, le=999999999.99)
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100)
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=200)
    due_date: date | None = None
    remind_every_days: int | None = Field(default=None, ge=1, le=365)
    note: str | None = Field(default=None, max_length=500)
    # Partial fulfilment: {line_id: qty}. Whatever is not fulfilled stays held, on its own document,
    # with its reservation intact, so the rest of the promise is not lost.
    quantities: dict[str, Decimal] | None = None


def _held_invoice(db: Session, invoice_id: int, user: User) -> tuple[SalesInvoice, Warehouse]:
    invoice = db.scalar(select(SalesInvoice).where(SalesInvoice.id == invoice_id).with_for_update())
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    warehouse = get_warehouse(db, invoice.warehouse_id)
    check_warehouse_scope(db, user, "sales.create", warehouse)
    return invoice, warehouse


@router.post("/invoices/{invoice_id}/post", response_model=InvoiceOut)
def post_held_invoice(invoice_id: int, data: HeldPostIn, request: Request,
                      db: Session = Depends(get_db), user: User = Depends(CREATE)):
    """Turn a held sale into a real one: its reservations become stock moves and it hits the ledger."""
    invoice, warehouse = _held_invoice(db, invoice_id, user)
    if invoice.status == "posted":
        raise HTTPException(409, "This sale is already completed")
    if invoice.status == "voided":
        raise HTTPException(409, "This sale was cancelled, so it cannot be completed")
    lines = db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == invoice.id)
                       .order_by(SalesInvoiceLine.id)).all()
    if not lines:
        raise HTTPException(409, "This held sale has no lines")
    if data.customer_id is not None:
        customer = db.get(Customer, data.customer_id)
        if customer is None or not customer.is_active or customer.company_id != invoice.company_id:
            raise HTTPException(422, "العميل اللي اخترته مش موجود أو موقوف — اختار عميل تاني")
        invoice.customer_id = customer.id
        invoice.customer_name = data.customer_name or customer.name
    elif data.customer_name is not None:
        invoice.customer_name = data.customer_name
    if data.discount is not None:
        invoice.discount = _money(data.discount)
    if data.discount_pct is not None:
        invoice.discount_pct = data.discount_pct
    if data.due_date is not None:
        invoice.due_date = data.due_date
    if data.remind_every_days is not None:
        invoice.remind_every_days = data.remind_every_days
    if data.note is not None:
        invoice.note = data.note

    # ---- partial fulfilment: post part of a line, keep the rest held and reserved
    if data.quantities:
        wanted = {int(k): Decimal(str(v)) for k, v in data.quantities.items() if str(k).isdigit()}
        remainder = None
        for line in lines:
            want = wanted.get(line.id, Decimal(line.qty))
            if want < 0 or want > Decimal(line.qty):
                raise HTTPException(422, "الكمية المطلوب ترحيلها أكبر من الكمية المحجوزة")
            if want == Decimal(line.qty):
                continue
            if remainder is None:
                seq = db.scalar(select(func.count(SalesInvoice.id))
                                .where(SalesInvoice.company_id == invoice.company_id)) + 1
                remainder = SalesInvoice(company_id=invoice.company_id, number=f"INV-{seq:06d}",
                                         warehouse_id=invoice.warehouse_id, customer_id=invoice.customer_id,
                                         customer_name=invoice.customer_name, status="held", discount=0,
                                         total=0, note=invoice.note, created_by_id=user.id,
                                         held_at=datetime.now(timezone.utc),
                                         created_at=datetime.now(timezone.utc))
                flush_or_409(db, remainder)
            rest = Decimal(line.qty) - want
            unit_disc = Decimal(line.discount_amount or 0) / Decimal(line.qty) if Decimal(line.qty) else Decimal(0)
            reservation = db.scalar(select(StockReservation)
                                    .where(StockReservation.sales_line_id == line.id,
                                           StockReservation.status == "held"))
            if want == 0:
                # nothing of this line is being fulfilled: it moves, with its promise, to the held copy
                line.invoice_id = remainder.id
                if reservation is not None:
                    reservation.sales_invoice_id = remainder.id
                continue
            line.qty = want
            line.line_total = _money(want * Decimal(line.unit_price))
            line.discount_amount = _money(unit_disc * want)
            if reservation is not None:
                reservation.qty = want
            rest_line = SalesInvoiceLine(invoice_id=remainder.id, variant_id=line.variant_id, qty=rest,
                                         unit_price=line.unit_price, unit_cost=None, costed_qty=0,
                                         line_total=_money(rest * Decimal(line.unit_price)), move_id=None,
                                         list_price=line.list_price, discount_amount=_money(unit_disc * rest),
                                         discount_pct=line.discount_pct)
            flush_or_409(db, rest_line)
            flush_or_409(db, StockReservation(company_id=invoice.company_id, warehouse_id=invoice.warehouse_id,
                                              variant_id=line.variant_id, sales_invoice_id=remainder.id,
                                              sales_line_id=rest_line.id, qty=rest, status="held"))
        if remainder is not None:
            rest_total = sum((_money(Decimal(l.line_total)) for l in db.scalars(
                select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == remainder.id)).all()), Decimal(0))
            remainder.total = _money(rest_total)
            flush_or_409(db, remainder)
            log_audit(db, user=user, action="hold", entity="sales_invoices", entity_id=remainder.id,
                      after={"split_from": invoice.number, "total": str(remainder.total)}, request=request)
        lines = [l for l in lines if l.invoice_id == invoice.id]

    subtotal = sum((_money(Decimal(l.line_total)) for l in lines), Decimal(0))
    if invoice.discount > subtotal:
        raise HTTPException(422, "الخصم أكبر من إجمالي الفاتورة")
    invoice.total = _money(subtotal - invoice.discount)

    gross_by_brand: dict[int, Decimal] = {}
    cogs_by_brand: dict[int, Decimal] = {}
    cogs_used_by_brand: dict[int, Decimal] = {}
    _variants = {l.variant_id: db.get(ProductVariant, l.variant_id) for l in lines}
    _tradein_pids = _tradein_products(db, {v.product_id for v in _variants.values() if v is not None})
    for line in lines:
        variant = _variants.get(line.variant_id) or db.get(ProductVariant, line.variant_id)
        # the promise this line owned is kept exactly once: consumed here, never left behind
        reservation = db.scalar(select(StockReservation)
                                .where(StockReservation.sales_line_id == line.id,
                                       StockReservation.status == "held"))
        if reservation is not None:
            resv.consume(db, reservation)
        move, _ = apply_move(db, warehouse, variant, "sale", -Decimal(line.qty), user,
                             f"invoice {invoice.number}")
        costed, unit_cost = consume_cost_pool(db, variant.id, Decimal(line.qty))
        line.move_id = move.id
        line.unit_cost = _money(unit_cost) if unit_cost is not None else None
        line.costed_qty = costed
        brand_id = db.get(Product, variant.product_id).brand_id
        gross_by_brand[brand_id] = gross_by_brand.get(brand_id, ZERO) + _money(Decimal(line.line_total))
        if unit_cost is not None:
            _bucket = cogs_used_by_brand if variant.product_id in _tradein_pids else cogs_by_brand
            _bucket[brand_id] = _bucket.get(brand_id, ZERO) + _money(costed * unit_cost)
    invoice.status = "posted"
    flush_or_409(db, invoice)
    # عربية اتباعت من شاشة الكاشير: تتقفل «مباعة» ويتعملها عقد بيع زي أي بيع عربية
    from app.api.cars import car_sold_from_invoice
    car_sold_from_invoice(db, invoice, user)

    try:
        tenders, unpaid = resolve_tenders(db, invoice.company_id, data.payments, invoice.total)
    except HTTPException:
        db.rollback()
        raise
    if unpaid > 0 and invoice.customer_id is None:
        db.rollback()
        if data.payments:
            raise HTTPException(422, f"المدفوع أقل من إجمالي الفاتورة بـ {unpaid} — كمّل المبلغ أو اختار عميل للباقي")
        raise HTTPException(422, "البيع الآجل أو المدفوع جزء منه محتاج عميل — اختار العميل من قايمة العملاء الأول")
    for tender in tenders:
        method, amount = tender
        flush_or_409(db, SalesPayment(invoice_id=invoice.id, method_id=method.id, amount=amount,
                                      wallet_id=tender.wallet_id, created_at=datetime.now(timezone.utc)))
    # ضريبة المبيعات لو مفعّلة: بتتجزّأ من الإجمالي (الأسعار شاملة) وبتترحّل على حسابها.
    from app.api.accounting_ext import tax_cfg
    _net, _tax = tax_cfg(db).split(invoice.total)
    if hasattr(invoice, "tax_total"):
        invoice.tax_total = _tax
    revenue_by_brand = allocate(_net, gross_by_brand)
    entry_lines = sale_lines(revenue_by_brand=revenue_by_brand, cogs_by_brand=cogs_by_brand,
                             cogs_used_by_brand=cogs_used_by_brand,
                             tenders=tenders, unpaid=unpaid, customer_id=invoice.customer_id, tax=_tax)
    if len([l for l in entry_lines if money(l.debit) > 0 or money(l.credit) > 0]) >= 2:
        post_entry(db, company_id=invoice.company_id, entry_date=business_date(), lines=entry_lines,
                   source_type="sales_invoice", source_id=invoice.id,
                   memo=f"فاتورة بيع {invoice.number}", user_id=user.id)
    log_audit(db, user=user, action="post", entity="sales_invoices", entity_id=invoice.id,
              after=snapshot(invoice), request=request)
    db.commit()
    return _invoice_out(db, invoice)


class PayEditIn(BaseModel):
    """تعديل الدفع بعد الحفظ: نفس شكل دفعات الفاتورة."""
    model_config = ConfigDict(extra="forbid")
    payments: list[TenderIn] = Field(default_factory=list, max_length=10)


@router.put("/invoices/{invoice_id}/payments", response_model=InvoiceOut)
def edit_payments(invoice_id: int, data: PayEditIn, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(CREATE)):
    """تغيير طريقة الدفع أو المبلغ المدفوع بعد حفظ الفاتورة.

    مفيش عكس للفاتورة كلها: بنحسب الفرق بين الدفع القديم والجديد ونرحّل قيد تصحيح بالفرق بس —
    فلوس انتقلت من طريقة لطريقة (مدين الجديدة / دائن القديمة)، وأي زيادة أو نقص في المدفوع
    بتتسجل على حساب العميل (1200). النتيجة: مفيش قيد قديم معلّق، ومجموع الليدجر ما بيتغيّرش
    إلا بمقدار الفرق الحقيقي.
    """
    from app.models import Account, PaymentMethod
    from app.services.ledger import Line, post_entry
    invoice = db.get(SalesInvoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "الفاتورة مش موجودة")
    if invoice.status != "posted":
        raise HTTPException(409, "تعديل الدفع بيتعمل على فاتورة محفوظة (مش ملغاة ولا معلّقة)")
    tenders, unpaid = resolve_tenders(db, invoice.company_id, data.payments, invoice.total)
    if unpaid > 0 and invoice.customer_id is None:
        raise HTTPException(422, f"المتبقي {unpaid} محتاج عميل على الفاتورة — أضف عميل الأول")

    def by_account(rows) -> dict:
        out: dict[str, Decimal] = {}
        for method_id, amount in rows:
            m = db.get(PaymentMethod, method_id)
            acc = db.get(Account, m.account_id) if m and m.account_id else None
            if acc is None:
                raise HTTPException(422, "طريقة الدفع مش مربوطة بحساب — راجع إعدادات طرق الدفع")
            out[acc.code] = out.get(acc.code, ZERO) + money(amount)
        return out

    old_rows = db.scalars(select(SalesPayment).where(SalesPayment.invoice_id == invoice.id)).all()
    old = by_account([(r.method_id, r.amount) for r in old_rows])
    new = by_account([(t[0].id, t[1]) for t in tenders])

    lines = []
    for code in sorted(set(old) | set(new)):
        diff = new.get(code, ZERO) - old.get(code, ZERO)
        if diff > 0:
            lines.append(Line(code, debit=diff, memo="تصحيح طريقة الدفع"))
        elif diff < 0:
            lines.append(Line(code, credit=-diff, memo="تصحيح طريقة الدفع"))
    delta = sum(new.values(), ZERO) - sum(old.values(), ZERO)
    if delta > 0:
        lines.append(Line("1200", credit=delta, memo="تصحيح طريقة الدفع"))
    elif delta < 0:
        lines.append(Line("1200", debit=-delta, memo="تصحيح طريقة الدفع"))

    if len([l for l in lines if money(l.debit) > 0 or money(l.credit) > 0]) >= 2:
        n = (db.scalar(select(func.count(JournalEntry.id)).where(
            JournalEntry.source_type == "sales_payment_edit",
            JournalEntry.source_id == invoice.id)) or 0) + 1
        post_entry(db, company_id=invoice.company_id, entry_date=business_date(), lines=lines,
                   source_type="sales_payment_edit", source_id=invoice.id, source_key=f"p{n}",
                   memo=f"تصحيح طريقة الدفع — فاتورة {invoice.number}", user_id=user.id)
    for r in old_rows:
        db.delete(r)
    db.flush()
    for t in tenders:
        flush_or_409(db, SalesPayment(invoice_id=invoice.id, method_id=t[0].id, amount=money(t[1]),
                                      wallet_id=t.wallet_id,
                                      created_at=datetime.now(timezone.utc)))
    log_audit(db, user=user, action="edit_payments", entity="sales_invoices", entity_id=invoice.id,
              before={"payments": [{"method": k, "amount": str(v)} for k, v in old.items()]},
              after={"payments": [{"method": k, "amount": str(v)} for k, v in new.items()]},
              request=request)
    db.commit()
    db.refresh(invoice)
    return _invoice_out(db, invoice)


@router.post("/invoices/{invoice_id}/cancel-held", response_model=InvoiceOut)
def cancel_held_invoice(invoice_id: int, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(CREATE)):
    """Cancel a held sale and give its reserved pieces back to the shelf."""
    invoice, _wh = _held_invoice(db, invoice_id, user)
    if invoice.status == "posted":
        raise HTTPException(409, "This sale is already completed, so it cannot be cancelled here. Use the cancel button on the invoice.")
    if invoice.status == "voided":
        raise HTTPException(409, "This sale is already cancelled")
    before = snapshot(invoice)
    released = resv.release_invoice(db, invoice)
    invoice.status = "voided"
    invoice.void_reason = "held sale cancelled"
    flush_or_409(db, invoice)
    log_audit(db, user=user, action="cancel_held", entity="sales_invoices", entity_id=invoice.id,
              before=before, after={**snapshot(invoice), "reservations_released": released}, request=request)
    db.commit()
    return _invoice_out(db, invoice)
