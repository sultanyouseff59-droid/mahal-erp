"""Phase 2I reports: read-only analytics aggregated from the operational modules.

Every endpoint is a live aggregation - nothing is precomputed or stored. Sales,
purchases, inventory, HR and assets summaries share one /reports/overview plus
drill-downs. Permission: reports.view."""
from datetime import date
from decimal import Decimal

from fastapi import HTTPException, APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.assets import book_value
from app.api.deps import get_current_user, require_permission
from app.services.access import has_permission
from app.core.database import get_db
from app.core.timeutil import tz_offset
from app.models import (User, Asset, Employee, PayrollEntry, ProductVariant, PurchaseInvoice,
                        SalesInvoice, SalesInvoiceLine, StockBalance,
                        # الأقسام السبعة في مركز التقارير
                        Account, JournalEntry, JournalLine, Expense, CarDeal, Customer, Supplier,
                        Branch, CarJob, CarBatch)

router = APIRouter(tags=["reports"])

R_VIEW = require_permission("reports.view")
FIN = "financial_statements.view"   # owner decision: money figures are administration-only


def _fin(db, user) -> bool:
    # مفتاح المبالغ المالي واحد في البرنامج كله: financial_statements.view أو pnl.view —
    # نفس الشرط اللي في /industry والتقارير، عشان مدير المخزن مايشوفش ربح من باب تاني.
    return has_permission(db, user, FIN) or has_permission(db, user, "pnl.view")

ZERO = Decimal("0")


def _d(x) -> Decimal:
    return Decimal(str(x)) if x is not None else ZERO


