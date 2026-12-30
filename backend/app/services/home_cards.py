"""كروت الرئيسية: الإعداد بيقول إيه اللي يظهر، والملف ده بيجيب أرقامه من القاعدة.

كل رقم هنا مقروء من الجداول اللي الشاشات بتقرا منها (فواتير البيع المرحّلة، دفتر المخزون،
دفتر اليومية للحسابات 4000/4100/5000، وجداول العربيات)، فمفيش رقم متحسب مرتين بطريقتين.
النوع اللي مالوش كروت أرقام بيرجع كروته زي ما هي (لينكات) من غير ما نخترع أرقام.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (Account, CarDetail, CarDocument, CarExpense, CarReservation, Color,
                        JournalEntry, JournalLine, Product, ProductVariant, SalesInvoice,
                        SalesInvoiceLine, Size)
from app.services.quantities import variant_stock
from app.services.valuation import variant_costs

ZERO = Decimal("0")
WEEK = 7
INSPECTION_WINDOW = 14
MONTHS = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو", 7: "يوليو",
          8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}
DOCUMENT_WINDOW = 30


def _d(value) -> Decimal:
    return Decimal(str(value or 0))


def _money(value) -> str:
    return f"{_d(value).quantize(Decimal('1')):,}"


def _qty(value) -> str:
    n = _d(value)
    return f"{n.quantize(Decimal('1')):,}" if n == n.to_integral_value() else f"{n.normalize():,f}"


# ------------------------------------------------------------------ الأساس اللي كلهم بيقروا منه
def _local_today(tz: int) -> date:
    """تاريخ المحل مش تاريخ السيرفر: created_at مخزّن UTC، والفرق بييجي من المتصفح."""
    return (datetime.utcnow() + timedelta(minutes=tz)).date()


def _day_window(day: date, tz: int) -> tuple[datetime, datetime]:
    """حدود اليوم المحلي معبّر عنها بـ UTC عشان تتقارن بعمود created_at مباشرة."""
    start = datetime.combine(day, time.min) - timedelta(minutes=tz)
    return start, start + timedelta(days=1)


def _posted_between(db: Session, start: datetime, end: datetime):
    return db.scalars(select(SalesInvoice).where(
        SalesInvoice.status == "posted",
        SalesInvoice.created_at >= start,
        SalesInvoice.created_at < end)).all()


def _booked(db: Session, code: str, day_from: date, day_to: date) -> Decimal:
    debit, credit = db.execute(
        select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == code, JournalEntry.entry_date >= day_from,
               JournalEntry.entry_date <= day_to)).one()
    return _d(debit) - _d(credit)


def _car_product_ids(db: Session) -> set[int]:
    return set(db.scalars(select(CarDetail.product_id)))


def _variant_rows(db: Session, exclude_cars: bool = True):
    """صف لكل مقاس/لون: الصنف، المخزون، الحد الأدنى، واللون والمقاس بالنص.

    exclude_cars: العربية مالهاش مقاس/لون، فمابتظهرش في كروت الملابس.
    """
    car_ids = _car_product_ids(db) if exclude_cars else set()
    stock = variant_stock(db)
    sizes = {s.id: s.name for s in db.scalars(select(Size))}
    colors = {c.id: c.name for c in db.scalars(select(Color))}
    out = []
    for variant, product in db.execute(
            select(ProductVariant, Product).join(Product, Product.id == ProductVariant.product_id)
            .where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
            .order_by(Product.name, ProductVariant.id)):
        if product.id in car_ids:
            continue
        row = stock.get(variant.id) or {}
        out.append({"variant": variant, "product": product,
                    "on_hand": _d(row.get("on_hand", ZERO)),
                    "size": sizes.get(variant.size_id, ""), "color": colors.get(variant.color_id, "")})
    return out


def _car_products(db: Session):
    """المنتجات اللي عليها تفاصيل عربية (العربية = صنف عادي + صف تفاصيل)."""
    return db.execute(select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)
                      .where(Product.is_active.is_(True))).all()


# ------------------------------------------------------------------ كروت الملابس
def sales_today(db: Session, tz: int = 0) -> dict:
    today = _local_today(tz)
    invoices = _posted_between(db, *_day_window(today, tz))
    total = sum((_d(i.total) for i in invoices), ZERO)
    before = sum((_d(i.total) for i in _posted_between(db, *_day_window(today - timedelta(days=1), tz))), ZERO)
    tone, hint = "flat", (f"{len(invoices):,} فاتورة" if len(invoices) == 1 else f"{len(invoices):,} فواتير")
    if before > 0:
        change = (total - before) / before * 100
        tone = "up" if change >= 0 else "bad"
        hint = f"{'+' if change >= 0 else '−'}{abs(change):.1f}% عن أمس"
    return {"value": _money(total), "unit": "ج.م", "hint": hint, "tone": tone}


def profit_today(db: Session, tz: int = 0) -> dict:
    """نفس تعريف الربح في /reports/dashboard: إيراد 4000 ناقص مرتجع 4100 ناقص تكلفة 5000.

    _booked بيرجع (مدين - دائن)، فالإيراد سالب والمرتجع والتكلفة موجبين.
    """
    today = _local_today(tz)
    revenue = -_booked(db, "4000", today, today) - _booked(db, "4100", today, today)
    cogs = _booked(db, "5000", today, today)
    profit = revenue - cogs
    return {"value": _money(profit), "unit": "ج.م", "hint": "بعد تكلفة البضاعة", "tone": "flat"}


def pieces_today(db: Session, tz: int = 0) -> dict:
    today = _local_today(tz)
    ids = [i.id for i in _posted_between(db, *_day_window(today, tz))]
    if not ids:
        return {"value": "0", "unit": "قطعة", "hint": "مفيش بيع النهاردة", "tone": "flat"}
    qty = db.scalar(select(func.coalesce(func.sum(SalesInvoiceLine.qty), 0))
                    .where(SalesInvoiceLine.invoice_id.in_(ids)))
    plural = "فاتورة" if len(ids) == 1 else "فواتير"
    return {"value": _qty(qty), "unit": "قطعة", "hint": f"{len(ids):,} {plural}", "tone": "flat"}


def low_stock(db: Session, tz: int = 0, limit: int = 4) -> dict:
    rows = [r for r in _variant_rows(db)
            if r["variant"].min_stock is not None and ZERO < r["on_hand"] <= _d(r["variant"].min_stock)]
    rows.sort(key=lambda r: r["on_hand"])
    out = [{"title": r["product"].name,
            "sub": " / ".join(x for x in (r["color"], r["size"]) if x) or r["variant"].sku,
            "value": f"باقي {_qty(r['on_hand'])}",
            "tone": "bad" if r["on_hand"] <= _d(r["variant"].min_stock) / 2 else "warn"} for r in rows[:limit]]
    return {"rows": out, "footer": f"{len(rows):,} مقاس تحت الحد الأدنى" if rows else "مفيش مقاس تحت الحد الأدنى"}


def missing_sizes(db: Session, tz: int = 0, limit: int = 4) -> dict:
    rows = [r for r in _variant_rows(db) if r["variant"].min_stock is not None and r["on_hand"] == ZERO]
    items = [{"label": f"{r['product'].name} — {r['size'] or r['color'] or r['variant'].sku}", "tone": "bad"}
             for r in rows[:limit]]
    return {"items": items}


def best_movers(db: Session, tz: int = 0, days: int = WEEK, limit: int = 3) -> dict:
    since = _day_window(_local_today(tz) - timedelta(days=days - 1), tz)[0]
    rows = db.execute(
        select(Color.name, Size.name, func.coalesce(func.sum(SalesInvoiceLine.qty), 0))
        .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
        .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
        .outerjoin(Color, Color.id == ProductVariant.color_id)
        .outerjoin(Size, Size.id == ProductVariant.size_id)
        .where(SalesInvoice.status == "posted", SalesInvoice.created_at >= since,
               ProductVariant.product_id.not_in(_car_product_ids(db) or {0}))
        .group_by(Color.name, Size.name)).all()
    total = sum((_d(q) for _, _, q in rows), ZERO)
    rows = sorted(((c, s, _d(q)) for c, s, q in rows), key=lambda x: -x[2])[:limit]
    out = []
    for color, size, q in rows:
        share = int(round(float(q / total * 100))) if total > 0 else 0
        out.append({"label": " / ".join(x for x in (color, size) if x) or "—",
                    "value": f"{share}%", "pct": share})
    return {"rows": out, "note": f"آخر {days} أيام"}


def recent_invoices(db: Session, tz: int = 0, limit: int = 4) -> dict:
    # فاتورة بإجمالي صفر مش بيعة حقيقية (سلة فاضية أو محاولة فشلت) — مش بتتحسب في الحركة
    invoices = db.scalars(select(SalesInvoice).where(SalesInvoice.status == "posted",
                                                     SalesInvoice.total > 0)
                          .order_by(SalesInvoice.created_at.desc(), SalesInvoice.id.desc())
                          .limit(limit)).all()
    rows = []
    for i in invoices:
        at = i.created_at.strftime("%H:%M") if i.created_at else ""
        rows.append({"title": i.number, "sub": f"{i.customer_name or 'عميل نقدي'} · {at}",
                     "value": _money(i.total), "tone": "flat"})
    total = sum((_d(i.total) for i in _posted_between(db, *_day_window(_local_today(tz), tz))), ZERO)
    return {"rows": rows, "footer": f"إجمالي اليوم {_money(total)} ج.م"}


# ------------------------------------------------------------------ كروت معرض السيارات
def _clean_name(name: str | None) -> str:
    """اسم العربية للعرض: لو السنة مكررة في آخر الاسم بنشيل التكرار."""
    import re as _re
    return _re.sub(r"\b((?:19|20)\d{2})\s+\1$", r"\1", (name or "").strip())


def _car_status_counts(db: Session) -> dict[str, int]:
    return {status: count for status, count in
            db.execute(select(CarDetail.status, func.count()).group_by(CarDetail.status)).all()}


def cars_available(db: Session, tz: int = 0) -> dict:
    """المتاحة للبيع = ready + available. «في المعرض» = اللي لسه فيه، مش المباعة والمتسلمة."""
    counts = _car_status_counts(db)
    # الحالة عند المعرض خانة نص حر، فالمتاح = كل اللي مش في حالة مانعة من البيع
    # (زي car_deals.BLOCKING). كده الرقم ما يناقضش «من كام في المعرض».
    blocking = {"sold", "delivered", "service", "inspection", "under_purchase", "received", "reserved"}
    total = sum(counts.values())
    in_showroom = total - counts.get("sold", 0) - counts.get("delivered", 0)
    available = sum(n for st, n in counts.items() if (st or "").strip().lower() not in blocking)
    return {"value": f"{available:,}", "unit": "عربية",
            "hint": f"من {in_showroom:,} في المعرض" if in_showroom else "مفيش عربيات في المعرض",
            "tone": "flat"}


def cars_reserved(db: Session, tz: int = 0) -> dict:
    counts = _car_status_counts(db)
    deposits = db.scalar(select(func.coalesce(func.sum(CarReservation.amount), 0))
                         .where(CarReservation.status == "active"))
    return {"value": f"{counts.get('reserved', 0):,}", "unit": "عربية",
            "hint": f"عربون {_money(deposits)} ج.م", "tone": "warn" if counts.get("reserved") else "flat"}


def cars_sold(db: Session, tz: int = 0) -> dict:
    counts = _car_status_counts(db)
    total = sum(counts.values())
    return {"value": f"{counts.get('sold', 0):,}", "unit": "عربية",
            "hint": f"من إجمالي {total:,} عربية اتسجلت" if total else "مفيش عربيات مسجلة", "tone": "flat"}


def cars_in_workshop(db: Session, tz: int = 0) -> dict:
    counts = _car_status_counts(db)
    workshop = counts.get("workshop", 0) + counts.get("maintenance", 0)
    return {"value": f"{workshop:,}", "unit": "عربية", "hint": "سمكرة وترميم",
            "tone": "warn" if workshop else "flat"}


def inspection_due(db: Session, tz: int = 0, days: int = INSPECTION_WINDOW, limit: int = 4) -> dict:
    today = _local_today(tz)
    rows = db.execute(select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)
                      .where(CarDetail.inspection_due.is_not(None),
                             CarDetail.inspection_due <= today + timedelta(days=days))
                      .order_by(CarDetail.inspection_due)).all()
    out = []
    for detail, product in rows[:limit]:
        left = (detail.inspection_due - today).days
        value = f"متأخر {-left} يوم" if left < 0 else ("النهاردة" if left == 0 else f"بعد {left} يوم")
        out.append({"title": _clean_name(product.name),
                    "sub": " · ".join(x for x in (detail.plate_no, "فحص") if x),
                    "value": value, "tone": "bad" if left <= 3 else "warn"})
    return {"rows": out, "footer": f"{len(rows):,} عربية مستحقة خلال {days} يوم" if rows else "مفيش فحص مستحق"}


def documents_expiring(db: Session, tz: int = 0, days: int = DOCUMENT_WINDOW, limit: int = 4) -> dict:
    today = _local_today(tz)
    kinds = {"licence": "رخصة", "insurance": "تأمين", "registration": "ترخيص"}
    rows = db.execute(select(CarDocument, Product).join(Product, Product.id == CarDocument.product_id)
                      .where(CarDocument.expires_on.is_not(None),
                             CarDocument.expires_on <= today + timedelta(days=days))
                      .order_by(CarDocument.expires_on)).all()
    items = []
    for doc, product in rows[:limit]:
        left = (doc.expires_on - today).days
        items.append({"label": f"{_clean_name(product.name)} — {kinds.get(doc.kind, doc.kind)} · {doc.expires_on.day} {MONTHS[doc.expires_on.month]}",
                      "tone": "bad" if left <= 7 else "warn"})
    return {"items": items}


def capital_tied(db: Session, tz: int = 0) -> dict:
    """رأس المال المحبوس: قيمة المخزون بالتكلفة + المصاريف المرسملة على العربيات."""
    car_ids = {detail.product_id for detail, _ in _car_products(db)}
    if not car_ids:
        return {"value": "0", "unit": "ج.م", "rows": [], "hint": "مفيش عربيات في المعرض"}
    stock = variant_stock(db)
    costs = variant_costs(db)
    variants = {v.id: v for v in db.scalars(select(ProductVariant).where(ProductVariant.product_id.in_(car_ids)))}
    value = ZERO
    count = 0
    for vid, variant in variants.items():
        on_hand = _d((stock.get(vid) or {}).get("on_hand", ZERO))
        cost = costs.get(vid)
        if on_hand > 0:
            count += int(on_hand)
        if cost is not None:
            value += cost * on_hand
    expenses = _d(db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                            .where(CarExpense.capitalised.is_(True), CarExpense.product_id.in_(car_ids))))
    return {"value": _money(value + expenses), "unit": "ج.م",
            "rows": [{"label": "قيمة شراء العربيات المتاحة", "value": _money(value)},
                     {"label": "مصاريف وترميمات مرسملة", "value": _money(expenses)}],
            "hint": f"على {count:,} عربية في المعرض"}


def profit_per_car(db: Session, tz: int = 0, limit: int = 4) -> dict:
    """ربح العربية: المبيعات ناقص التكلفة والمصاريف والعمولة."""
    car_ids = {detail.product_id for detail, _ in _car_products(db)}
    if not car_ids:
        return {"rows": [], "footer": "مفيش عربيات مباعة"}
    rows = db.execute(
        select(Product.id, Product.name,
               func.coalesce(func.sum(SalesInvoiceLine.line_total), 0),
               func.coalesce(func.sum(SalesInvoiceLine.unit_cost * SalesInvoiceLine.costed_qty), 0),
               func.coalesce(func.sum(SalesInvoiceLine.qty), 0))
        .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
        .where(SalesInvoice.status == "posted", Product.id.in_(car_ids))
        .group_by(Product.id, Product.name)).all()
    expenses: dict[int, Decimal] = {}
    for pid, amount in db.execute(select(CarExpense.product_id, func.coalesce(func.sum(CarExpense.amount), 0))
                                  .where(CarExpense.product_id.in_(car_ids)).group_by(CarExpense.product_id)):
        expenses[pid] = _d(amount)
    commissions = {d.product_id: _d(d.commission_amount) for d, _ in _car_products(db)}
    out = []
    for pid, name, sold, cost, qty in rows:
        profit = _d(sold) - _d(cost) - expenses.get(pid, ZERO) - commissions.get(pid, ZERO)
        out.append({"title": name, "sub": f"تكلفة {_money(_d(cost) + expenses.get(pid, ZERO))}",
                    "value": f"{'+' if profit >= 0 else '−'}{_money(abs(profit))}",
                    "tone": "up" if profit >= 0 else "bad", "_profit": profit})
    out.sort(key=lambda r: -r["_profit"])
    avg = (sum((r["_profit"] for r in out), ZERO) / len(out)) if out else ZERO
    for row in out:
        row.pop("_profit", None)
    footer = f"متوسط الربح {_money(avg)} ج.م للعربية" if out else "مفيش عربيات مباعة"
    return {"rows": out[:limit], "footer": footer}


# ------------------------------------------------------------------ التجميع
RESOLVERS = {
    "clothing.sales_today": sales_today,
    "clothing.profit_today": profit_today,
    "clothing.pieces_today": pieces_today,
    "clothing.low_stock": low_stock,
    "clothing.missing_sizes": missing_sizes,
    "clothing.best_movers": best_movers,
    "clothing.recent_invoices": recent_invoices,
    "cars.available": cars_available,
    "cars.reserved": cars_reserved,
    "cars.sold": cars_sold,
    "cars.in_workshop": cars_in_workshop,
    "cars.inspection_due": inspection_due,
    "cars.documents_expiring": documents_expiring,
    "cars.capital": capital_tied,
    "cars.profit_per_car": profit_per_car,
}


def build(db: Session, specs: list[dict], tz: int = 0) -> list[dict]:
    """كل كارت في الإعداد بيرجع بنفس مفاتيحه + data من القاعدة (أو من غير data لو مالوش مصدر)."""
    cards = []
    for spec in specs:
        card = dict(spec)
        source = spec.get("source")
        resolver = RESOLVERS.get(source) if source else None
        if resolver is not None:
            try:
                card["data"] = resolver(db, tz=tz)
            except Exception:  # كارت واحد مايوقعش الصفحة كلها
                card["data"] = {"rows": [], "footer": "تعذر قراءة الرقم"}
        cards.append(card)
    return cards
