"""رد الأموال — استرجاع عربية مباعة.

طلب الاسترجاع واعتماده وتنفيذه ثلاث حالات منفصلة: الطلب بيانات بس (مفيش فلوس ولا مخزون)،
والاعتماد مش تنفيذ، والتنفيذ بيمشي على محرك المرتجعات الموجود (مستند مرتجع + حركة مخزون + قيد)،
فالفاتورة الأصلية ما بتتعدلش ولا بتتحذف.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.returns import ReturnIn, ReturnLineIn, return_sale
from app.core.database import get_db
from app.models import (CarDetail, CarRefund, Company, Customer, Product, ProductVariant, SalesInvoice, SalesInvoiceLine,
                        SalesReturn, SalesReturnLine, User)

VIEW = require_permission("cars.view")
CREATE = require_permission("cars.update")
EXECUTE = require_permission("sales.refund")

router = APIRouter(prefix="/cars", tags=["cars-refunds"])

STATUS_AR = {"pending_review": "قيد المراجعة", "approved": "معتمد", "rejected": "مرفوض",
             "paid": "اتنفذ", "cancelled": "ملغي"}
KIND_AR = {"car_return": "استرجاع عربية مباعة", "reservation": "إلغاء حجز ورد العربون",
           "other": "رد مبلغ آخر"}


def _cid(db: Session) -> int:
    cid = db.scalar(select(Company.id).limit(1))
    if cid is None:
        raise HTTPException(400, "مفيش شركة مسجلة")
    return cid


def _view(db: Session, r: CarRefund) -> dict:
    inv = db.get(SalesInvoice, r.invoice_id) if r.invoice_id else None
    cust = db.get(Customer, r.customer_id) if r.customer_id else None
    prod = db.get(Product, r.product_id) if r.product_id else None
    return {"id": r.id, "number": r.number, "kind": r.kind, "kind_ar": KIND_AR.get(r.kind, r.kind),
            "status": r.status, "status_ar": STATUS_AR.get(r.status, r.status),
            "invoice_id": r.invoice_id, "invoice_number": inv.number if inv else None,
            "reservation_id": getattr(r, "reservation_id", None),
            "customer_name": cust.name if cust else None,
            "product_id": r.product_id, "car": prod.name if prod else None,
            "amount": float(r.amount or 0), "cash_amount": float(r.cash_amount or 0),
            # إلغاء حجز: تلات أرقام صريحة — العربون، المردود، والمحتجز كرسوم إلغاء
            "deposit_amount": float(r.paid_on_invoice or 0) if (r.kind or "") == "reservation" else None,
            "forfeited_amount": float(getattr(r, "forfeited_amount", 0) or 0),
            "credit_amount": float(r.credit_amount or 0), "paid_on_invoice": float(r.paid_on_invoice or 0),
            "reason": r.reason, "car_condition": r.car_condition, "note": r.note,
            "method_code": r.method_code, "return_number": r.return_number,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "created_by": r.created_by_name, "reviewed_by": r.reviewed_by_name,
            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            "approved_by": r.approved_by_name, "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "paid_at": r.paid_at.isoformat() if r.paid_at else None}


class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # النوع: استرجاع عربية (مربوط بفاتورة) · إلغاء حجز (مربوط بحجز وعربون) · رد مبلغ آخر (مربوط بفاتورة برضه)
    kind: str = "car_return"
    invoice_number: str | None = Field(default=None, max_length=40)
    reservation_id: int | None = None
    amount: Decimal = Field(gt=0, le=999999999)
    reason: str | None = Field(default=None, max_length=300)
    car_condition: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)


class PayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method_code: str = Field(max_length=30)
    wallet_id: int | None = None
    note: str | None = Field(default=None, max_length=500)


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool = True
    note: str | None = Field(default=None, max_length=300)


def _refundable(db: Session, inv: SalesInvoice, line: SalesInvoiceLine) -> Decimal:
    """المستحق للرد على السطر: صافي السطر ناقص اللي اترد قبل كده (مرتجعات + طلبات منفذة)."""
    prior = db.scalar(select(func.coalesce(func.sum(SalesReturnLine.refund_amount), 0))
                      .where(SalesReturnLine.invoice_line_id == line.id)) or 0
    return (Decimal(str(line.line_total or 0)) - Decimal(str(prior))).quantize(Decimal("0.01"))


def _paid_pool(db: Session, inv: SalesInvoice) -> Decimal:
    """اللي اتدفع فعلًا على الفاتورة (كاش/بنك/بطاقة) ناقص اللي اترد نقدي قبل كده.

    الرد النقدي ما يزيدش عن الرقم ده — الباقي مديونية بتتقفل، مش فلوس بتخرج.
    """
    from app.models import SalesPayment
    paid = Decimal(str(db.scalar(select(func.coalesce(func.sum(SalesPayment.amount), 0))
                                  .where(SalesPayment.invoice_id == inv.id)) or 0))
    refunded = Decimal(str(db.scalar(select(func.coalesce(func.sum(SalesReturn.refund_total), 0))
                                     .where(SalesReturn.invoice_id == inv.id,
                                            SalesReturn.method_id.is_not(None))) or 0))
    pool = paid - refunded
    if paid > Decimal(str(inv.total or 0)) + Decimal("0.01"):
        raise HTTPException(422, "الفاتورة اتدفع عليها أكتر من قيمتها — راجع المدفوعات قبل الرد")
    return max(pool, Decimal(0))


def _create_reservation_refund(data: RefundIn, db: Session, user, cid: int) -> dict:
    """إلغاء حجز ورد العربون: الطلب مربوط بالحجز، والمبلغ ما يزيدش عن العربون المحصّل."""
    from app.models import CarReservation
    if data.reservation_id is None:
        raise HTTPException(422, "اختار الحجز اللي هيتلغى — كل طلب إلغاء حجز مربوط بحجز")
    res = db.get(CarReservation, data.reservation_id)
    if res is None:
        raise HTTPException(404, "الحجز مش موجود")
    if res.status != "active":
        raise HTTPException(409, "الحجز ده مش نشط — اتلغى أو اتحوّل لبيع قبل كده")
    open_req = db.scalar(select(CarRefund).where(CarRefund.reservation_id == res.id,
                                                 CarRefund.status.in_(("pending_review", "approved"))))
    if open_req is not None:
        raise HTTPException(409, f"فيه طلب إلغاء حجز مفتوح على الحجز ده ({open_req.number})")
    deposit = Decimal(str(res.amount or 0))
    if deposit <= 0:
        raise HTTPException(422, "الحجز ده مفيهوش عربون محصّل — مفيش مبلغ يترد")
    if Decimal(str(data.amount)) > deposit:
        raise HTTPException(422, f"المبلغ أكبر من العربون المحصّل ({deposit})")
    n = (db.scalar(select(func.count(CarRefund.id)).where(CarRefund.company_id == cid)) or 0) + 1
    row = CarRefund(company_id=cid, number=f"RFD-{n:06d}", kind="reservation", status="pending_review",
                    reservation_id=res.id, product_id=res.product_id, amount=Decimal(str(data.amount)),
                    paid_on_invoice=deposit, reason=data.reason or "إلغاء حجز", note=data.note,
                    created_by_id=user.id, created_by_name=user.username)
    db.add(row)
    db.flush()
    db.commit()
    return _view(db, row)


@router.get("/refunds")
def list_refunds(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(CarRefund)
    if status:
        stmt = stmt.where(CarRefund.status == status)
    rows = db.scalars(stmt.order_by(CarRefund.id.desc()).limit(200)).all()
    return {"refunds": [_view(db, r) for r in rows],
            "statuses": [{"value": k, "label": v} for k, v in STATUS_AR.items()],
            "counts": {k: db.scalar(select(func.count(CarRefund.id)).where(CarRefund.status == k)) or 0
                       for k in STATUS_AR}}


@router.get("/refunds/supplier-returns")
def supplier_returns(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """مرتجعات الموردين: نفس مستند `PurchaseReturn` اللي بيعدّل رصيد المورد والمخزون.

    القسم ده بيعرضها جوه موديول رد الأموال؛ الإنشاء من شاشة المرتجعات → «مرتجع مشتريات».
    """
    from app.models import PurchaseReturn, PurchaseInvoice, Supplier
    rows = db.scalars(select(PurchaseReturn).order_by(PurchaseReturn.id.desc())).all()
    out = []
    for r in rows:
        inv = db.get(PurchaseInvoice, r.invoice_id) if r.invoice_id else None
        sup = db.get(Supplier, r.supplier_id) if r.supplier_id else None
        from app.models import JournalEntry
        _posted = db.scalar(select(JournalEntry.id).where(JournalEntry.source_type == "purchase_return",
                                                        JournalEntry.source_id == r.id)) is not None
        out.append({"id": r.id, "number": r.number,
                    "date": (r.created_at.date().isoformat() if getattr(r, "created_at", None) else None),
                    "supplier_name": (sup.name if sup is not None else None),
                    "invoice_number": (inv.number if inv is not None else None),
                    "total": float(r.total or 0), "note": r.note,
                    "status": ("canceled" if getattr(r, "canceled_at", None) else
                               ("posted" if _posted else "unposted")),
                    "status_ar": ("ملغي" if getattr(r, "canceled_at", None) else
                                  ("مرحّل" if _posted else "بدون قيد")),
                    "canceled": bool(getattr(r, "canceled_at", None)),
                    "cancel_reason": getattr(r, "cancel_reason", None)})
    return {"returns": out, "count": len(out),
            "total": float(sum(x["total"] for x in out))}


@router.get("/refunds/preview")
def refund_preview(invoice_number: str = "", db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """الفاتورة الأصلية قبل فتح الطلب: إجماليها والمدفوع عليها والمستحق للرد.

    شاشة الاسترجاع بتستخدمها عشان مبلغ «استرجاع عربية» يظهر مقفول على إجمالي الفاتورة
    بدل ما يكون خانة المستخدم بيكتب فيها.
    """
    cid = _cid(db)
    num = (invoice_number or "").strip()
    if not num:
        return {"found": False, "total": 0, "paid": 0, "refundable": 0}
    inv = db.scalar(select(SalesInvoice).where(SalesInvoice.company_id == cid, SalesInvoice.number == num))
    if inv is None:
        return {"found": False, "total": 0, "paid": 0, "refundable": 0, "reason": "مفيش فاتورة بالرقم ده"}
    line = db.scalar(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id).order_by(SalesInvoiceLine.id))
    due = _refundable(db, inv, line) if line is not None else Decimal(0)
    return {"found": True, "invoice_id": inv.id, "total": float(inv.total), "paid": float(_paid_pool(db, inv)),
            "refundable": float(due), "already_returned": due <= 0,
            "reason": "العربية دي اترجعت بالكامل قبل كده" if due <= 0 else None}


@router.post("/refunds", status_code=201)
def create_refund(data: RefundIn, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    cid = _cid(db)
    if data.kind not in KIND_AR:
        raise HTTPException(422, "نوع الطلب لازم يكون استرجاع عربية أو إلغاء حجز أو رد مبلغ آخر")
    if data.kind == "reservation":
        return _create_reservation_refund(data, db, user, cid)
    if not (data.invoice_number or "").strip():
        raise HTTPException(422, "كل طلب رد أموال لازم يكون مربوط بمعاملة أصلية — اكتب رقم الفاتورة")
    inv = db.scalar(select(SalesInvoice).where(SalesInvoice.company_id == cid,
                                               SalesInvoice.number == data.invoice_number.strip()))
    if inv is None:
        raise HTTPException(404, "مفيش فاتورة بالرقم ده")
    if inv.status != "posted":
        raise HTTPException(409, "الفاتورة مش مسجلة — مفيش استرجاع على فاتورة ملغاة أو مسودة")
    line = db.scalar(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id).order_by(SalesInvoiceLine.id))
    if line is None:
        raise HTTPException(409, "الفاتورة دي مالهاش سطور")
    variant = db.get(ProductVariant, line.variant_id)
    product_id = variant.product_id if variant else None
    open_req = db.scalar(select(CarRefund).where(CarRefund.invoice_id == inv.id,
                                                 CarRefund.status.in_(("pending_review", "approved"))))
    if open_req is not None:
        raise HTTPException(409, f"فيه طلب استرجاع مفتوح على الفاتورة دي ({open_req.number})")
    if data.kind == "other":
        due = _paid_pool(db, inv)
        if Decimal(str(data.amount)) > due:
            raise HTTPException(422, f"المبلغ أكبر من اللي اتدفع على الفاتورة ({due})")
        amount = Decimal(str(data.amount))
    else:
        # استرجاع العربية مش رد مبلغ: العربية بترجع المخزن والبيع كله بيتلغي، فالمبلغ مقفول
        # على إجمالي الفاتورة. اللي عايز يرجّع فلوس ويخلّي العربية معاه يستخدم «رد مبلغ آخر».
        due = _refundable(db, inv, line)
        if due <= 0:
            raise HTTPException(409, "العربية دي اترجعت بالكامل قبل كده")
        # المبلغ ما بيتصلحش بصمت: لو مش إجمالي الفاتورة الطلب بيترفض ويقول السبب
        amount = Decimal(str(inv.total))
        _asked = Decimal(str(data.amount or 0))
        if _asked != amount:
            raise HTTPException(422, "مبلغ الاسترجاع لازم يساوي إجمالي الفاتورة — لو العميل هياخد جزء "
                                     "ويكمّل معاه العربية استخدم «رد مبلغ آخر»")
    n = (db.scalar(select(func.count(CarRefund.id)).where(CarRefund.company_id == cid)) or 0) + 1
    row = CarRefund(company_id=cid, number=f"RFD-{n:06d}", kind=data.kind, status="pending_review",
                    invoice_id=inv.id, invoice_line_id=(line.id if data.kind == "car_return" else None),
                    customer_id=inv.customer_id,
                    product_id=product_id, amount=amount,
                    # المدفوع فعلًا على الفاتورة، مش إجماليها — الرقم ده بيستخدم في حساب الرد النقدي
                    paid_on_invoice=_paid_pool(db, inv), reason=data.reason,
                    car_condition=data.car_condition, note=data.note,
                    created_by_id=user.id, created_by_name=user.username)
    db.add(row)
    db.flush()
    db.commit()
    return _view(db, row)


@router.get("/refunds/summary")
def refunds_summary(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """لوحة تحكم رد الأموال: إجمالي المسترد، الطلبات بكل حالة، ولكل نوع، وآخر الحركات."""
    rows = db.scalars(select(CarRefund).order_by(CarRefund.id.desc()).limit(1000)).all()
    paid = [r for r in rows if r.status == "paid"]
    total_paid = sum((Decimal(str(r.amount or 0)) for r in paid), Decimal(0))
    by_kind = {}
    for k, label in KIND_AR.items():
        mine = [r for r in rows if (r.kind or "car_return") == k]
        by_kind[k] = {"label": label, "count": len(mine),
                      "amount": float(sum((Decimal(str(r.amount or 0)) for r in mine), Decimal(0))),
                      "paid": float(sum((Decimal(str(r.amount or 0)) for r in mine if r.status == "paid"), Decimal(0)))}
    by_method = {}
    for r in paid:
        code = r.method_code or "cash"
        by_method[code] = by_method.get(code, 0.0) + float(r.amount or 0)
    return {"total_paid": float(total_paid), "count": len(rows),
            "counts": {k: sum(1 for r in rows if r.status == k) for k in STATUS_AR},
            "pending_amount": float(sum((Decimal(str(r.amount or 0)) for r in rows
                                         if r.status in ("pending_review", "approved")), Decimal(0))),
            "by_kind": by_kind, "by_method": by_method,
            "recent": [_view(db, r) for r in rows[:8]]}


@router.get("/refunds/report")
def refunds_report(date_from: date | None = None, date_to: date | None = None,
                   db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """تقرير الاسترجاع: إجمالي كل شهر ولكل نوع، والحركات اللي اتنفذت فعلاً."""
    stmt = select(CarRefund)
    if date_from:
        stmt = stmt.where(CarRefund.created_at >= date_from)
    if date_to:
        stmt = stmt.where(CarRefund.created_at <= date_to)
    rows = db.scalars(stmt.order_by(CarRefund.id)).all()
    months: dict[str, dict] = {}
    for r in rows:
        key = r.created_at.strftime("%Y-%m") if r.created_at else "-"
        bucket = months.setdefault(key, {"month": key, "count": 0, "paid": 0.0, "pending": 0.0,
                                         "cash": 0.0, "credit": 0.0})
        bucket["count"] += 1
        amount = float(r.amount or 0)
        if r.status == "paid":
            bucket["paid"] += amount
            bucket["cash"] += float(r.cash_amount or 0)
            bucket["credit"] += float(r.credit_amount or 0)
        elif r.status in ("pending_review", "approved"):
            bucket["pending"] += amount
    return {"months": sorted(months.values(), key=lambda b: b["month"]),
            "by_kind": {k: {"label": v, "count": sum(1 for r in rows if (r.kind or "car_return") == k),
                            "amount": float(sum((Decimal(str(r.amount or 0)) for r in rows
                                                 if (r.kind or "car_return") == k), Decimal(0)))}
                        for k, v in KIND_AR.items()},
            "rows": [_view(db, r) for r in rows]}


@router.get("/refunds/{refund_id}")
def get_refund(refund_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    row = db.get(CarRefund, refund_id)
    if row is None:
        raise HTTPException(404, "الطلب مش موجود")
    return _view(db, row)


@router.post("/refunds/{refund_id}/review")
def review_refund(refund_id: int, data: ReviewIn, db: Session = Depends(get_db), user: User = Depends(EXECUTE)):
    row = db.get(CarRefund, refund_id)
    if row is None:
        raise HTTPException(404, "الطلب مش موجود")
    if row.status != "pending_review":
        raise HTTPException(409, "الطلب ده اتقرر فيه قبل كده")
    row.status = "approved" if data.approve else "rejected"
    row.reviewed_by_name, row.reviewed_at = user.username, datetime.utcnow()
    if data.note:
        row.note = ((row.note or "") + " | " + data.note).strip(" |")
    db.commit()
    return _view(db, row)


@router.post("/refunds/{refund_id}/execute")
def execute_refund(refund_id: int, data: PayIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(EXECUTE)):
    """التنفيذ: مرتجع بيع حقيقي على الفاتورة الأصلية (مخزون + قيد + رد من الطريقة المحددة)."""
    row = db.get(CarRefund, refund_id)
    if row is None:
        raise HTTPException(404, "الطلب مش موجود")
    if row.status != "approved":
        raise HTTPException(409, "مفيش تنفيذ قبل الاعتماد — الاعتماد مش تنفيذ")
    if row.kind == "reservation":
        return _execute_reservation_refund(row, data, db, user)
    if row.kind == "other":
        return _execute_other_refund(row, data, db, user)
    inv = db.get(SalesInvoice, row.invoice_id)
    if inv is None or inv.status != "posted":
        raise HTTPException(409, "الفاتورة الأصلية مش مسجلة")
    # الرد النقدي محدود باللي اتدفع فعلًا؛ الباقي بيتقفل على حساب العميل (مفيش فلوس تخرج أكتر من المدفوع)
    paid_pool = _paid_pool(db, inv)
    refund_amount = Decimal(str(row.amount or 0))
    cash_part = min(refund_amount, paid_pool)
    credit_part = refund_amount - cash_part
    if cash_part > 0 and not (data.method_code or "").strip():
        raise HTTPException(422, "الرد فيه جزء نقدي — اختار طريقة الدفع اللي الفلوس هترجع منها")
    if credit_part > 0 and inv.customer_id is None:
        raise HTTPException(422, "الفاتورة مالهاش عميل، فمفيش حساب يتقفل عليه الباقي — راجع مبلغ الرد")
    try:
        out = return_sale(inv.id, ReturnIn(lines=[ReturnLineIn(invoice_line_id=row.invoice_line_id, qty=1)],
                                           method_code=data.method_code, wallet_id=data.wallet_id,
                                           note=data.note or f"رد أموال {row.number}",
                                           cash_amount=cash_part),
                          request, db, user)
    except HTTPException as exc:
        if exc.status_code in (400, 409, 422):
            raise HTTPException(409, "العربية دي اترجعت بالكامل قبل كده") from exc
        raise
    # العربية رجعت المخزن بالقيد وحركة المخزون — فلازم ترجع «جاهزة للبيع» كمان،
    # وإلا كانت بتفضل «مباعة» ومش بتظهر في بيع عربية ولا في اختيار الاستبدال.
    if row.product_id:
        _d = db.scalar(select(CarDetail).where(CarDetail.product_id == row.product_id))
        if _d is not None and (_d.status or "") in ("sold", "reserved", "service"):
            _d.status = "ready"
    row.status = "paid"
    row.method_code = data.method_code
    row.cash_amount, row.credit_amount = cash_part, credit_part
    row.return_number = out.get("number")
    row.paid_at = datetime.utcnow()
    row.paid_by_name = user.username
    db.commit()
    return {**_view(db, row), "return": out}


@router.post("/refunds/{refund_id}/cancel")
def cancel_refund(refund_id: int, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    row = db.get(CarRefund, refund_id)
    if row is None:
        raise HTTPException(404, "الطلب مش موجود")
    if row.status == "paid":
        raise HTTPException(409, "الطلب اتنفذ — بيتعكس بمستند عكسي مش بإلغاء")
    if row.status == "cancelled":
        raise HTTPException(409, "الطلب ملغي بالفعل")
    row.status = "cancelled"
    db.commit()
    return _view(db, row)


def _execute_reservation_refund(row: CarRefund, data: PayIn, db: Session, user) -> dict:
    """إلغاء الحجز: العربون كله بيتقفل (٢٢٠٠) — المردود بيخرج من الخزينة، والباقي إيراد إلغاء حجوزات.

    القيد القديم كان بيسدد المبلغ المردود بس، فالعربون الجزئي كان بيسيب التزام معلّق في ٢٢٠٠
    من غير أي سجل. دلوقتي: مدين ٢٢٠٠ بالعربون كامل / دائن الخزينة بالمردود / دائن ٤٢٩٥ بالفرق.
    """
    from app.models import CarReservation, Customer, Product
    from app.services.ledger import Line, post_entry
    from app.services.posting import method_by_code
    res = db.get(CarReservation, row.reservation_id) if row.reservation_id else None
    if res is None:
        raise HTTPException(409, "الحجز المرتبط بالطلب مش موجود")
    if res.status != "active":
        raise HTTPException(409, "الحجز ده مش نشط — اترفض التنفيذ")
    deposit = Decimal(str(res.amount or 0))
    refund = Decimal(str(row.amount or 0))
    if deposit <= 0:
        raise HTTPException(422, "الحجز ده مفيهوش عربون محصّل — مفيش حاجة تتقفل")
    if refund > deposit:
        raise HTTPException(422, f"المبلغ أكبر من العربون المحصّل ({deposit})")
    forfeited = deposit - refund
    method = method_by_code(db, row.company_id, (data.method_code or "").strip())
    if refund > 0 and method is None:
        raise HTTPException(422, "اختار طريقة الصرف (خزينة أو بنك) قبل التنفيذ")
    from app.api.cars import _ensure_account
    _ensure_account(db, row.company_id, "4295", "إيرادات إلغاء حجوزات",
                    "Reservation cancellation income", "revenue")
    # لو الحجز باسم عميل مسجل، الحركة بتتحمل باسمه عشان تبان في كشف حسابه
    cust = db.get(Customer, res.customer_id) if getattr(res, "customer_id", None) else None
    if cust is None:
        cust = db.scalar(select(Customer).where(Customer.company_id == row.company_id,
                                                func.lower(Customer.name) == (res.customer_name or "").lower()))
    lines = [Line("2200", debit=deposit, memo=f"إلغاء حجز {row.number} — قفل العربون")]
    if refund > 0:
        lines.append(Line(method.account_id, credit=refund, memo="رد عربون حجز"))
    if forfeited > 0:
        lines.append(Line("4295", credit=forfeited, customer_id=(cust.id if cust else None),
                          memo="رسوم إلغاء حجز محتجزة"))
    post_entry(db, company_id=row.company_id, entry_date=date.today(),
               source_type="cars_reservation_refund", source_id=row.id, lines=lines,
               memo=f"إلغاء حجز — {res.customer_name}", user_id=getattr(user, "id", None))
    res.status = "released"
    prod = db.get(Product, res.product_id)
    from app.api.cars import _row as _car_row
    detail = _car_row(db, res.product_id)
    if detail is not None and detail.status in ("reserved", "available"):
        detail.status = "ready"
    if cust is not None:
        row.customer_id = cust.id
    row.status = "paid"
    row.method_code = data.method_code or "cash"
    row.cash_amount = refund
    row.credit_amount = Decimal(0)
    row.forfeited_amount = forfeited
    row.paid_on_invoice = deposit
    row.paid_at = datetime.utcnow()
    row.paid_by_name = user.username
    db.commit()
    return {**_view(db, row), "car": prod.name if prod else None, "deposit": float(deposit),
            "refunded": float(refund), "forfeited": float(forfeited)}


def _execute_other_refund(row: CarRefund, data: PayIn, db: Session, user) -> dict:
    """رد مبلغ آخر: بيقلّل مديونية العميل (١٢٠٠) ويخرج من الخزينة/البنك — مفيش مخزون ولا مرتجع بيع."""
    from app.services.ledger import Line, post_entry
    from app.services.posting import method_by_code
    inv = db.get(SalesInvoice, row.invoice_id) if row.invoice_id else None
    if inv is None:
        raise HTTPException(409, "الفاتورة الأصلية مش موجودة")
    amount = Decimal(str(row.amount or 0))
    method = method_by_code(db, row.company_id, (data.method_code or "").strip())
    if method is None:
        raise HTTPException(422, "اختار طريقة الصرف (خزينة أو بنك) قبل التنفيذ")
    # فلوس راجعة لعميل على فاتورة مدفوعة = تخفيض إيراد (مرتجع مبيعات)، مش مديونية عليه.
    # القيد القديم كان بيدين ١٢٠٠ فيطلع العميل مديون بعد ما خد فلوسه.
    lines = [Line("4100", debit=amount, customer_id=inv.customer_id, memo=f"رد مبلغ {row.number}"),
             Line(method.account_id, credit=amount, memo="رد مبلغ للعميل")]
    post_entry(db, company_id=row.company_id, entry_date=date.today(),
               source_type="cars_refund_other", source_id=row.id, lines=lines,
               memo=f"رد مبلغ آخر — {inv.number}", user_id=getattr(user, "id", None))
    row.status = "paid"
    row.method_code = data.method_code
    row.cash_amount = amount
    row.credit_amount = Decimal(0)
    row.paid_at = datetime.utcnow()
    row.paid_by_name = user.username
    db.commit()
    return _view(db, row)