@router.get("/reports/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    # رقم «المبيعات» هنا لازم يطابق «الإيرادات» في قائمة الدخل، فالاتنين من بنود الفواتير.
    # إجمالي رؤوس الفواتير بيتحفظ لوحده في gross_revenue للمقارنة، مش معروض كرقم مبيعات.
    invoices_count = db.scalar(select(func.count(SalesInvoice.id))
                               .where(SalesInvoice.status == "posted")) or 0
    # رقم «المبيعات» من الدفتر (4000 − 4100) — نفس تعريف لوحة التحكم وقائمة الدخل،
    # فبيشمل عقود بيع العربيات اللي بتترحّل بقيود من غير بنود فاتورة.
    lines_revenue = db.scalar(select(func.coalesce(func.sum(SalesInvoiceLine.line_total), 0))
                              .select_from(SalesInvoice)
                              .join(SalesInvoiceLine, SalesInvoiceLine.invoice_id == SalesInvoice.id)
                              .where(SalesInvoice.status == "posted")) or 0
    from app.models import Account as _A, JournalEntry as _E, JournalLine as _L  # noqa: E402
    def _ledger_all(code: str, credit_normal: bool) -> Decimal:
        d, c = db.execute(select(func.coalesce(func.sum(_L.debit), 0), func.coalesce(func.sum(_L.credit), 0))
                          .join(_E, _E.id == _L.entry_id).join(_A, _A.id == _L.account_id)
                          .where(_A.code == code)).one()
        d, c = _d(d), _d(c)
        return (c - d) if credit_normal else (d - c)
    ledger_sales = _ledger_all("4000", True) - _ledger_all("4100", False)
    sales = (invoices_count, ledger_sales)
    invoiced_total = db.scalar(select(func.coalesce(func.sum(SalesInvoice.total), 0))
                               .where(SalesInvoice.status == "posted")) or 0
    # نفس تعريف المبيعات في الهوم: المرتجعات بتتخصم، وإلا رقم النظرة العامة يختلف عن الداشبورد
    returns_total = db.scalar(select(func.coalesce(func.sum(SalesReturn.refund_total), 0)))
    purchases = db.execute(select(func.count(PurchaseInvoice.id),
                                  func.coalesce(func.sum(PurchaseInvoice.total), 0))
                           .where(PurchaseInvoice.status == "posted")).one()
    from app.services.quantities import stock_totals
    on_hand = Decimal(stock_totals(db)["pieces"])
    employees = db.scalar(select(func.count(Employee.id)).where(Employee.is_active.is_(True)))
    payroll_paid = db.scalar(select(func.coalesce(func.sum(PayrollEntry.base + PayrollEntry.bonus
                                                           - PayrollEntry.deduction), 0))
                             .where(PayrollEntry.status == "paid"))
    assets = db.scalars(select(Asset)).all()
    fin = _fin(db, user)
    return {
        "sales": {"invoices": sales[0],
                   "revenue": str(_d(_d(sales[1]) - _d(returns_total or 0))) if fin else None,
                   "gross_revenue": str(_d(invoiced_total)) if fin else None,
                   "returns": str(_d(returns_total or 0)) if fin else None},
        "purchases": {"invoices": purchases[0], "total": str(_d(purchases[1])) if fin else None},
        "inventory": {"units_on_hand": str(_d(on_hand))},
        "hr": {"active_employees": employees or 0,
               "paid_wages_gross": str(_d(payroll_paid)) if fin else None},
        "assets": {"count": len(assets),
                   "total_cost": str(sum((_d(a.cost) for a in assets), ZERO)) if fin else None,
                   "total_book_value": str(sum((book_value(a)[0] for a in assets), ZERO)) if fin else None},
    }


@router.get("/reports/sales-by-month")
def sales_by_month(db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    month_expr = (func.strftime("%Y-%m", SalesInvoice.created_at)
                  if db.bind.dialect.name == "sqlite"
                  else func.to_char(SalesInvoice.created_at, "YYYY-MM"))
    # الفواتير بالعدد من جدول الفواتير، والمبيعات من الدفتر (4000 − 4100) لنفس الشهر —
    # عشان الجدول الشهري يقول نفس رقم قائمة الدخل.
    rows = db.execute(
        select(month_expr.label("month"), func.count(func.distinct(SalesInvoice.id)))
        .select_from(SalesInvoice)
        .where(SalesInvoice.status == "posted")
        .group_by("month").order_by("month")).all()
    from app.models import Account as _A2, JournalEntry as _E2, JournalLine as _L2  # noqa: E402
    jmonth = (func.strftime("%Y-%m", _E2.entry_date) if db.bind.dialect.name == "sqlite"
              else func.to_char(_E2.entry_date, "YYYY-MM"))
    led = {}
    for m, code, dr, cr in db.execute(
            select(jmonth.label("month"), _A2.code,
                   func.coalesce(func.sum(_L2.debit), 0), func.coalesce(func.sum(_L2.credit), 0))
            .join(_E2, _E2.id == _L2.entry_id).join(_A2, _A2.id == _L2.account_id)
            .where(_A2.code.in_(("4000", "4100")))
            .group_by("month", _A2.code)).all():
        dr, cr = _d(dr), _d(cr)
        led[m] = led.get(m, ZERO) + ((cr - dr) if code == "4000" else -(dr - cr))
    fin = _fin(db, user)
    months = sorted({m for m, _c in rows} | set(led.keys()))
    counts = {m: c for m, c in rows}
    return [{"month": m, "invoices": counts.get(m, 0),
             "revenue": str(led.get(m, ZERO)) if fin else None} for m in months]


@router.get("/reports/top-products")
def top_products(limit: int = 10, db: Session = Depends(get_db),
                 user: User = Depends(R_VIEW)):
    rows = db.execute(
        select(ProductVariant.sku, func.sum(SalesInvoiceLine.qty),
               func.sum(SalesInvoiceLine.line_total))
        .join(SalesInvoiceLine, SalesInvoiceLine.variant_id == ProductVariant.id)
        .group_by(ProductVariant.sku)
        .order_by(func.sum(SalesInvoiceLine.line_total).desc())
        .limit(min(limit, 50))).all()
    # عقود بيع العربيات ملهاش بنود فاتورة، فكانت غايبة عن «الأكثر مبيعًا». بنضيفها كسطر لكل عربية
    # اتباعت بعقد (بالسعر الكلي من العقد) — وإلا القايمة تقول إن العربيات ما اتباعتش.
    from app.models import CarInstallmentPlan, Product  # noqa: E402
    from app.models import CarDeal  # noqa: E402
    _bb = {r[0] for r in db.execute(select(CarDeal.product_id).where(CarDeal.status == "bought_back")).all()}
    for pid, name, code, total, cnt in db.execute(
            select(Product.id, Product.name, Product.code, func.coalesce(func.sum(CarInstallmentPlan.total), 0),
                   func.count(CarInstallmentPlan.id))
            .join(Product, Product.id == CarInstallmentPlan.product_id)
            .group_by(Product.id, Product.name, Product.code)).all():
        if pid in _bb:
            continue          # عقد اترجع — مش بيعة قايمة
        rows.append((f"{name} ({code}) — عقد بيع", _d(cnt), _d(total)))
    rows = sorted(rows, key=lambda r: float(r[2] or 0), reverse=True)[:min(limit, 50)]
    fin = _fin(db, user)
    return [{"sku": sku, "qty": str(_d(q)), "revenue": str(_d(t)) if fin else None} for sku, q, t in rows]


@router.get("/reports/payroll-by-month")
def payroll_by_month(db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    if not _fin(db, user):
        raise HTTPException(403, f"Missing permission: {FIN}")
    rows = db.execute(
        select(PayrollEntry.month, func.count(PayrollEntry.id),
               func.coalesce(func.sum(PayrollEntry.base + PayrollEntry.bonus
                                      - PayrollEntry.deduction), 0),
               func.coalesce(func.sum(PayrollEntry.advance_deduction), 0),
               func.coalesce(func.sum(PayrollEntry.net), 0))
        .where(PayrollEntry.status == "paid")
        .group_by(PayrollEntry.month).order_by(PayrollEntry.month)).all()
    return [{"month": m, "entries": c, "gross": str(_d(g)),
             "advance_deductions": str(_d(a)), "net_cash": str(_d(n))}
            for m, c, g, a, n in rows]


# ---- Phase 7 analytics: sales by brand and inventory health -------------------------------------
from datetime import datetime, timedelta  # noqa: E402

from app.models import Brand, Product  # noqa: E402
from app.models.returns import SalesReturn, SalesReturnLine  # noqa: E402


def _day_bounds(date_from: date | None, date_to: date | None, off=timedelta(0)):
    """The UTC instants a shop day starts and ends. `off` is the shop's offset, so "today" in Cairo
    is 22:00 UTC yesterday to 22:00 UTC today, not UTC midnight to UTC midnight."""
    lo = datetime.combine(date_from, datetime.min.time()) - off if date_from else None
    hi = datetime.combine(date_to + timedelta(days=1), datetime.min.time()) - off if date_to else None
    return lo, hi


@router.get("/reports/sales-by-brand")
def sales_by_brand(date_from: date | None = None, date_to: date | None = None, tz: int | None = None,
                   db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    """Units and line revenue per brand for posted invoices in the period, with returns netted out.
    Basis: line totals BEFORE invoice-level discounts (a discount is not spread over lines), and returns are
    dated by the return, not the invoice. Money columns are administration-only, units are not."""
    lo, hi = _day_bounds(date_from, date_to, tz_offset(tz))
    base = (select(Brand.id, Brand.name, func.coalesce(func.sum(SalesInvoiceLine.qty), 0),
                   func.coalesce(func.sum(SalesInvoiceLine.line_total), 0))
            .join(Product, Product.brand_id == Brand.id)
            .join(ProductVariant, ProductVariant.product_id == Product.id)
            .join(SalesInvoiceLine, SalesInvoiceLine.variant_id == ProductVariant.id)
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
            .where(SalesInvoice.status == "posted"))
    if lo: base = base.where(SalesInvoice.created_at >= lo)
    if hi: base = base.where(SalesInvoice.created_at < hi)
    sold = {bid: (n, _d(q), _d(t)) for bid, n, q, t in db.execute(base.group_by(Brand.id, Brand.name))}
    ret = (select(Brand.id, func.coalesce(func.sum(SalesReturnLine.qty), 0),
                  func.coalesce(func.sum(SalesReturnLine.refund_amount), 0))
           .join(Product, Product.brand_id == Brand.id)
           .join(ProductVariant, ProductVariant.product_id == Product.id)
           .join(SalesReturnLine, SalesReturnLine.variant_id == ProductVariant.id)
           .join(SalesReturn, SalesReturn.id == SalesReturnLine.return_id))
    if lo: ret = ret.where(SalesReturn.created_at >= lo)
    if hi: ret = ret.where(SalesReturn.created_at < hi)
    returned = {bid: (_d(q), _d(a)) for bid, q, a in db.execute(ret.group_by(Brand.id))}
    names = {b.id: b.name for b in db.scalars(select(Brand))}
    fin = _fin(db, user)
    rows = []
    for bid in sorted(set(sold) | set(returned)):
        n, q, t = sold.get(bid, (names.get(bid), ZERO, ZERO))
        rq, ra = returned.get(bid, (ZERO, ZERO))
        rows.append({"brand_id": bid, "brand": names.get(bid), "units_sold": str(q), "units_returned": str(rq),
                     "units_net": str(q - rq),
                     "line_revenue": str(t) if fin else None, "refunds": str(ra) if fin else None,
                     "net_line_revenue": str(t - ra) if fin else None})
    return {"date_from": date_from, "date_to": date_to,
            "basis": "line totals before invoice discounts; returns by return date", "rows": rows}


@router.get("/reports/inventory-health")
def inventory_health(warehouse_id: int | None = None, low_stock_at: int = 2, no_sale_days: int = 60,
                     db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    """Per brand: units on hand and variants out of / low on stock (against each variant's configured
    minimum; low_stock_at is accepted for older callers and no longer decides it), plus variants
    holding stock with no sale in the last no_sale_days days (slow movers). Units only, no money."""
    since = datetime.utcnow() - timedelta(days=max(1, min(no_sale_days, 3650)))
    from app.services.quantities import variant_stock
    on_hand = {v: s["on_hand"] for v, s in
               variant_stock(db, warehouse_ids=([warehouse_id] if warehouse_id is not None else None)).items()}
    def _naive(ts):
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        return ts.replace(tzinfo=None) if ts is not None and ts.tzinfo else ts
    last_sale = {v: _naive(ts) for v, ts in db.execute(
        select(SalesInvoiceLine.variant_id, func.max(SalesInvoice.created_at))
        .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
        .where(SalesInvoice.status == "posted").group_by(SalesInvoiceLine.variant_id))}
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    rows: dict[int, dict] = {}
    slow = []
    for v, p in db.execute(select(ProductVariant, Product).join(Product, Product.id == ProductVariant.product_id)
                           .order_by(ProductVariant.id)):
        r = rows.setdefault(p.brand_id, {"brand_id": p.brand_id, "brand": brands.get(p.brand_id), "variants": 0,
                                         "units_on_hand": ZERO, "out_of_stock": 0, "low_stock": 0, "slow_movers": 0})
        n = on_hand.get(v.id, ZERO)
        r["variants"] += 1; r["units_on_hand"] += n
        if n <= 0: r["out_of_stock"] += 1
        # low means low against this variant's own configured minimum, the same rule as the screen;
        # a variant with no minimum is never counted low here either.
        elif v.min_stock is not None and n <= _d(v.min_stock): r["low_stock"] += 1
        ls = last_sale.get(v.id)
        born = _naive(v.created_at)
        # a variant created inside the window is new stock, not a slow mover
        if n > 0 and (ls is None or ls < since) and (born is None or born < since):
            r["slow_movers"] += 1
            slow.append({"sku": v.sku, "brand": brands.get(p.brand_id), "on_hand": str(n),
                         "last_sale": ls.date().isoformat() if ls else None})
    out = [dict(r, units_on_hand=str(r["units_on_hand"])) for _, r in sorted(rows.items())]
    return {"warehouse_id": warehouse_id, "low_stock_at": None, "rule": "configured minimum per variant",
            "no_sale_days": no_sale_days,
            "rows": out, "slow_movers": slow[:100]}


def _low_items(db: Session, warehouse_id: int | None, low_stock_at: int, order_up_to: int):
    from app.models import Color, Size
    from app.services.quantities import variant_stock
    on_hand = {v: s["on_hand"] for v, s in
               variant_stock(db, warehouse_ids=([warehouse_id] if warehouse_id is not None else None)).items()}
    sizes = {s.id: s.name for s in db.scalars(select(Size))}
    colors = {c.id: c.name for c in db.scalars(select(Color))}
    brands = {b.id: b.name for b in db.scalars(select(Brand))}
    out = []
    for v, p in db.execute(select(ProductVariant, Product).join(Product, Product.id == ProductVariant.product_id)
                           .where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
                           .order_by(Product.name, ProductVariant.id)):
        n = on_hand.get(v.id, ZERO)
        # The manager's rule: an item is low only against its own configured minimum. No minimum
        # means nobody set one, so it is never called low here either — the screen says «مش محدد»
        # and this list stays silent about it, instead of inventing a threshold.
        if v.min_stock is not None and ZERO < n <= _d(v.min_stock):
            out.append({"brand": brands.get(p.brand_id), "product": p.name, "sku": v.sku,
                        "size": sizes.get(v.size_id, ""), "color": colors.get(v.color_id, ""),
                        "on_hand": str(n), "suggested_qty": str(max(Decimal(order_up_to) - n, ZERO))})
    return out


@router.get("/reports/low-stock")
def low_stock(warehouse_id: int | None = None, low_stock_at: int = 2, order_up_to: int = 6,
              db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    """Each size/colour (variant) at or under the threshold with a suggested re-order quantity
    (up to order_up_to units). Units only, no money."""
    order_up_to = max(1, min(order_up_to, 10000))
    items = _low_items(db, warehouse_id, low_stock_at, order_up_to)
    # low_stock_at is accepted so older callers keep working, but it is no longer the threshold:
    # each variant's own configured minimum is. Reported as null so nobody reads it as a rule.
    return {"low_stock_at": None, "rule": "configured minimum per variant",
            "order_up_to": order_up_to, "count": len(items), "items": items[:500]}


from app.models.catalog import Color, Size  # noqa: E402

PNL_VIEW = require_permission("pnl.view", unrestricted=True)   # cost and profit: administration only


@router.get("/reports/sales-invoices")
def sales_invoices_report(date_from: date | None = None, date_to: date | None = None, warehouse_id: int | None = None,
                          employee_id: int | None = None, limit: int = 500,
                          tz: int | None = None, db: Session = Depends(get_db), user: User = Depends(PNL_VIEW)):
    """Posted sales invoices in the period, one compact row each, with item detail: qty, cost (the
    weighted-average purchase cost captured when the invoice was posted), price charged and profit.
    Item profit = line total - cost of the costed units, BEFORE the invoice-level discount; the invoice discount
    is shown on the invoice row and taken off in the invoice profit. Units that had no purchase cost on
    record are NOT guessed: their profit is left blank and counted as uncosted.
    Returns are netted in the period totals by RETURN date (revenue refunded, cost taken back).
    This is gross profit on goods. It is NOT net profit: expenses, wages and other costs are not in it."""
    lo, hi = _day_bounds(date_from, date_to, tz_offset(tz))
    q = select(SalesInvoice).where(SalesInvoice.status == "posted").order_by(SalesInvoice.created_at.desc(), SalesInvoice.id.desc())
    if lo: q = q.where(SalesInvoice.created_at >= lo)
    if hi: q = q.where(SalesInvoice.created_at < hi)
    if warehouse_id: q = q.where(SalesInvoice.warehouse_id == warehouse_id)
    # فلتر الموظف: مين عمل الفاتورة — عشان صاحب المعرض يعرف كل واحد باع إيه وكسب قد إيه
    if employee_id: q = q.where(SalesInvoice.created_by_id == employee_id)
    limit = max(1, min(limit, 20000))
    total_count = db.scalar(select(func.count()).select_from(q.order_by(None).subquery())) or 0
    invs = db.scalars(q.limit(limit)).all()
    ids = [i.id for i in invs]
    lines = db.execute(
        select(SalesInvoiceLine, ProductVariant.sku, Product.name, Size.name, Color.name)
        .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .outerjoin(Size, Size.id == ProductVariant.size_id)
        .outerjoin(Color, Color.id == ProductVariant.color_id)
        .where(SalesInvoiceLine.invoice_id.in_(ids or [0])).order_by(SalesInvoiceLine.id)).all()
    from app.models import Warehouse
    from app.models.sales import SalesPayment
    sellers = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(
        [i.created_by_id for i in invs if i.created_by_id] or [0])))}
    wh = {w.id: w.name for w in db.scalars(select(Warehouse))}
    paid = {i: _d(a) for i, a in db.execute(select(SalesPayment.invoice_id, func.sum(SalesPayment.amount))
                                            .where(SalesPayment.invoice_id.in_(ids or [0])).group_by(SalesPayment.invoice_id))}
    by_inv: dict[int, list] = {}
    for ln, sku, pname, sname, cname in lines:
        by_inv.setdefault(ln.invoice_id, []).append((ln, sku, pname, sname, cname))
    tot = {"sales": ZERO, "cost": ZERO, "uncosted_units": ZERO, "uncosted_sales": ZERO, "discounts": ZERO, "units": ZERO}
    out = []
    for inv in invs:
        items = []
        inv_cost = ZERO
        inv_unc = ZERO
        gross_lines = ZERO
        for ln, sku, pname, sname, cname in by_inv.get(inv.id, []):
            costed = ln.costed_qty if ln.unit_cost is not None else ZERO
            unc = ln.qty - costed
            cost = (costed * ln.unit_cost) if costed else ZERO
            gross_lines += ln.line_total
            inv_cost += cost
            inv_unc += unc
            items.append({"sku": sku, "name": pname, "size": sname, "color": cname, "qty": str(ln.qty),
                          "cost_unit": str(ln.unit_cost) if ln.unit_cost is not None else None,
                          "price_unit": str(ln.unit_price), "line_total": str(ln.line_total),
                          "uncosted_qty": str(unc),
                          "profit": str(_q2(ln.line_total - cost)) if unc == 0 else None,
                          "profit_costed_part": str(_q2(ln.line_total * (costed / ln.qty) - cost)) if unc != 0 and costed else None})
            tot["units"] += ln.qty
        disc = _d(inv.discount)
        sales = _d(inv.total)
        tot["sales"] += sales; tot["cost"] += inv_cost; tot["discounts"] += disc; tot["uncosted_units"] += inv_unc
        if inv_unc and gross_lines:
            tot["uncosted_sales"] += sales * (inv_unc / sum((i[0].qty for i in by_inv.get(inv.id, [])), ZERO))
        qty_total = sum((i[0].qty for i in by_inv.get(inv.id, [])), ZERO)
        out.append({"id": inv.id, "number": inv.number, "date": inv.created_at, "customer": inv.customer_name,
                    "seller": sellers.get(inv.created_by_id) if inv.created_by_id else None,
                    "seller_id": inv.created_by_id,
                    "warehouse": wh.get(inv.warehouse_id), "qty": str(qty_total),
                    "paid": str(paid.get(inv.id, ZERO)), "due": str(_q2(sales - paid.get(inv.id, ZERO))),
                    "discount": str(disc), "total": str(sales), "cost": str(_q2(inv_cost)),
                    "profit": str(_q2(sales - inv_cost)) if inv_unc == 0 else None,
                    "uncosted_units": str(inv_unc), "items": items})
    # returns dated inside the period (their own date), for ALL posted invoices
    rq = (select(func.coalesce(func.sum(SalesReturnLine.refund_amount), 0), func.coalesce(func.sum(SalesReturnLine.cost_amount), 0),
                 func.coalesce(func.sum(SalesReturnLine.qty), 0))
          .join(SalesReturn, SalesReturn.id == SalesReturnLine.return_id)
          .join(SalesInvoice, SalesInvoice.id == SalesReturn.invoice_id).where(SalesInvoice.status == "posted"))
    if lo: rq = rq.where(SalesReturn.created_at >= lo)
    if hi: rq = rq.where(SalesReturn.created_at < hi)
    r_amt, r_cost, r_qty = db.execute(rq).one()
    r_amt, r_cost, r_qty = _d(r_amt), _d(r_cost), _d(r_qty)
    complete = total_count <= len(invs)
    sales_net = tot["sales"] - r_amt
    cost_net = tot["cost"] - r_cost
    # عقود بيع العربيات: ملهاش بنود فاتورة، فكانت غايبة عن التقرير. بتتضاف كسطور في نفس القايمة
    # وبتتحسب في الإجماليات، عشان التقرير ميلخّصش نص البيعة.
    from app.models import CarInstallmentPlan, CarDetail, CarDeal, Product as _Prod  # noqa: E402
    contracts = []
    cq = (select(CarInstallmentPlan, _Prod, CarDetail)
          .join(_Prod, _Prod.id == CarInstallmentPlan.product_id)
          .outerjoin(CarDetail, CarDetail.product_id == CarInstallmentPlan.product_id))
    if lo: cq = cq.where(CarInstallmentPlan.created_at >= lo)
    if hi: cq = cq.where(CarInstallmentPlan.created_at < hi)
    # فلتر الموظف بيسري على عقود البيع كمان — العقد بقى ليه «مين عمله»
    if employee_id: cq = cq.where(CarInstallmentPlan.created_by_id == employee_id)
    # العربية اللي اترجعت: صفقاتها bought_back — عقودها مش بيعات قايمة
    bought_back_products = {r[0] for r in db.execute(
        select(CarDeal.product_id).where(CarDeal.status == "bought_back")).all()}
    for plan, prod, det in db.execute(cq).all():
        if prod.id in bought_back_products:
            continue          # العقد اترجع — مش بيعة قايمة، والإجماليات بتاخد بالها من عكس القيود
        price = _d(plan.total)
        cost_c = ZERO
        try:
            from app.api.cars import _cost_view as _cv  # نفس حساب ملف العربية
            cost_c = _d(_cv(db, det, prod)["real_cost"]) if det is not None else ZERO
        except Exception:
            cost_c = ZERO
        contracts.append({"id": plan.id, "kind": "contract", "number": f"عقد #{plan.id}",
                          "date": plan.created_at, "customer": plan.customer_name,
                          "seller": sellers.get(plan.created_by_id) if getattr(plan, "created_by_id", None) else None,
                          "seller_id": getattr(plan, "created_by_id", None),
                          "warehouse": None, "qty": "1", "paid": str(_d(plan.down_payment)),
                          "due": str(_q2(price - _d(plan.down_payment))),
                          "discount": "0", "total": str(price), "cost": str(_q2(cost_c)),
                          "profit": str(_q2(price - cost_c)), "uncosted_units": "0",
                          "items": [{"name": prod.name, "qty": "1", "price_unit": str(price),
                                     "line_total": str(price)}]})
        tot["sales"] += price; tot["cost"] += cost_c
        sales_net += price; cost_net += cost_c
    if contracts:
        out = out + contracts
    # الإجماليات من الدفتر (4000 − 4100 و5000) لنفس الفترة — نفس رقم لوحة اليوم وقائمة الدخل بالجنيه،
    # والسطور فوق تفصيل. كده مستحيل التقرير يقول رقم واللوحة تقول رقم تاني.
    from app.models import Account as _A3, JournalEntry as _E3, JournalLine as _J3  # noqa: E402
    def _led2(code: str, credit_normal: bool = True) -> Decimal:
        q = (select(func.coalesce(func.sum(_J3.debit), 0), func.coalesce(func.sum(_J3.credit), 0))
             .join(_E3, _E3.id == _J3.entry_id).join(_A3, _A3.id == _J3.account_id)
             .where(_A3.code == code))
        if lo: q = q.where(_E3.entry_date >= (lo.date()))
        if hi: q = q.where(_E3.entry_date < (hi.date()))
        d, c = db.execute(q).one()
        d, c = _d(d), _d(c)
        return (c - d) if credit_normal else (d - c)
    sales_net = _q2(_led2("4000") - _led2("4100", credit_normal=False))
    cost_net = _q2(_led2("5000", credit_normal=False))
    return {"date_from": date_from, "date_to": date_to, "invoice_count": total_count + len(contracts),
            "contracts": len(contracts), "shown": len(out), "complete": complete,
            "totals": {"sales": str(_q2(tot["sales"])), "returns_refunded": str(_q2(r_amt)), "sales_net": str(_q2(sales_net)),
                       "cost": str(_q2(tot["cost"])), "returns_cost_back": str(_q2(r_cost)), "cost_net": str(_q2(cost_net)),
                       "gross_profit": str(_q2(sales_net - cost_net)), "invoice_discounts": str(_q2(tot["discounts"])),
                       "units_sold": str(tot["units"]), "units_returned": str(r_qty),
                       "uncosted_units": str(tot["uncosted_units"]), "uncosted_sales": str(_q2(tot["uncosted_sales"]))},
            "basis": "gross profit on goods = sales after discounts, minus returns, minus purchase cost of the units sold; no expenses",
            "invoices": out}


def _q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"))


from app.models import SalesPayment, StockTransfer  # noqa: E402
from app.models.ledger import PaymentMethod  # noqa: E402
from app.models.returns import PurchaseReturn  # noqa: E402


@router.get("/reports/dashboard")
def dashboard(period: str = "today", tz: int = 0, db: Session = Depends(get_db), user: User = Depends(R_VIEW)):
    """Home-page dashboard, live. `tz` is the viewer's UTC offset in minutes so days line up with his clock.
    Money figures (net sales, profit, chart, payment split, top items) are administration-only like the rest of reports."""
    fin = _fin(db, user)
    tz = max(-840, min(840, int(tz)))
    off = timedelta(minutes=tz)
    now_l = datetime.utcnow() + off
    today = now_l.date()
    bounds = {"today": (today, today), "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
              "week": (today - timedelta(days=6), today), "month": (today.replace(day=1), today),
              "d30": (today - timedelta(days=29), today)}
    p0, p1 = bounds.get(period, bounds["today"])
    since = min(today.replace(day=1), today - timedelta(days=29), p0)

    def loc(dt):
        if dt is None:
            return None
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None) - (dt.utcoffset() or timedelta(0))
        return dt + off

    lo = datetime.combine(since, datetime.min.time()) - off
    inv = [(i, loc(i.created_at)) for i in db.scalars(select(SalesInvoice).where(
        SalesInvoice.status == "posted", SalesInvoice.created_at >= lo - timedelta(days=1)))]
    inv = [(i, l) for i, l in inv if l and l.date() >= since]
    rets = [(r, loc(r.created_at)) for r in db.scalars(select(SalesReturn).where(SalesReturn.created_at >= lo - timedelta(days=1)))]
    rets = [(r, l) for r, l in rets if l and l.date() >= since]

    def inp(l):
        return p0 <= l.date() <= p1
    day_net: dict[date, Decimal] = {}
    for i, l in inv:
        day_net[l.date()] = day_net.get(l.date(), ZERO) + _d(i.total)
    for r, l in rets:
        day_net[l.date()] = day_net.get(l.date(), ZERO) - _d(r.refund_total)

    # Profit per day comes from the same ledger accounts the period total uses (4000 revenue,
    # 4100 returns, 5000 cost of goods), so a point in the chart and the profit figure above it
    # can never tell two different stories.
    from app.models import Account as _Acc, JournalEntry as _JE, JournalLine as _JL  # noqa: E402
    day_profit: dict[date, Decimal] = {}
    for ed, code, dr, cr in db.execute(
            select(_JE.entry_date, _Acc.code, func.coalesce(func.sum(_JL.debit), 0), func.coalesce(func.sum(_JL.credit), 0))
            .join(_JL, _JL.entry_id == _JE.id).join(_Acc, _Acc.id == _JL.account_id)
            .where(_Acc.code.in_(("4000", "4100", "4950", "5000")), _JE.entry_date >= since, _JE.entry_date <= today)
            .group_by(_JE.entry_date, _Acc.code)).all():
        dr, cr = _d(dr), _d(cr)
        # 4000 و4950 إيراد (دائن)، 4100 مرتجع (مدين)، 5000 تكلفة (مدين)
        day_profit[ed] = day_profit.get(ed, ZERO) + ((cr - dr) if code in ("4000", "4950") else -(dr - cr))

    # استرجاع العربيات: عكس الإيراد بيقلل المبيعات، وإيراد الاسترجاع سطر لوحده
    buy_income = ZERO
    buy_returns = ZERO
    for code, dr, cr in db.execute(
            select(_Acc.code, func.coalesce(func.sum(_JL.debit), 0), func.coalesce(func.sum(_JL.credit), 0))
            .select_from(_JE).join(_JL, _JL.entry_id == _JE.id).join(_Acc, _Acc.id == _JL.account_id)
            .where(_JE.source_type == "car_buyback", _JE.entry_date >= since, _JE.entry_date <= today,
                   _Acc.code.in_(("4100", "4950")))
            .group_by(_Acc.code)).all():
        if code == "4100":
            buy_returns = _d(dr)
        else:
            buy_income = _d(cr)

    def series(a, b):
        out, d = [], a
        while d <= b:
            out.append({"day": d.isoformat(), "net": str(day_net.get(d, ZERO)) if fin else None,
                        "profit": str(day_profit.get(d, ZERO)) if fin else None})
            d += timedelta(days=1)
        return out
    cur = [(i, l) for i, l in inv if inp(l)]
    cur_ids = [i.id for i, _ in cur]
    # سطر المبيعات في اللوحة = المبيعات في قائمة الدخل بالجنيه: من الدفتر (4000 ناقص 4100)،
    # فبتشمل فواتير البيع وعقود بيع العربيات مع بعض، ومش بتشمل 4400/4950 (إيرادات أخرى).
    _nb_rev = db.execute(
        select(func.coalesce(func.sum(_JL.credit - _JL.debit), 0))
        .join(_JE, _JE.id == _JL.entry_id)
        .join(_Acc, _Acc.id == _JL.account_id)
        .where(_Acc.code == "4000", _JE.entry_date >= p0, _JE.entry_date <= p1)).scalar()
    _nb_ret = db.execute(
        select(func.coalesce(func.sum(_JL.debit - _JL.credit), 0))
        .join(_JE, _JE.id == _JL.entry_id)
        .join(_Acc, _Acc.id == _JL.account_id)
        .where(_Acc.code == "4100", _JE.entry_date >= p0, _JE.entry_date <= p1)).scalar()
    net = _d(_nb_rev) - _d(_nb_ret)
    # البيع اللي اترجع بالاسترجاع بيتشال من صافي المبيعات — العربية رجعت للمعرض
    profit = ZERO
    top: dict[int, Decimal] = {}
    uncosted_units = ZERO
    if cur_ids:
        for ln in db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id.in_(cur_ids))):
            if ln.unit_cost is None:
                uncosted_units += _d(ln.qty)  # sold with no purchase cost on record
            top[ln.variant_id] = top.get(ln.variant_id, ZERO) + _d(ln.qty)
    ret_ids = [r.id for r, l in rets if inp(l)]
    if ret_ids:
        for rl in db.scalars(select(SalesReturnLine).where(SalesReturnLine.return_id.in_(ret_ids))):
            top[rl.variant_id] = top.get(rl.variant_id, ZERO) - _d(rl.qty)

    # One profit definition for the whole app: what the ledger booked in the period - sales revenue
    # (already net of returns) minus the cost of goods sold. It is the same arithmetic the income
    # statement runs, so the home screen and the income statement can never disagree again. Units
    # sold with no purchase cost are counted and reported, never guessed.
    from app.models import Account, JournalEntry, JournalLine  # noqa: E402
    def _booked(code: str, normal_credit: bool) -> Decimal:
        d, c = db.execute(
            select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
            .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
            .join(Account, Account.id == JournalLine.account_id)
            .where(Account.code == code, JournalEntry.entry_date >= p0, JournalEntry.entry_date <= p1)).one()
        d, c = _d(d), _d(c)
        return (c - d) if normal_credit else (d - c)
    revenue_booked = _booked("4000", True) - _booked("4100", False)
    cogs_booked = _booked("5000", False)
    profit = revenue_booked - cogs_booked
    pay: dict[str, Decimal] = {}
    paid_by_inv: dict[int, Decimal] = {}
    if cur_ids:
        names = {m.id: (m.name_ar, m.name_en) for m in db.scalars(select(PaymentMethod))}
        for sp in db.scalars(select(SalesPayment).where(SalesPayment.invoice_id.in_(cur_ids))):
            k = names.get(sp.method_id, ("-", "-"))
            key = k[0] + "|" + k[1]
            pay[key] = pay.get(key, ZERO) + _d(sp.amount)
    top_rows = []
    by_prod: dict[int, list] = {}
    for vid, q in top.items():
        row = db.execute(select(Product.id, Product.name).join(ProductVariant, ProductVariant.product_id == Product.id)
                         .where(ProductVariant.id == vid)).first()
        if row:
            e = by_prod.setdefault(row[0], [row[1], ZERO]); e[1] += q
    for name, q in sorted(by_prod.values(), key=lambda x: -x[1])[:3]:
        if q > 0:
            top_rows.append({"name": name, "qty": str(q)})
    # unpaid: posted invoices (any date) whose tenders are below the total
    all_paid = {i: _d(a) for i, a in db.execute(select(SalesPayment.invoice_id, func.sum(SalesPayment.amount)).group_by(SalesPayment.invoice_id))}
    unpaid = 0
    for i in db.scalars(select(SalesInvoice).where(SalesInvoice.status == "posted")):
        if _d(i.total) - all_paid.get(i.id, ZERO) > Decimal("0.005"):
            unpaid += 1
    low = len(_low_items(db, None, 2, 6))
    # recent activity, newest first
    ev = []
    for i in db.scalars(select(SalesInvoice).order_by(SalesInvoice.created_at.desc()).limit(6)):
        ev.append((i.created_at, "sale", i.number))
    for r in db.scalars(select(SalesReturn).order_by(SalesReturn.created_at.desc()).limit(6)):
        ev.append((r.created_at, "return", r.number))
    for pi in db.scalars(select(PurchaseInvoice).where(PurchaseInvoice.status == "posted").order_by(PurchaseInvoice.created_at.desc()).limit(6)):
        ev.append((pi.created_at, "purchase", pi.number))
    for t in db.scalars(select(StockTransfer).order_by(StockTransfer.created_at.desc()).limit(6)):
        ev.append((t.created_at, "transfer", str(t.id)))
    ev.sort(key=lambda x: x[0].replace(tzinfo=None) if x[0] else datetime.min, reverse=True)
    recent = []
    for ts, kind, ref in ev[:4]:
        u = ts.replace(tzinfo=None) - (ts.utcoffset() or timedelta(0)) if ts.tzinfo else ts
        recent.append({"kind": kind, "ref": ref, "at": u.isoformat() + "Z"})
    n_inv = len(cur)
    gross = sum((_d(i.total) for i, _ in cur), ZERO)
    return {
        "period": period, "from": p0.isoformat(), "to": p1.isoformat(), "money": fin,
        "net_sales": str(net) if fin else None, "profit": str(profit.quantize(Decimal("0.01"))) if fin else None,
        # استرجاع عربية بيعكس الإيراد ويضيف إيراد استرجاع — الرقمين منفصلين عشان
        # «النهاردة» تقول الحقيقة بدل ما تدمجهم.
        "buyback_returns": str(buy_returns) if fin else None,
        "buyback_income": str(buy_income) if fin else None,
        # الربح هنا إجمالي: بعد المرتجعات وتكلفة البضاعة، وقبل المصاريف. مش صافي الربح
        # اللي في قائمة الدخل — الجملة القديمة كانت بتقول إنهم نفس الرقم وده غلط.
        "profit_basis": "gross profit: net sales after returns minus cost of goods sold, before expenses (not the net profit on the income statement)",
        "profit_kind": "gross",
        "uncosted_units": str(uncosted_units) if fin else None,
        "invoices": n_inv, "avg_invoice": str((gross / n_inv).quantize(Decimal("1"))) if fin and n_inv else ("0" if fin else None),
        "low_stock": low, "unpaid_invoices": unpaid,
        "week": series(today - timedelta(days=6), today), "d30": series(today - timedelta(days=29), today),
        "month": series(today.replace(day=1), today),
        "payments": [{"ar": k.split("|")[0], "en": k.split("|")[1], "amount": str(v)} for k, v in sorted(pay.items(), key=lambda x: -x[1])] if fin else [],
        "top_items": top_rows if fin else [], "recent": recent,
    }


