"""شاشة بيع العربية بمراحلها (المرحلة الأولى).

المبدأ: الفلوس والقيود ما بتترحّلش من هنا — بتترحّل من نفس مسار البيع الموجود:
`sell_car` للكاش و`make_contract` للتقسيط. الملف ده بيمسك اللي مش موجود هناك:
أهلية العربية للبيع، بيانات العميل وربطه، الخصم والاعتمادات، المدفوعات بأكتر من وسيلة
وبيانات كل وسيلة، الاستبدال، وحالة الصفقة والدفع والتسليم، ومحضر التسليم.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import cars as cars_api
from app.core.database import get_db
from app.models import (CarBroker, CarDeal, CarDealPayment, CarDelivery, CarDetail, CarExpense, CarQuote,
                        Customer, Product, User)
from app.models.cars import CarInstallmentPlan, CarReservation
from app.api.deps import require_permission

VIEW = require_permission("cars.view")
UPDATE = require_permission("cars.update")
APPROVE = require_permission("cars.approve")

router = APIRouter(prefix="/cars", tags=["cars-deals"])

# الحالات اللي العربية تتباع فيها. القايمة مبنية على الممنوع مش على المسموح:
# الحالة خانة نص حر بيكتبها المعرض («مستعملة»، «جديدة»، «عند السمكري»)، فلو مشينا على المسموح
# أي حالة من عندهم بتقفل العربية من البيع من غير ما حد يفهم ليه. فالممنوع هو حالات معروفة بس.
SELLABLE = {"ready", "available"}
BLOCKING = {"sold", "delivered", "service", "inspection", "under_purchase", "received", "reserved",
            "returned_supplier"}
BLOCK_LABEL = {
    "returned_supplier": "مرتجعة للمورد — مش في المعرض",
    "sold": "مباعة بالفعل",
    "delivered": "تم تسليمها",
    "service": "تحت الصيانة",
    "inspection": "تحت الفحص",
    "under_purchase": "تحت الشراء",
    "received": "مستلمة ومش جاهزة للبيع",
    "reserved": "محجوزة لعميل آخر",
}
COLLECTED_KINDS = {"cash", "bank_transfer", "card"}
# «آجل»: الباقي مديونية على العميل (1200). زي الشيك بالظبط في إنه مش بيدخل الخزينة،
# بس من غير ورقة شيك — العميل بيمضي على إنه عليه المبلغ.
DEFERRED_KINDS = {"cheque", "finance", "credit"}
KINDS = COLLECTED_KINDS | DEFERRED_KINDS | {"instalment"}


def _money(v: Any) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


# ------------------------------------------------------------------ الموديلات
class PaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "cash"
    amount: float = 0
    method_code: str | None = None
    bank_name: str | None = None
    reference: str | None = None
    cheque_no: str | None = None
    cheque_bank: str | None = None
    cheque_due_on: date | None = None
    card_ref: str | None = None
    finance_entity: str | None = None
    finance_ref: str | None = None
    instalment_months: int | None = None
    instalment_first_due: date | None = None
    interest: float = 0
    instalment_amount: float | None = None


class TradeInDealIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brand: str | None = None
    model: str | None = None
    year: int | None = None
    chassis_no: str | None = None
    plate_no: str | None = None
    odometer_km: float | None = None
    condition: str | None = None
    inspection: str | None = None
    photos: str | None = None
    value: float = 0          # سعر الاستبدال المتفق عليه (اللي بيسدد الفاتورة)
    fair: float | None = None  # تقييم المعرض
    # قيمة العربية الحقيقية لما تكون أغلى من عربية المعرض: المخزن بياخدها كاملة والزيادة رصيد للعميل
    stock_value: float | None = None


class DealIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int
    car_kind: str = "used"
    customer_id: int | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_phone2: str | None = None
    customer_national_id: str | None = None
    customer_address: str | None = None
    customer_email: str | None = None
    customer_kind: str | None = None
    customer_source: str | None = None
    salesperson: str | None = None
    # الموظف المسؤول بحسابه: القايمة بتبعت المعرّف، والاسم بيتحفظ وقتها كمان
    salesperson_id: int | None = None
    broker_id: int | None = None
    asking_price: float = 0
    agreed_price: float = 0
    discount: float = 0
    discount_reason: str | None = None
    extra_fees: float = 0
    broker_commission: float = 0
    salesperson_commission: float = 0
    payments: list[PaymentIn] = Field(default_factory=list)
    tradein: TradeInDealIn | None = None
    note: str | None = None


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "price"       # price | tradein
    note: str | None = None


class DeliverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receiver_name: str
    delivered_at: str | None = None      # ISO datetime، الافتراضي الآن
    odometer_km: float | None = None
    car_condition: str | None = None
    keys_count: int | None = None
    documents: str | None = None
    accessories: str | None = None
    photos: str | None = None
    customer_signature: str | None = None
    staff_signature: str | None = None
    note: str | None = None


# ------------------------------------------------------------------ مساعدات
def _deal_or_404(db: Session, deal_id: int) -> CarDeal:
    deal = db.get(CarDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    return deal


def _reservation(db: Session, product_id: int) -> CarReservation | None:
    return db.scalar(select(CarReservation).where(CarReservation.product_id == product_id,
                                                 CarReservation.status == "active")
                     .order_by(CarReservation.id.desc()))


def _eligibility(db: Session, product_id: int, customer_name: str | None = None) -> tuple[bool, str | None]:
    """العربية تتباع ولا لأ — نفس القاعدة في الواجهة والباك اند."""
    detail = db.get(CarDetail, db.scalar(select(CarDetail.id).where(CarDetail.product_id == product_id)))
    if detail is None:
        return False, "ملف العربية مش موجود"
    status = (detail.status or "").strip()
    # حالة معروفة بتمنع البيع؛ أي حالة حرة كتبها المعرض معناها العربية في المعرض ومتاحة.
    if status in BLOCKING and status not in SELLABLE:
        if status == "reserved":
            res = _reservation(db, product_id)
            who = (res.customer_name if res else "") or ""
            if customer_name and who and cars_api._name_key(who) == cars_api._name_key(customer_name):
                return True, None
            note = (res.note or "") if res else ""
            if note.startswith("استبدال "):
                return False, f"محجوزة لصفقة استبدال {note.replace('استبدال ', '').strip()} — مش للبيع"
        return False, BLOCK_LABEL.get(status, f"حالة العربية «{status}» مش مسموح فيها البيع")
    if status in ("ready", "available"):
        res = _reservation(db, product_id)
        if res is not None:
            who = (res.customer_name or "") or ""
            if not customer_name or cars_api._name_key(who) != cars_api._name_key(customer_name):
                note = (res.note or "")
                if note.startswith("استبدال "):
                    return False, f"محجوزة لصفقة استبدال {note.replace('استبدال ', '').strip()} — مش للبيع"
                return False, f"محجوزة لعميل آخر ({who})" if who else "محجوزة لعميل آخر"
    return True, None


def _min_price(db: Session, product_id: int) -> tuple[float, float, float]:
    """(الحد الأدنى للبيع، التكلفة الحقيقية، سعر العرض) من نفس مصدر ملف العربية."""
    prod = db.get(Product, product_id)
    detail = cars_api._row(db, product_id)
    if prod is None or detail is None:
        return 0.0, 0.0, 0.0
    view = cars_api._cost_view(db, detail, prod)
    return (_money(view.get("break_even") or view.get("real_cost")),
            _money(view.get("real_cost")), _money(view.get("asking_price")))


def _payments_total(payments: list[CarDealPayment]) -> tuple[float, float, float]:
    collected = sum(_money(p.amount) for p in payments if p.kind in COLLECTED_KINDS)
    deferred = sum(_money(p.amount) for p in payments if p.kind in DEFERRED_KINDS)
    financed = sum(_money(p.amount) for p in payments if p.kind == "instalment")
    return collected, deferred, financed


def _payment_rows(db: Session, deal_id: int) -> list[CarDealPayment]:
    return list(db.scalars(select(CarDealPayment).where(CarDealPayment.deal_id == deal_id)
                           .order_by(CarDealPayment.id)).all())


def _inv_number(db: Session, invoice_id: int | None) -> str | None:
    """رقم فاتورة الصفقة — شاشة البيع بتستخدمه في «إلغاء العقد» (طلب استرجاع على الفاتورة)."""
    if not invoice_id:
        return None
    from app.models import SalesInvoice
    inv = db.get(SalesInvoice, invoice_id)
    return inv.number if inv is not None else None


def _deal_view(db: Session, deal: CarDeal) -> dict:
    rows = _payment_rows(db, deal.id)
    collected, deferred, financed = _payments_total(rows)
    delivery = db.scalar(select(CarDelivery).where(CarDelivery.deal_id == deal.id))
    detail = cars_api._row(db, deal.product_id)
    prod = db.get(Product, deal.product_id)
    return {
        "id": deal.id, "product_id": deal.product_id,
        "car": ({"name": prod.name if prod else "", "code": prod.code if prod else "",
                 "chassis_no": detail.chassis_no if detail else None,
                 "plate_no": detail.plate_no if detail else None,
                 "model_year": detail.model_year if detail else None,
                 "odometer_km": float(detail.odometer_km) if detail and detail.odometer_km is not None else None,
                 "status": detail.status if detail else None} if detail else None),
        "customer": {"id": deal.customer_id, "name": deal.customer_name, "phone": deal.customer_phone,
                     "phone2": deal.customer_phone2, "national_id": deal.customer_national_id,
                     "address": deal.customer_address, "email": deal.customer_email,
                     "kind": deal.customer_kind, "source": deal.customer_source,
                     "salesperson": deal.salesperson},
        "broker_id": deal.broker_id,
        "car_kind": deal.car_kind,
        "status": deal.status, "payment_status": deal.payment_status, "delivery_status": deal.delivery_status,
        "invoice_id": deal.invoice_id, "invoice_number": _inv_number(db, deal.invoice_id),
        "plan_id": deal.plan_id, "sale_contract_id": deal.sale_contract_id,
        # بيانات الاسترجاع: الشاشة كانت بتقراها وترجع null رغم إن الصفقة اتحدثت
        "buyback_price": _money(deal.buyback_price) if deal.buyback_price is not None else None,
        "bought_back_on": deal.bought_back_on.isoformat() if deal.bought_back_on else None,
        "asking_price": _money(deal.asking_price), "agreed_price": _money(deal.agreed_price),
        "discount": _money(deal.discount), "discount_reason": deal.discount_reason,
        "extra_fees": _money(deal.extra_fees), "broker_commission": _money(deal.broker_commission),
        "salesperson_commission": _money(deal.salesperson_commission),
        "min_price": _money(deal.min_price), "below_min": bool(deal.below_min),
        "approved_by_id": deal.approved_by_id,
        "approved_at": deal.approved_at.isoformat() if deal.approved_at else None,
        "net_total": _money(deal.agreed_price) + _money(deal.extra_fees),
        "collected": collected, "deferred": deferred, "financed": financed,
        "remaining": round(_money(deal.agreed_price) + _money(deal.extra_fees) - collected - deferred - financed - _money(deal.tradein_value), 2),
        "payments": [{"id": p.id, "kind": p.kind, "method_code": p.method_code, "amount": _money(p.amount),
                      "bank_name": p.bank_name, "reference": p.reference, "cheque_no": p.cheque_no,
                      "cheque_bank": p.cheque_bank,
                      "cheque_due_on": p.cheque_due_on.isoformat() if p.cheque_due_on else None,
                      "card_ref": p.card_ref, "finance_entity": p.finance_entity, "finance_ref": p.finance_ref,
                      "instalment_months": p.instalment_months, "interest": _money(p.interest),
                      "instalment_amount": _money(p.instalment_amount) if p.instalment_amount is not None else None,
                      "instalment_first_due": p.instalment_first_due.isoformat() if p.instalment_first_due else None,
                      "collected": bool(p.collected),
                      "collected_on": p.collected_on.isoformat() if p.collected_on else None} for p in rows],
        "tradein": (None if not deal.tradein_json else
                    {"json": deal.tradein_json, "value": _money(deal.tradein_value),
                     "fair": _money(deal.tradein_fair) if deal.tradein_fair is not None else None,
                     "approved_by_id": deal.tradein_approved_by_id}),
        "invoice_id": deal.invoice_id, "invoice_number": _inv_number(db, deal.invoice_id),
        "plan_id": deal.plan_id, "sale_contract_id": deal.sale_contract_id,
        "note": deal.note,
        "delivery": (None if delivery is None else {
            "id": delivery.id, "receiver_name": delivery.receiver_name,
            "delivered_at": delivery.delivered_at.isoformat() if delivery.delivered_at else None,
            "odometer_km": float(delivery.odometer_km) if delivery.odometer_km is not None else None,
            "car_condition": delivery.car_condition, "keys_count": delivery.keys_count,
            "documents": delivery.documents, "accessories": delivery.accessories,
            "photos": delivery.photos, "customer_signature": delivery.customer_signature,
            "staff_signature": delivery.staff_signature, "note": delivery.note}),
    }


def _apply_payments(db: Session, deal: CarDeal, payments: list[PaymentIn]) -> None:
    for old in _payment_rows(db, deal.id):
        db.delete(old)
    db.flush()
    today = date.today()
    for p in payments:
        kind = (p.kind or "cash").strip()
        if kind not in KINDS:
            raise HTTPException(400, f"طريقة دفع غير معروفة: {kind}")
        amount = _money(p.amount)
        if amount <= 0:
            continue
        db.add(CarDealPayment(
            deal_id=deal.id, kind=kind, method_code=p.method_code or kind, amount=amount,
            bank_name=p.bank_name, reference=p.reference, cheque_no=p.cheque_no,
            cheque_bank=p.cheque_bank, cheque_due_on=p.cheque_due_on, card_ref=p.card_ref,
            finance_entity=p.finance_entity, finance_ref=p.finance_ref,
            instalment_months=p.instalment_months, instalment_first_due=p.instalment_first_due,
            interest=_money(p.interest), instalment_amount=p.instalment_amount,
            # الخزينة بتتحدث بالمدفوع فعلاً بس؛ الشيك والتمويل بيتسجلوا مستحقين
            collected=kind in COLLECTED_KINDS, collected_on=today if kind in COLLECTED_KINDS else None))
    db.flush()


def _fill(db: Session, deal: CarDeal, payload: DealIn, user: User) -> CarDeal:
    ok, why = _eligibility(db, payload.product_id, payload.customer_name)
    if not ok:
        raise HTTPException(400, f"العربية مش متاحة للبيع: {why}")
    # كل بيع لازم يكون على عميل: العقد والآجل وكشف الحساب كلهم بيعتمدوا على الاسم
    if not (payload.customer_name or "").strip():
        raise HTTPException(400, "اسم العميل مطلوب — البيع لازم يتسجل على عميل (العقد والآجل وكشف الحساب)")
    prod = db.get(Product, payload.product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    min_price, real_cost, asking = _min_price(db, payload.product_id)
    agreed = _money(payload.agreed_price) or asking
    if agreed <= 0:
        raise HTTPException(400, "اكتب سعر البيع المتفق عليه")
    below = min_price > 0 and agreed < min_price
    if _money(deal.asking_price) <= 0:
        deal.asking_price = _money(payload.asking_price) or asking
    if deal.created_by_id is None:
        deal.created_by_id = getattr(user, "id", None)
    if _money(deal.agreed_price) not in (0, agreed):
        deal.price_before = _money(deal.agreed_price)
        deal.price_after = agreed
    deal.product_id = payload.product_id
    deal.car_kind = (payload.car_kind or "used")[:10]
    deal.customer_id = payload.customer_id
    deal.customer_name = (payload.customer_name or "").strip() or None
    deal.customer_phone = payload.customer_phone
    deal.customer_phone2 = payload.customer_phone2
    deal.customer_national_id = payload.customer_national_id
    deal.customer_address = payload.customer_address
    deal.customer_email = payload.customer_email
    deal.customer_kind = payload.customer_kind
    deal.customer_source = payload.customer_source
    from app.services import salesperson as _sp
    # البياع: الاختيار الصريح يكسب، وإلا اللي بيعمل الصفقة أول مرة (والتعديل بعد كده ما يغيّرهوش)
    _already = bool(getattr(deal, "salesperson_id", None) or (deal.salesperson or "").strip())
    _given = bool(payload.salesperson_id or (payload.salesperson or "").strip())
    if _given or not _already:
        _sp_id, _sp_name = _sp.resolve(db, user if not _given else None,
                                       payload.salesperson_id, payload.salesperson)
        deal.salesperson = _sp_name or payload.salesperson
        deal.salesperson_id = _sp_id
    deal.broker_id = payload.broker_id
    deal.agreed_price = agreed
    deal.discount = _money(payload.discount)
    deal.discount_reason = payload.discount_reason
    deal.extra_fees = _money(payload.extra_fees)
    deal.broker_commission = _money(payload.broker_commission) or _broker_commission(
        db, payload.broker_id, _money(payload.agreed_price), real_cost)
    deal.salesperson_commission = _money(payload.salesperson_commission)
    deal.min_price = min_price
    deal.below_min = bool(below and deal.approved_by_id is None)
    deal.note = payload.note
    deal.tradein_value = _money(payload.tradein.value) if payload.tradein else 0
    deal.tradein_fair = (_money(payload.tradein.fair) if payload.tradein and payload.tradein.fair is not None else None)
    deal.tradein_json = (payload.tradein.model_dump_json() if payload.tradein else None)
    if payload.tradein is not None and deal.tradein_approved_by_id is None:
        deal.status = "pending_approval" if deal.below_min else "draft"
    elif deal.approved_by_id is not None:
        deal.status = "approved"
    else:
        deal.status = "pending_approval" if deal.below_min else "draft"
    _apply_payments(db, deal, payload.payments)
    db.commit()
    db.refresh(deal)
    return deal


# ------------------------------------------------------------------ المسارات
@router.get("/vehicles/{product_id}/sale-guard")
def sale_guard(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """هل العربية دي ينفع تتباع دلوقتي؟ (فحص ناقص/مستند منتهي) — بتتقرا لحظة المراجعة.

    الشاشة كانت بتعتمد على حمولة القايمة، وأي كاش أو تحديث كان ممكن يخلي السبب مش ظاهر
    في المراجعة والباك اند يرفض بعدها. المسار ده بيقرا نفس القاعدة طازة كل مرة."""
    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == product_id))
    if detail is None:
        raise HTTPException(404, "ملف العربية مش موجود")
    why = cars_api.sale_guard_reason(db, detail)
    return {"product_id": product_id, "ok": why is None, "reason": why}


@router.get("/sellable")
def sellable(customer_name: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """قايمة العربيات مع سبب المنع — نفس القاعدة اللي الباك اند بيفرضها وقت البيع.

    العربية المحجوزة بتظهر هنا كمان ومعلّمة باسم صاحب الحجز: البائع بيبيعها لصاحبها
    من نفس الشاشة، ولو المشتري حد تاني الباك اند بيرفضها باسم صاحب الحجز.
    """
    base = cars_api.vehicles(db=db, user=user)
    out = []
    for v in base.get("vehicles", []):
        ok, why = _eligibility(db, v["product_id"], customer_name)
        v = dict(v)
        v["eligible"] = ok
        v["block_reason"] = why
        # سبب تاني غير الحالة: فحص ناقص أو مستند منتهي — بيتقال من أول شاشة البيع
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == v["product_id"]))
        v["sale_block"] = cars_api.sale_guard_reason(db, detail) if detail is not None else None
        _r = _reservation(db, v["product_id"])
        if _r is not None:
            v["reserved_by"] = _r.customer_name
            v["reserved_amount"] = float(_r.amount or 0)
            v["reserved_until"] = _r.until_date.isoformat() if _r.until_date else None
        # محجوزة لصفقة استبدال: البند بيتقال من أول القايمة، مش وقت الضغط على «تم البيع»
        res = _reservation(db, v["product_id"])
        note = (res.note or "") if res is not None else ""
        if note.startswith("استبدال "):
            v["sale_block"] = f"محجوزة لصفقة استبدال {note.replace('استبدال ', '').strip()} — مش للبيع"
            # رقم الصفقة صريح في حقلين منفصلين — مش اسم العميل في خانة الحجز
            v["reserved_by"] = note.replace("استبدال ", "").strip()
            v["reserved_for_customer"] = (res.customer_name or "") if res is not None else ""
        out.append(v)
    return {"vehicles": out}


@router.get("/customer-search")
def customer_search(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """بحث العميل بالاسم أو الموبايل + تاريخه (مبيعات، مديونية، حجوزات)."""
    data = cars_api.customers(q=q, db=db, user=user)
    people = data.get("customers", data if isinstance(data, list) else [])
    # عملاء الـCRM اللي لسه مالهمش عربيات في المعرض لازم يظهروا برضه (بيتضافوا من نفس الشاشة)
    known = {cars_api._name_key(p.get("name") or "") for p in people}
    for cust in db.scalars(select(Customer).order_by(Customer.id.desc()).limit(500)).all():
        key = cars_api._name_key(cust.name)
        if not key or key in known:
            continue
        known.add(key)
        people.append({"name": cust.name, "phone": cust.phone, "customer_id": cust.id, "cars": 0,
                       "bought": 0.0, "paid": 0.0, "outstanding": 0.0, "overdue": 0,
                       "open_followups": 0, "next_followup": None, "last_buy": None})
    if q:
        key = cars_api._name_key(q)
        digits = "".join(ch for ch in q if ch.isdigit())
        people = [p for p in people
                  if (key and key in cars_api._name_key(p.get("name") or ""))
                  or (digits and digits in "".join(ch for ch in (p.get("phone") or "") if ch.isdigit()))]
    return {"customers": people[:50]}


@router.post("/customers")
def create_customer(payload: dict, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """إضافة عميل جديد لملف الـCRM من شاشة البيع."""
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "اكتب اسم العميل")
    company_id = None
    for key in ("company_id",):
        if payload.get(key):
            company_id = int(payload[key])
    if company_id is None:
        from app.models import Company
        company_id = db.scalar(select(Company.id).order_by(Company.id))
    if company_id is None:
        raise HTTPException(400, "مفيش شركة")
    exists = db.scalar(select(Customer).where(Customer.company_id == company_id,
                                             Customer.name == name))
    if exists is not None:
        return {"id": exists.id, "name": exists.name, "phone": exists.phone, "existed": True}
    from sqlalchemy import func
    last = db.scalar(select(func.max(Customer.id))) or 0
    cust = Customer(company_id=company_id, code=f"C{last + 1:05d}", name=name,
                    phone=payload.get("phone"), phone2=payload.get("phone2"),
                    national_id=payload.get("national_id"), email=payload.get("email"),
                    address=payload.get("address"), kind=payload.get("kind"),
                    source=payload.get("source"), owner_employee=payload.get("owner_employee"))
    db.add(cust)
    db.commit()
    db.refresh(cust)
    return {"id": cust.id, "name": cust.name, "phone": cust.phone, "existed": False}


@router.get("/deals")
def list_deals(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(CarDeal).order_by(CarDeal.id.desc())
    if status:
        stmt = stmt.where(CarDeal.status == status)
    return {"deals": [_deal_view(db, d) for d in db.scalars(stmt.limit(200)).all()]}


@router.post("/deals", status_code=201)
def create_deal(payload: DealIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    prod = db.get(Product, payload.product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    deal = CarDeal(company_id=prod.company_id, product_id=payload.product_id)
    db.add(deal)
    db.flush()
    deal = _fill(db, deal, payload, user)
    return _deal_view(db, deal)


@router.get("/deals/{deal_id}")
def get_deal(deal_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    return _deal_view(db, _deal_or_404(db, deal_id))


@router.put("/deals/{deal_id}")
def update_deal(deal_id: int, payload: DealIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    deal = _deal_or_404(db, deal_id)
    if deal.status in ("approved",) and deal.invoice_id:
        raise HTTPException(400, "الصفقة اتعملت فاتورتها — مش بتتعدل")
    return _deal_view(db, _fill(db, deal, payload, user))


@router.post("/deals/{deal_id}/approve")
def approve_deal(deal_id: int, payload: ApproveIn, db: Session = Depends(get_db),
                 user: User = Depends(APPROVE)):
    """اعتماد المدير: سعر تحت الحد الأدنى و/أو تقييم الاستبدال."""
    deal = _deal_or_404(db, deal_id)
    now = datetime.utcnow()
    if payload.kind == "tradein":
        deal.tradein_approved_by_id = getattr(user, "id", None)
        deal.tradein_approved_at = now
    else:
        deal.approved_by_id = getattr(user, "id", None)
        deal.approved_at = now
        deal.below_min = False
    if deal.approved_by_id is not None or deal.tradein_approved_by_id is not None:
        deal.status = "approved"
    if payload.note:
        deal.note = ((deal.note or "") + " | " + payload.note).strip(" |")
    db.commit()
    return _deal_view(db, deal)


class DealInvoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # البيع تحت التكلفة قرار صاحب المعرض، مش غلطة نمنعها: بنسأله مرة، ولو أكّد الفاتورة بتتكتب.
    confirm_loss: bool = False


@router.post("/deals/{deal_id}/invoice")
def invoice_deal(deal_id: int, request: Request, payload: DealInvoiceIn | None = None,
                 db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """إصدار المستندات وتسجيل التحصيل — من نفس مسار البيع الموجود."""
    deal = _deal_or_404(db, deal_id)
    if deal.invoice_id or deal.plan_id:
        raise HTTPException(400, "الصفقة اتعملت فاتورتها بالفعل")
    if not (deal.customer_name or "").strip():
        raise HTTPException(400, "اسم العميل مطلوب قبل إصدار الفاتورة")
    ok, why = _eligibility(db, deal.product_id, deal.customer_name)
    if not ok:
        raise HTTPException(400, f"العربية مش متاحة للبيع: {why}")
    if deal.below_min and deal.approved_by_id is None:
        raise HTTPException(400, "السعر أقل من الحد الأدنى — محتاج موافقة مدير")
    # نفس منطق شاشة البيع: التكلفة الحقيقية (سعر الشراء + المصاريف المرسملة) بنسأل عليها مرة واحدة
    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == deal.product_id))
    if detail is not None:
        purchase = float(detail.purchase_price or 0)
        extras = float(db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                                 .where(CarExpense.product_id == deal.product_id,
                                        CarExpense.capitalised.is_(True))) or 0)
        floor_cost = round(purchase + extras, 2)
        agreed = float(deal.agreed_price or 0)
        if floor_cost > 0 and agreed + 0.005 < floor_cost and not (payload and payload.confirm_loss):
            raise HTTPException(409, f"البيع بأقل من التكلفة: سعر البيع {agreed:,.2f} أقل من تكلفة العربية "
                                     f"{floor_cost:,.2f} — خسارة {floor_cost - agreed:,.2f}. تكمّل؟")
    rows = _payment_rows(db, deal.id)
    collected, deferred, financed = _payments_total(rows)
    if not rows:
        raise HTTPException(400, "سجّل طريقة الدفع الأول")
    # البيع الآجل: الباقي بيتحول على حساب العميل (1200)، فمن غير عميل مفيش حد يتحمّل الباقي.
    on_credit = any(p.kind == "credit" for p in rows)
    if on_credit and not (deal.customer_name or "").strip():
        raise HTTPException(400, "البيع الآجل محتاج عميل — اكتب اسم العميل وتليفونه الأول")
    if collected + deferred + financed > _money(deal.agreed_price) + _money(deal.extra_fees) + 0.01:
        raise HTTPException(400, "إجمالي المدفوعات أكبر من إجمالي الصفقة")

    try:
        return _issue_documents(db, deal, rows, collected, deferred, financed, on_credit, request, user)
    except Exception:
        # صفقة فشلت فاتورتها ما تفضلش معلقة بنص مستندات: بنرجّع كل حاجة ونطلع الخطأ الحقيقي
        db.rollback()
        raise


def _issue_documents(db, deal, rows, collected, deferred, financed, on_credit, request, user):
    trade = None
    if deal.tradein_json:
        import json
        t = json.loads(deal.tradein_json)
        trade = cars_api.TradeInIn(value=_money(t.get("value")),
                                   stock_value=(_money(t.get("stock_value")) if t.get("stock_value") else None),
                                   brand=t.get("brand"),
                                   model=t.get("model"), model_year=t.get("year"),
                                   vin=t.get("chassis_no"), plate_no=t.get("plate_no"),
                                   odometer_km=t.get("odometer_km"), notes=t.get("condition"))
    # عربية عليها حجز نشط لصاحب الحجز: العربون بيتخصم في كل المسارات (كاش، تقسيط، استبدال).
    # من غير ده العميل بيدفع سعر العربية + العربون، و2200 يفضل التزام وهمي على المعرض.
    price = _money(deal.agreed_price) + _money(deal.extra_fees)
    dep = 0.0
    held = cars_api._active_reservation(db, deal.product_id)
    if held is not None and cars_api._name_key(held.customer_name or "") == cars_api._name_key(deal.customer_name or ""):
        dep = _money(held.amount)
    instalment = next((p for p in rows if p.kind == "instalment"), None)
    if instalment is not None:
        months = int(instalment.instalment_months or 0)
        if months < 1:
            raise HTTPException(400, "اكتب عدد الأقساط")
        down_now = max(0.0, round(collected - dep, 2))
        res = cars_api.make_contract(deal.product_id, cars_api.ContractIn(
            customer_name=deal.customer_name or "عميل",
            customer_phone=deal.customer_phone,
            sale_price=price,
            deposit=dep, down_payment=down_now,
            months=months, interest=_money(instalment.interest),
            commission=_money(deal.broker_commission),
            note=deal.note), db=db, user=user)
        deal.plan_id = res["plan_id"]
        deal.sale_contract_id = None
    else:
        tenders = [{"method_code": (p.method_code or "cash"), "amount": _money(p.amount)}
                   for p in rows if p.kind in COLLECTED_KINDS]
        if dep > 0:
            # اللي بيتحصّل دلوقتي = السعر − العربون، والباقي يتوزّع على نفس وسايل الدفع
            want = max(0.0, round(price - dep, 2))
            have = round(sum(t["amount"] for t in tenders), 2)
            if have > want:
                left = round(have - want, 2)
                for t in reversed(tenders):
                    cut = min(left, t["amount"])
                    t["amount"] = round(t["amount"] - cut, 2)
                    left = round(left - cut, 2)
                    if left <= 0:
                        break
            tenders = [t for t in tenders if t["amount"] > 0]
        # المصاريف الإضافية جزء من الثمن: كانت بتتحصّل من العميل من غير ما تدخل الفاتورة،
        # فالعميل يدفع أكتر من قيمة مستنده والإيراد ينقص بنفس المبلغ.
        res = cars_api.sell_car(deal.product_id, cars_api.SellIn(
            sale_price=price,
            method_code=(tenders[0]["method_code"] if tenders else "cash"),
            customer_name=deal.customer_name, customer_phone=deal.customer_phone,
            apply_deposit=(dep > 0), tradein=trade, payments=tenders,
            rest_on_credit=on_credit,
            note=deal.note), request=request, db=db, user=user)
        deal.invoice_id = res.get("invoice_id")
        deal.sale_contract_id = res.get("contract_id")

    total = _money(deal.agreed_price) + _money(deal.extra_fees)
    # الاستبدال بيسدد جزء من الثمن زي الكاش — لازم يتحسب في حالة الدفع
    paid_now = collected + _money(deal.tradein_value)
    deal.payment_status = "paid" if paid_now + 0.01 >= total else ("partial" if paid_now > 0 else "unpaid")
    # الصفقة اللي اتعملت فاتورتها بقت «متباعة» — قبل كده كانت بتفضل approved للأبد،
    # فشاشة الاسترجاع (اللي بتقرا sold/delivered) مكانتش بتلاقي حاجة.
    deal.status = "sold"
    deal.delivery_status = "ready" if deal.payment_status == "paid" else "pending"
    db.commit()
    return {"deal": _deal_view(db, deal), "result": res}


@router.post("/deals/{deal_id}/deliver")
def deliver_deal(deal_id: int, payload: DeliverIn, db: Session = Depends(get_db),
                 user: User = Depends(UPDATE)):
    """محضر التسليم: بعد ما يتسجل، حالة العربية تبقى «تم التسليم» والصفقة تقفل."""
    deal = _deal_or_404(db, deal_id)
    if not (deal.invoice_id or deal.plan_id):
        raise HTTPException(400, "مفيش فاتورة على الصفقة — اعمل الفاتورة الأول")
    if not payload.receiver_name.strip():
        raise HTTPException(400, "اكتب اسم مستلم العربية")
    if db.scalar(select(CarDelivery).where(CarDelivery.deal_id == deal.id)) is not None:
        raise HTTPException(400, "الصفقة اتسلمت بالفعل")
    when = datetime.utcnow()
    if payload.delivered_at:
        try:
            when = datetime.fromisoformat(payload.delivered_at)
        except ValueError:
            pass
    db.add(CarDelivery(deal_id=deal.id, product_id=deal.product_id,
                       receiver_name=payload.receiver_name.strip(), delivered_at=when,
                       odometer_km=payload.odometer_km, car_condition=payload.car_condition,
                       keys_count=payload.keys_count, documents=payload.documents,
                       accessories=payload.accessories, photos=payload.photos,
                       customer_signature=payload.customer_signature,
                       staff_signature=payload.staff_signature, note=payload.note,
                       created_by_id=getattr(user, "id", None)))
    detail = cars_api._row(db, deal.product_id)
    if detail is not None:
        detail.status = "delivered"
    deal.delivery_status = "delivered"
    deal.status = "sold"
    db.commit()
    return _deal_view(db, deal)


# ------------------------------------------------------------------ السماسرة
class BrokerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    phone: str | None = None
    phone2: str | None = None
    national_id: str | None = None
    address: str | None = None
    note: str | None = None
    commission_kind: str = "fixed"        # fixed | pct_price | pct_profit
    commission_value: float = 0
    is_active: bool = True


def _broker_commission(db: Session, broker_id: int | None, agreed: float, cost: float) -> float:
    """عمولة السمسار حسب قاعدته: مبلغ ثابت، أو نسبة من سعر البيع، أو نسبة من الربح."""
    if not broker_id:
        return 0.0
    b = db.get(CarBroker, broker_id)
    if b is None:
        return 0.0
    value = float(b.commission_value or 0)
    if b.commission_kind == "pct_price":
        return round(max(0.0, agreed) * value / 100.0, 2)
    if b.commission_kind == "pct_profit":
        return round(max(0.0, agreed - max(0.0, cost)) * value / 100.0, 2)
    return round(value, 2)


def _broker_view(b: CarBroker) -> dict:
    return {"id": b.id, "name": b.name, "phone": b.phone, "phone2": b.phone2,
            "national_id": b.national_id, "address": b.address, "note": b.note,
            "commission_kind": b.commission_kind, "commission_value": _money(b.commission_value),
            "is_active": bool(b.is_active)}


@router.get("/brokers")
def list_brokers(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.scalars(select(CarBroker).order_by(CarBroker.name)).all()
    if q:
        needle = cars_api._name_key(q)
        rows = [b for b in rows if needle in cars_api._name_key(b.name) or needle in (b.phone or "")]
    return {"brokers": [_broker_view(b) for b in rows]}


@router.post("/brokers", status_code=201)
def create_broker(payload: BrokerIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    if not payload.name.strip():
        raise HTTPException(400, "اكتب اسم السمسار")
    from app.models import Company
    company_id = db.scalar(select(Company.id).order_by(Company.id))
    if company_id is None:
        raise HTTPException(400, "مفيش شركة")
    b = CarBroker(company_id=company_id, name=payload.name.strip(), phone=payload.phone,
                  phone2=payload.phone2, national_id=payload.national_id, address=payload.address,
                  note=payload.note, commission_kind=payload.commission_kind,
                  commission_value=payload.commission_value, is_active=payload.is_active)
    db.add(b); db.commit(); db.refresh(b)
    return _broker_view(b)


@router.put("/brokers/{broker_id}")
def update_broker(broker_id: int, payload: BrokerIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    b = db.get(CarBroker, broker_id)
    if b is None:
        raise HTTPException(404, "السمسار مش موجود")
    b.name = payload.name.strip() or b.name
    b.phone, b.phone2 = payload.phone, payload.phone2
    b.national_id, b.address, b.note = payload.national_id, payload.address, payload.note
    b.commission_kind, b.commission_value = payload.commission_kind, payload.commission_value
    b.is_active = payload.is_active
    db.commit()
    return _broker_view(b)


@router.get("/brokers/{broker_id}/deals")
def broker_deals(broker_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """صفقات السمسار وإجمالي عمولاته — ملف السمسار."""
    deals = db.scalars(select(CarDeal).where(CarDeal.broker_id == broker_id).order_by(CarDeal.id.desc())).all()
    return {"deals": [{"id": d.id, "product_id": d.product_id, "customer_name": d.customer_name,
                       "agreed_price": _money(d.agreed_price), "commission": _money(d.broker_commission),
                       "status": d.status, "payment_status": d.payment_status} for d in deals],
            "total_commission": round(sum(_money(d.broker_commission) for d in deals), 2),
            "count": len(deals)}


# ------------------------------------------------------------------ عروض الأسعار
class QuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int
    customer_id: int | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_national_id: str | None = None
    customer_address: str | None = None
    broker_id: int | None = None
    agreed_price: float = 0
    discount: float = 0
    extra_fees: float = 0
    valid_until: date | None = None
    note: str | None = None
    status: str = "draft"


def _quote_view(db: Session, q: CarQuote) -> dict:
    prod = db.get(Product, q.product_id)
    detail = cars_api._row(db, q.product_id)
    return {"id": q.id, "number": q.number, "product_id": q.product_id,
            "car": {"name": prod.name if prod else "", "code": prod.code if prod else "",
                    "chassis_no": detail.chassis_no if detail else None,
                    "model_year": detail.model_year if detail else None,
                    "plate_no": detail.plate_no if detail else None},
            "customer_name": q.customer_name, "customer_phone": q.customer_phone,
            "customer_national_id": q.customer_national_id, "customer_address": q.customer_address,
            "customer_id": q.customer_id, "broker_id": q.broker_id,
            "asking_price": _money(q.asking_price), "agreed_price": _money(q.agreed_price),
            "discount": _money(q.discount), "extra_fees": _money(q.extra_fees),
            "net_total": _money(q.net_total),
            "valid_until": q.valid_until.isoformat() if q.valid_until else None,
            "status": q.status, "note": q.note, "converted_deal_id": q.converted_deal_id,
            "created_at": q.created_at.isoformat() if getattr(q, "created_at", None) else None}


@router.get("/quotes")
def list_quotes(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(CarQuote).order_by(CarQuote.id.desc())
    if status:
        stmt = stmt.where(CarQuote.status == status)
    return {"quotes": [_quote_view(db, q) for q in db.scalars(stmt.limit(300)).all()]}


@router.post("/quotes", status_code=201)
def create_quote(payload: QuoteIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    prod = db.get(Product, payload.product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    from sqlalchemy import func
    last = db.scalar(select(func.max(CarQuote.id))) or 0
    asking, _cost, ask = _min_price(db, payload.product_id)
    price = _money(payload.agreed_price) or ask
    if price <= 0:
        raise HTTPException(400, "اكتب سعر العرض")
    q = CarQuote(company_id=prod.company_id, number=f"عرض-{last + 1:05d}", product_id=payload.product_id,
                 customer_id=payload.customer_id, customer_name=payload.customer_name,
                 customer_phone=payload.customer_phone, customer_national_id=payload.customer_national_id,
                 customer_address=payload.customer_address, broker_id=payload.broker_id,
                 asking_price=ask, agreed_price=price, discount=_money(payload.discount),
                 extra_fees=_money(payload.extra_fees),
                 net_total=round(price + _money(payload.extra_fees), 2),
                 valid_until=payload.valid_until, status=payload.status or "draft",
                 note=payload.note, created_by_id=getattr(user, "id", None))
    db.add(q); db.commit(); db.refresh(q)
    return _quote_view(db, q)


@router.put("/quotes/{quote_id}")
def update_quote(quote_id: int, payload: QuoteIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    q = db.get(CarQuote, quote_id)
    if q is None:
        raise HTTPException(404, "عرض السعر مش موجود")
    if q.status == "converted":
        raise HTTPException(400, "العرض اتحول لصفقة — مش بيتعدل")
    q.product_id = payload.product_id
    q.customer_id, q.customer_name, q.customer_phone = payload.customer_id, payload.customer_name, payload.customer_phone
    q.customer_national_id, q.customer_address = payload.customer_national_id, payload.customer_address
    q.broker_id = payload.broker_id
    q.agreed_price = _money(payload.agreed_price)
    q.discount = _money(payload.discount)
    q.extra_fees = _money(payload.extra_fees)
    q.net_total = round(q.agreed_price + q.extra_fees, 2)
    q.valid_until = payload.valid_until
    q.status = payload.status or q.status
    q.note = payload.note
    db.commit()
    return _quote_view(db, q)


@router.post("/quotes/{quote_id}/convert")
def convert_quote(quote_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """تحويل عرض السعر لصفقة بيع (مسودة) — من غير أي ترحيل فلوس أو مخزون."""
    q = db.get(CarQuote, quote_id)
    if q is None:
        raise HTTPException(404, "عرض السعر مش موجود")
    if q.converted_deal_id:
        raise HTTPException(400, "العرض اتحول لصفقة بالفعل")
    prod = db.get(Product, q.product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    deal = CarDeal(company_id=prod.company_id, product_id=q.product_id, car_kind="used",
                   customer_id=q.customer_id, customer_name=q.customer_name, customer_phone=q.customer_phone,
                   customer_national_id=q.customer_national_id, customer_address=q.customer_address,
                   broker_id=q.broker_id, asking_price=_money(q.asking_price),
                   agreed_price=_money(q.agreed_price), discount=_money(q.discount),
                   extra_fees=_money(q.extra_fees), note=q.note, created_by_id=getattr(user, "id", None),
                   status="draft")
    db.add(deal); db.flush()
    min_price, _cost, _ask = _min_price(db, q.product_id)
    deal.min_price = min_price
    deal.broker_commission = _broker_commission(db, q.broker_id, _money(q.agreed_price), _cost)
    deal.below_min = bool(min_price > 0 and _money(q.agreed_price) < min_price)
    q.status = "converted"
    q.converted_deal_id = deal.id
    db.commit()
    return {"quote": _quote_view(db, q), "deal_id": deal.id, "below_min": deal.below_min}