@router.get("/reports/type-indicators")
def type_indicators(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """أرقام النوع المفعّل على الرئيسية — من الحركات الحقيقية، مش عدّادات موازية.

    كل رقم هنا مقروء من جداول الشغل نفسها (حالة العربية، وحدة الإلكترونيات وضمانها، طاولة المطعم،
    مخزون الفاريانت). النوع اللي مفيش له مصدر بيانات بعد بيرجع من غير كروت بدل رقم مخترع.
    """
    from app.models.cars import CarDetail
    from app.models.electronics import ElectronicUnit
    from app.models.restaurants import RestOrder, RestTable
    from app.services.modules import is_enabled

    cards: list[dict] = []
    today = date.today()

    if is_enabled(db, "cars"):
        rows = dict(db.execute(select(CarDetail.status, func.count()).group_by(CarDetail.status)).all())
        cards += [
            {"key": "cars_available", "ar": "عربيات متاحة", "en": "Cars available", "value": rows.get("available", 0), "href": "/cars"},
            {"key": "cars_reserved", "ar": "عربيات محجوزة", "en": "Cars reserved", "value": rows.get("reserved", 0), "href": "/cars"},
            {"key": "cars_service", "ar": "في الخدمة", "en": "In service", "value": rows.get("service", 0), "href": "/cars"},
            {"key": "cars_sold", "ar": "متباعة", "en": "Sold", "value": rows.get("sold", 0), "href": "/cars"},
        ]
        due = db.scalar(select(func.count()).select_from(CarDetail).where(
            CarDetail.inspection_due.is_not(None), CarDetail.inspection_due <= today + timedelta(days=30))) or 0
        cards.append({"key": "cars_inspection", "ar": "فحص قرب (٣٠ يوم)", "en": "Inspection due (30d)", "value": due, "href": "/cars"})
        # أي حالة كتبها بنفسه بتتحسب في سطر واحد «حالات أخرى» عشان المجموع يفضل مظبوط
        # عربيات قعدت أكتر من الحد (الافتراضي ٦٠ يوم) — من أول تاريخ توريد
        from app.models import AppSetting, PurchaseInvoice, PurchaseInvoiceLine
        row_set = db.get(AppSetting, "car_aging_days")
        limit = int((row_set.value if row_set else "60") or 60)
        aged = 0
        for pid, since in db.execute(
                select(ProductVariant.product_id, func.min(PurchaseInvoice.created_at))
                .join(PurchaseInvoiceLine, PurchaseInvoiceLine.variant_id == ProductVariant.id)
                .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.invoice_id)
                .group_by(ProductVariant.product_id)).all():
            st = db.scalar(select(CarDetail.status).where(CarDetail.product_id == pid))
            since_d = since.date() if hasattr(since, "date") else since
            if since_d and st not in ("sold",) and (today - since_d).days >= limit:
                aged += 1
        cards.append({"key": "cars_aging", "ar": f"قاعدة أكتر من {limit} يوم", "en": f"Sitting over {limit} days",
                      "value": aged, "href": "/cars"})
        # مستندات قربت تنتهي: رخصة/تأمين/فحص
        from app.models import CarDocument
        docs_due = db.scalar(select(func.count()).select_from(CarDocument).where(
            CarDocument.expires_on.is_not(None), CarDocument.expires_on <= today + timedelta(days=30))) or 0
        cards.append({"key": "car_docs_due", "ar": "مستندات تنتهي (٣٠ يوم)", "en": "Documents expiring (30d)",
                      "value": docs_due, "href": "/cars"})
        others = sum(v for k, v in rows.items() if k not in ("available", "reserved", "sold", "service"))
        if others:
            cards.append({"key": "cars_other", "ar": "حالات أخرى", "en": "Other statuses", "value": others, "href": "/cars"})

    if is_enabled(db, "electronics") or is_enabled(db, "mobiles") or is_enabled(db, "appliances"):
        in_stock = db.scalar(select(func.count()).select_from(ElectronicUnit).where(ElectronicUnit.status == "in_stock")) or 0
        expiring = db.scalar(select(func.count()).select_from(ElectronicUnit).where(
            ElectronicUnit.warranty_until.is_not(None),
            ElectronicUnit.warranty_until <= today + timedelta(days=60))) or 0
        cards += [
            {"key": "units_in_stock", "ar": "أجهزة في المخزن", "en": "Units in stock", "value": in_stock, "href": "/electronics"},
            {"key": "warranty_due", "ar": "ضمان قرب (٦٠ يوم)", "en": "Warranty ending (60d)", "value": expiring, "href": "/electronics"},
        ]

    if is_enabled(db, "restaurants"):
        rows = dict(db.execute(select(RestTable.status, func.count()).group_by(RestTable.status)).all())
        open_orders = db.scalar(select(func.count()).select_from(RestOrder).where(RestOrder.closed_at.is_(None))) or 0
        cards += [
            {"key": "tables_busy", "ar": "طاولات مشغولة", "en": "Tables busy", "value": rows.get("busy", 0), "href": "/restaurants"},
            {"key": "tables_free", "ar": "طاولات فاضية", "en": "Tables free", "value": rows.get("free", 0), "href": "/restaurants"},
            {"key": "orders_open", "ar": "طلبات مفتوحة", "en": "Open orders", "value": open_orders, "href": "/restaurants"},
        ]

    if is_enabled(db, "clothing"):
        # المخزون في stock_balances مش على الفاريانت: الرقم من نفس جدول الحركة
        low = db.scalar(
            select(func.count()).select_from(ProductVariant)
            .join(StockBalance, StockBalance.variant_id == ProductVariant.id)
            .where(ProductVariant.is_active.is_(True), ProductVariant.min_stock.is_not(None),
                   StockBalance.on_hand <= ProductVariant.min_stock)) or 0
        cards.append({"key": "sizes_low", "ar": "مقاسات قربت تخلص", "en": "Sizes running out", "value": low, "href": "/inventory"})

    return {"cards": cards}


# ===================================================================== مركز التقارير
# تقارير المعرض الحقيقية: النظرة العامة، المبيعات والأرباح، المخزون والراكد.
# قاعدة صارمة: أي رقم مالوش بيانات كفاية بيرجع None مع سبب بالعربي، والواجهة بتكتب «مش متاح بعد».
# مفيش رقم متخيل ولا تقدير.

def _car_rows(db: Session):
    """كل عربية في المعرض بصورتها الحقيقية: الحالة، التكلفة الحقيقية، سعر البيع، تاريخ الشراء."""
    from app.models import CarDetail, Product
    from app.api.cars import _cost_view, _canon_status
    out = []
    for det, prod in db.execute(select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)).all():
        cost = _cost_view(db, det, prod)
        out.append({
            "product_id": prod.id, "name": prod.name, "code": prod.code,
            "status": _canon_status(det.status),
            "purchase_date": det.purchase_date, "real_cost": float(cost["real_cost"] or 0),
            "asking": float(cost["asking_price"] or 0), "expected_profit": cost["expected_profit"],
            "days": (date.today() - det.purchase_date).days if det.purchase_date else None,
            "branch": det.branch,
        })
    return out


@router.get("/reports/center")
def reports_center(date_from: date | None = None, date_to: date | None = None,
                   branch: str | None = None, tz: int | None = None,
                   db: Session = Depends(get_db), user: User = Depends(PNL_VIEW)):
    """مركز التقارير — المرحلة الأولى: نظرة عامة + مبيعات وأرباح + مخزون وراكد، من البيانات الفعلية."""
    lo, hi = _day_bounds(date_from, date_to, tz_offset(tz))
    fin = _fin(db, user)
    cars = _car_rows(db)
    if branch:
        cars = [c for c in cars if (c["branch"] or "") == branch]

    # ---------- المبيعات والأرباح من نفس مصدر تقرير الفواتير (عقود + فواتير)
    # سقف عالي عن قصد: إجماليات المركز لازم تكون على كل الفترة، مش على أول صفحة
    sales = sales_invoices_report(date_from=date_from, date_to=date_to, warehouse_id=None,
                                  employee_id=None, limit=20000, tz=tz, db=db, user=user)
    rows = sales.get("invoices") or []
    T = sales.get("totals") or {}
    sold = [r for r in rows if r.get("kind") != "contract" or True]
    by_day: dict[str, float] = {}
    for r in rows:
        dt = r.get("date")
        d = (dt.date().isoformat() if hasattr(dt, "date") else str(dt or "")[:10])
        if d:
            by_day[d] = by_day.get(d, 0.0) + float(r.get("total") or 0)
    profit_by_row = [r for r in rows if r.get("profit") is not None]
    total_sales = float(T.get("sales") or 0)
    total_profit = float(T["gross_profit"]) if T.get("gross_profit") is not None else None
    units = float(T.get("units") or 0)
    discounts = float(T.get("discounts") or 0)

    # سيارات اتباعت في الفترة = صفوف العقود + بنود عربيات في الفواتير
    sold_cars = len([r for r in rows if r.get("kind") == "contract"])
    avg_profit = (total_profit / sold_cars) if (total_profit is not None and sold_cars) else None
    sold_rows = len([r for r in rows if r.get("total")])
    avg_price = (total_sales / sold_rows) if sold_rows else None

    # أعلى العربيات ربحًا في الفترة (قابلة للفتح على ملف العربية)
    top = sorted([r for r in rows if r.get("profit") is not None and float(r.get("profit") or 0) > 0],
                 key=lambda r: float(r.get("profit") or 0), reverse=True)[:10]
    top_cars = [{"number": r.get("number"), "customer": r.get("customer"), "seller": r.get("seller"),
                 "total": r.get("total"), "profit": r.get("profit"), "date": r.get("date"),
                 "id": r.get("id"), "kind": r.get("kind")} for r in top]

    # ---------- المخزون
    # العربية المرتجعة للمورد خرجت من المخزن: مش في العدد ومش في رأس المال
    in_stock = [c for c in cars if c["status"] in ("ready", "available", "in_preparation", "under_inspection", "reserved")
                and c["status"] != "returned_supplier" and (c.get("qty") is None or float(c.get("qty") or 0) > 0)]
    states = {}
    for c in cars:
        states[c["status"]] = states.get(c["status"], 0) + 1
    # رأس المال في المخزون = صافي حساب المخزون (1300) من الدفاتر — مدين − دائن — مش مجموع
    # تكاليف العربيات. المرتجع بيدائن 1300، فالكارت بينزل معاه بدل ما يفضل على الإجمالي القديم.
    capital = round(sum(c["real_cost"] for c in in_stock), 2)
    try:
        from app.models import Account as _Acc, JournalLine as _JL
        _dr, _cr = db.execute(select(func.coalesce(func.sum(_JL.debit), 0), func.coalesce(func.sum(_JL.credit), 0))
                              .join(_Acc, _Acc.id == _JL.account_id)
                              .where(_Acc.code == "1300")).one()
        capital = round(float(_d(_dr) - _d(_cr)), 2)
    except Exception:
        pass
    buckets = {"0-30": 0, "31-60": 0, "61-90": 0, "90+": 0}
    stale = []
    for c in in_stock:
        d = c["days"]
        if d is None:
            continue
        if d <= 30: buckets["0-30"] += 1
        elif d <= 60: buckets["31-60"] += 1
        elif d <= 90: buckets["61-90"] += 1
        else: buckets["90+"] += 1
        if d >= 90:
            stale.append({"product_id": c["product_id"], "name": c["name"], "code": c["code"],
                          "days": d, "real_cost": c["real_cost"], "asking": c["asking"],
                          "expected_profit": c["expected_profit"],
                          "advice": "مراجعة السعر" if (c["asking"] and c["real_cost"] and c["asking"] <= c["real_cost"]) else "خطة تسويق"})
    stale.sort(key=lambda x: (-(x["days"] or 0), -(x["real_cost"] or 0)))

    # ---------- الفلوس: سيولة ومديونيات (لو عنده صلاحية الأرقام)
    cash = None
    receivables = None
    if fin:
        try:
            from app.models import Account, JournalEntry, JournalLine
            cash_codes = ("1000", "1010", "1020")
            d, c = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                              .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                              .join(Account, Account.id == JournalLine.account_id)
                              .where(Account.code.in_(cash_codes))).one()
            cash = float(_d(d) - _d(c))
        except Exception:
            cash = None
        try:
            from app.api.statements import receivables_aging
            ag = receivables_aging(as_of=None, db=db, user=user)
            receivables = float(ag.get("total") or 0)
        except Exception:
            receivables = None

    def kpi(value, why=""):
        return {"value": None if value is None else round(float(value), 2), "why": why}

    overview = {
        "cars_in_stock": kpi(len(in_stock)),
        "cars_sold": kpi(sold_cars),
        "capital_in_stock": kpi(capital) if fin else kpi(None, "محتاج صلاحية الأرقام المالية"),
        "net_profit": kpi(total_profit) if fin else kpi(None, "محتاج صلاحية الأرقام المالية"),
        "cars_purchased": kpi(len([c for c in cars if c["purchase_date"] and (not lo or c["purchase_date"] >= lo.date())
                                   and (not hi or c["purchase_date"] < hi.date())])),
        "total_sales": kpi(total_sales) if fin else kpi(None, "محتاج صلاحية الأرقام المالية"),
        "customer_debts": kpi(receivables) if fin else kpi(None, "محتاج صلاحية الأرقام المالية"),
        "cash": kpi(cash) if fin else kpi(None, "محتاج صلاحية الأرقام المالية"),
    }
    # ---------- مقارنة بالفترة اللي قبلها + المشتريات في نفس الفترة
    prev = None
    purchases_total = None
    try:
        if lo and hi:
            span = hi - lo
            plo, phi = lo - span, lo
            prev_sales = db.scalar(select(func.coalesce(func.sum(SalesInvoice.total), 0))
                                   .where(SalesInvoice.status == "posted",
                                          SalesInvoice.created_at >= plo, SalesInvoice.created_at < phi)) or 0
            prev = {"sales": float(_d(prev_sales)),
                    "change_pct": (round((total_sales - float(_d(prev_sales))) / float(_d(prev_sales)) * 100, 1)
                                   if float(_d(prev_sales)) else None)}
        purchases_total = float(db.scalar(select(func.coalesce(func.sum(PurchaseInvoice.total), 0))
                                          .where(PurchaseInvoice.status == "posted",
                                                 PurchaseInvoice.created_at >= lo if lo else True,
                                                 PurchaseInvoice.created_at < hi if hi else True)) or 0)
    except Exception:
        prev, purchases_total = prev, purchases_total

    # ---------- الأقسام السبعة الباقية: كل قسم أرقام حقيقية، واللي مليش داتا بيقول «مش متاح بعد» بسبب
    def _kpi(label_ar, value, why="", money=False):
        return {"label": label_ar, "value": (None if value is None else round(float(value), 2)),
                "why": why, "money": money}

    def _tbl(head, rows, why=""):
        return {"head": head, "rows": rows, "why": why}

    # المشتريات: فواتير الموردين + دفعات العربيات في الفترة
    try:
        pstmt = select(PurchaseInvoice).where(PurchaseInvoice.status == "posted")
        if lo: pstmt = pstmt.where(PurchaseInvoice.created_at >= lo)
        if hi: pstmt = pstmt.where(PurchaseInvoice.created_at < hi)
        pinv = list(db.scalars(pstmt).all())
        p_total = sum(float(_d(x.total)) for x in pinv)
        sup_rows: dict[str, list] = {}
        for x in pinv:
            k = x.supplier_name or "بدون مورد"
            sup_rows.setdefault(k, [0, 0.0])
            sup_rows[k][0] += 1
            sup_rows[k][1] += float(_d(x.total))
        batches = list(db.scalars(select(CarBatch).where(CarBatch.received_on >= lo.date() if lo else True,
                                                        CarBatch.received_on < hi.date() if hi else True)).all())
        b_total = sum(float(_d(x.total_cost)) for x in batches)
        purchases_sec = {
            "kpis": [_kpi("فواتير شراء", len(pinv)), _kpi("إجمالي المشتريات", p_total, money=True),
                     _kpi("دفعات عربيات", len(batches)), _kpi("تكلفة الدفعات", b_total, money=True),
                     _kpi("متوسط الفاتورة", (p_total / len(pinv)) if pinv else None, money=True)],
            "table": _tbl(["المورد", "فواتير", "الإجمالي"],
                          [[k, v[0], round(v[1], 2)] for k, v in sorted(sup_rows.items(), key=lambda x: -x[1][1])[:15]],
                          "" if pinv else "مفيش فواتير شراء في الفترة"),
        }
    except Exception as e:
        purchases_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    # مستحق للموردين ومن العملاء: بيتحسبوا مرة واحدة قبل أي قسم بيستخدمهم
    payables = None
    try:
        payables = float(db.scalar(select(func.coalesce(func.sum(JournalLine.credit), 0) - func.coalesce(func.sum(JournalLine.debit), 0))
                                   .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                   .join(Account, Account.id == JournalLine.account_id)
                                   .where(Account.code == "2000")) or 0)
    except Exception:
        payables = None

    # المالية والخزينة: أرصدة الخزينة والبنوك، المديونيات، المصروفات
    try:
        cash_bal = {}
        for code, name_ar in db.execute(select(Account.code, Account.name_ar).where(Account.code.in_(("1000", "1010", "1020", "1100")))).all():
            dr, cr = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                                .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                .join(Account, Account.id == JournalLine.account_id)
                                .where(Account.code == code)).one()
            cash_bal[f"{code} {name_ar}"] = float(_d(dr) - _d(cr))
        exp_total = float(db.scalar(select(func.coalesce(func.sum(Expense.amount), 0))
                                    .where(Expense.status == "posted",
                                           Expense.created_at >= lo if lo else True,
                                           Expense.created_at < hi if hi else True)) or 0)
        money_sec = {
            "kpis": [_kpi("المصروفات في الفترة", exp_total, money=True), _kpi("مستحق للموردين", payables, money=True),
                     _kpi("مستحق من العملاء", receivables, money=True), _kpi("صافي الربح", total_profit, money=True)],
            "table": _tbl(["الحساب", "الرصيد"], [[k, round(v, 2)] for k, v in cash_bal.items()],
                          "" if cash_bal else "مفيش حسابات خزينة/بنوك مسجلة"),
        }
    except Exception as e:
        money_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    # الموظفين والعمولات
    try:
        pay_rows = list(db.scalars(select(PayrollEntry)).all())
        pay_total = sum(float(_d(getattr(x, "net", 0) or getattr(x, "total", 0) or 0)) for x in pay_rows)
        comm = float(db.scalar(select(func.coalesce(func.sum(CarDeal.salesperson_commission), 0))
                               .where(CarDeal.status == "sold")) or 0)
        broker = float(db.scalar(select(func.coalesce(func.sum(CarDeal.broker_commission), 0))
                                 .where(CarDeal.status == "sold")) or 0)
        staff_sec = {
            "kpis": [_kpi("مسيرات مرتبات", len(pay_rows) if pay_rows else None, "" if pay_rows else "مفيش مسيرات مرتبات"),
                     _kpi("إجمالي المرتبات", pay_total if pay_rows else None, "" if pay_rows else "مفيش مسيرات مرتبات", money=True),
                     _kpi("عمولات موظفين", comm if (comm or broker) else None, "" if (comm or broker) else "مفيش صفقات متباعة بعمولة", money=True),
                     _kpi("عمولات سماسرة", broker if (comm or broker) else None, "" if (comm or broker) else "مفيش صفقات متباعة بعمولة", money=True)],
            "table": _tbl(["البند", "القيمة"], [["عمولات موظفين (مبيعات)", round(comm, 2)], ["عمولات سماسرة", round(broker, 2)]],
                          "" if (comm or broker) else "مفيش عمولات مسجلة على صفقات متباعة"),
        }
    except Exception as e:
        staff_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    # العملاء والموردين
    try:
        custs = list(db.scalars(select(Customer).where(Customer.is_active.is_(True))).all())
        sup_list = list(db.scalars(select(Supplier).where(Supplier.is_active.is_(True))).all())
        by_cust = db.execute(select(SalesInvoice.customer_name, func.count(SalesInvoice.id), func.coalesce(func.sum(SalesInvoice.total), 0))
                             .where(SalesInvoice.status == "posted", SalesInvoice.customer_name.is_not(None))
                             .group_by(SalesInvoice.customer_name).order_by(func.coalesce(func.sum(SalesInvoice.total), 0).desc()).limit(15)).all()
        by_sup = db.execute(select(PurchaseInvoice.supplier_name, func.count(PurchaseInvoice.id), func.coalesce(func.sum(PurchaseInvoice.total), 0))
                            .where(PurchaseInvoice.status == "posted", PurchaseInvoice.supplier_name.is_not(None))
                            .group_by(PurchaseInvoice.supplier_name).order_by(func.coalesce(func.sum(PurchaseInvoice.total), 0).desc()).limit(15)).all()
        people_sec = {
            "kpis": [_kpi("عملاء مسجلين", len(custs)), _kpi("موردين مسجلين", len(sup_list)),
                     _kpi("مستحق من العملاء", receivables, money=True), _kpi("مستحق للموردين", payables, money=True)],
            "table": _tbl(["الاسم", "فواتير", "الإجمالي"],
                          [[str(n), int(c), round(float(t), 2)] for n, c, t in by_cust]
                          + [[f"مورد: {n}", int(c), round(float(t), 2)] for n, c, t in by_sup],
                          "" if (by_cust or by_sup) else "مفيش فواتير باسماء عملاء أو موردين في النظام"),
        }
    except Exception as e:
        people_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    # الفحص والصيانة
    try:
        jobs = list(db.scalars(select(CarJob)).all())
        open_jobs = [j for j in jobs if (getattr(j, "status", "") or "") not in ("done", "closed", "cancelled")]
        job_total = sum(float(_d(getattr(j, "total", 0) or 0)) for j in jobs)
        service_sec = {
            "kpis": [_kpi("أوامر شغل", len(jobs) if jobs else None, "" if jobs else "مفيش أوامر شغل مسجلة"),
                     _kpi("مفتوحة", len(open_jobs) if jobs else None, "" if jobs else "مفيش أوامر شغل مسجلة"),
                     _kpi("قيمة الأعمال", job_total if jobs else None, "" if jobs else "مفيش أوامر شغل مسجلة", money=True)],
            "table": _tbl(["الحالة", "العدد"],
                          [[k, len([j for j in jobs if (getattr(j, "status", "") or "") == k])]
                           for k in sorted({(getattr(j, "status", "") or "غير محدد") for j in jobs})],
                          "" if jobs else "مفيش أوامر شغل مسجلة"),
        }
    except Exception as e:
        service_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    # التنبيهات الذكية
    try:
        alerts_rows = []
        if stale:
            alerts_rows.append([f"عربيات راكدة أكتر من ٩٠ يوم: {len(stale)}", "راجع السعر أو اعمل خطة تسويق"])
        try:
            from app.api.statements import receivables_aging
            ag = receivables_aging(as_of=None, db=db, user=user)
            over = ag.get("overdue_total") or ag.get("overdue") or None
            if over:
                alerts_rows.append([f"مديونيات متأخرة: {round(float(over), 2)}", "تحصيل من شاشة الآجل"])
        except Exception:
            pass
        low = db.execute(select(ProductVariant.product_id, func.count(ProductVariant.id))
                         .where(ProductVariant.is_active.is_(True)).group_by(ProductVariant.product_id)).all()
        if not alerts_rows:
            alerts_rows.append(["مفيش تنبيهات دلوقتي", "كل المؤشرات داخل الحدود"])
        alerts_sec = {"kpis": [_kpi("عدد التنبيهات", len(alerts_rows))],
                      "table": _tbl(["التنبيه", "الإجراء"], alerts_rows)}
    except Exception as e:
        alerts_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    # تقارير الفروع
    try:
        brs = list(db.scalars(select(Branch).where(Branch.is_active.is_(True))).all())
        rows_br = []
        for br in brs:
            cnt = len([c for c in cars if (c["branch"] or "") == br.name])
            rows_br.append([br.name, cnt])
        branches_sec = {"kpis": [_kpi("فروع", len(brs) if brs else None, "" if brs else "مفيش فروع مسجلة")],
                        "table": _tbl(["الفرع", "عربيات"], rows_br, "" if brs else "مفيش فروع مسجلة")}
    except Exception as e:
        branches_sec = {"kpis": [], "table": _tbl([], [], f"مش متاح بعد: {e}")}

    return {
        "compare": prev,
        "sections": {"purchases": purchases_sec, "money": money_sec, "staff": staff_sec,
                     "people": people_sec, "service": service_sec, "alerts": alerts_sec,
                     "branches": branches_sec},
        "purchases_total": purchases_total if fin else None,
        "period": {"from": date_from.isoformat() if date_from else None, "to": date_to.isoformat() if date_to else None},
        "overview": overview,
        "sales": {
            "total_sales": total_sales if fin else None,
            "total_profit": total_profit if fin else None,
            "units": units, "cars_sold": sold_cars, "discounts": discounts if fin else None,
            "avg_profit_per_car": avg_profit if fin else None,
            "avg_sale_price": avg_price if fin else None,
            "by_day": [{"date": d, "total": round(v, 2)} for d, v in sorted(by_day.items())],
            "top_cars": top_cars,
            "rows_shown": len(rows), "complete": sales.get("complete"),
        },
        "stock": {
            "states": states, "in_stock": len(in_stock),
            "capital": capital if fin else None,
            "buckets": buckets, "stale": stale[:50], "stale_count": len(stale),
        },
        "branches": sorted({c["branch"] for c in cars if c["branch"]}),
    }
