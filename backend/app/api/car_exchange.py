"""استبدال السيارات — الباكدج الأول: الصفقة (مسودة) + المرحلة ١ العميل + المرحلة ٢ عربية العميل.

قاعدة صارمة: الصفقة هنا بيانات بس. مفيش حركة مخزون، مفيش قيد محاسبي، مفيش فاتورة — ولا حتى
لما الصفقة تتكمل. الحالات السبعة معرّفة، والصفقة بتفضل «مسودة» في الباكدج ده.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import CarExchangeDeal, CarExchangeDocument, CarExchangePhoto, CarReservation, Company, Customer, User

VIEW = require_permission("cars.view")
UPDATE = require_permission("cars.update")

router = APIRouter(prefix="/cars", tags=["cars-exchange"])

STATUSES = ["draft", "under_valuation", "pending_approval", "approved", "pending_delivery", "completed", "cancelled"]
STATUS_AR = {"draft": "مسودة", "under_valuation": "تحت التقييم", "pending_approval": "بانتظار الاعتماد",
             "approved": "معتمدة", "pending_delivery": "بانتظار التسليم", "completed": "مكتملة",
             "cancelled": "ملغاة"}
DOC_AR = {"licence": "رخصة", "registration": "شهادة ملكية", "contract": "عقد بيع", "other": "مستند آخر"}


def _cid(db: Session) -> int:
    cid = db.scalar(select(Company.id).limit(1))
    if cid is None:
        raise HTTPException(400, "مفيش شركة مسجلة")
    return cid


class ExchangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=50)
    car_brand: str | None = Field(default=None, max_length=60)
    car_model: str | None = Field(default=None, max_length=60)
    car_year: int | None = Field(default=None, ge=1900, le=2100)
    car_color: str | None = Field(default=None, max_length=40)
    chassis_no: str | None = Field(default=None, max_length=60)
    engine_no: str | None = Field(default=None, max_length=60)
    plate_no: str | None = Field(default=None, max_length=40)
    odometer_km: Decimal | None = Field(default=None, ge=0, le=9999999)
    licence_status: str | None = None
    licence_expires_on: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class PhotoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image: str


class DocIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "other"
    number: str | None = Field(default=None, max_length=60)
    image: str | None = None


def _view(db: Session, deal: CarExchangeDeal) -> dict:
    photos = db.scalars(select(CarExchangePhoto).where(CarExchangePhoto.deal_id == deal.id)
                        .order_by(CarExchangePhoto.position, CarExchangePhoto.id)).all()
    docs = db.scalars(select(CarExchangeDocument).where(CarExchangeDocument.deal_id == deal.id)
                      .order_by(CarExchangeDocument.id)).all()
    return {"id": deal.id, "number": deal.number, "status": deal.status,
            "status_ar": STATUS_AR.get(deal.status, deal.status),
            "customer_id": deal.customer_id, "customer_name": deal.customer_name, "customer_phone": deal.customer_phone,
            "car_brand": deal.car_brand, "car_model": deal.car_model, "car_year": deal.car_year,
            "car_color": deal.car_color, "chassis_no": deal.chassis_no, "engine_no": deal.engine_no,
            "plate_no": deal.plate_no, "odometer_km": float(deal.odometer_km) if deal.odometer_km is not None else None,
            "licence_status": deal.licence_status,
            "licence_expires_on": deal.licence_expires_on.isoformat() if deal.licence_expires_on else None,
            "notes": deal.notes,
            "created_at": deal.created_at.isoformat() if deal.created_at else None,
            "showroom": _showroom(db, deal),
            "valuation": {"items": _json(deal.valuation_json), "requested_price": _f(deal.requested_price),
                          "valuation_price": _f(deal.valuation_price), "repair_estimate": _f(deal.repair_estimate),
                          "approved_price": _f(deal.approved_price),
                          "approved_by_id": deal.approved_by_id,
                          "approved_at": deal.approved_at.isoformat() if deal.approved_at else None},
            "difference": _difference(db, deal),
            "photos": [{"id": p.id, "image": p.image} for p in photos],
            "documents": [{"id": d.id, "kind": d.kind, "kind_ar": DOC_AR.get(d.kind, d.kind),
                           "number": d.number, "image": d.image} for d in docs]}


def _f(v) -> float | None:
    return float(v) if v is not None else None


def _json(raw: str | None):
    if not raw:
        return None
    try:
        import json
        val = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return val if isinstance(val, dict) else None


def _showroom(db: Session, deal: CarExchangeDeal) -> dict | None:
    """عربية المعرض المختارة للعميل: اسمها وسعرها وتكلفتها وربحها المتوقع.

    ومعاها سبب منع البيع (فحص ناقص/مستند منتهي) عشان يبان قبل الإتمام مش بعده."""
    if not deal.showroom_product_id:
        return None
    from app.api.cars import _cost_view, _row, sale_guard_reason
    from app.models import Product
    prod = db.get(Product, deal.showroom_product_id)
    detail = _row(db, deal.showroom_product_id)
    if prod is None or detail is None:
        return None
    cost = _cost_view(db, detail, prod)
    # سعر البيع في فاريانت الصنف (retail_price) و_cost_view بيرجّعه جاهز
    price = float(cost.get("asking_price") or 0)
    return {"product_id": prod.id, "name": prod.name, "code": prod.code,
            "status": detail.status, "price": price,
            "real_cost": cost.get("real_cost"), "expected_profit": round(price - float(cost.get("real_cost") or 0), 2),
            "sale_block": sale_guard_reason(db, detail)}


def _difference(db: Session, deal: CarExchangeDeal) -> dict | None:
    """فرق الاستبدال = سعر عربية المعرض − سعر شراء عربية العميل المعتمد (أو تقييم المعرض).

    لو عربية العميل أغلى، الفرق «مستحق للعميل» — مش رقم سالب.
    """
    show = _showroom(db, deal)
    if show is None:
        return None
    theirs = deal.approved_price if deal.approved_price is not None else deal.valuation_price
    if theirs is None:
        return {"showroom_price": show["price"], "customer_car_value": None,
                "amount": None, "customer_due": None, "payable_by_customer": None}
    diff = round(show["price"] - float(theirs), 2)
    return {"showroom_price": show["price"], "customer_car_value": float(theirs),
            "amount": diff, "payable_by_customer": max(diff, 0.0),
            "customer_due": max(-diff, 0.0)}


EXCH_NOTE = "استبدال "


def _exchange_hold(db: Session, product_id: int):
    """الحجز الفعّال بتاع صفقة استبدال على العربية (لو موجود)."""
    from app.models import CarReservation
    return db.scalar(select(CarReservation).where(CarReservation.product_id == product_id,
                                                  CarReservation.status == "active",
                                                  CarReservation.note.like(EXCH_NOTE + "%")).limit(1))


def _hold_car(db: Session, deal: CarExchangeDeal) -> None:
    """الاعتماد بيحجز عربية المعرض: حجز فعّال باسم عميل الصفقة وحالة «محجوزة».

    ده نفس ميكانيزم «حجز وعربون» اللي الشاشة والبيع بيعرفوه، فالعربية بتتقفل في البيع
    وبتظهر عليها علامة الحجز، ولحد ما الصفقة تتلغي أو ترجع مسودة الحجز بيتفك.
    """
    from app.api.cars import _row
    from app.models import CarReservation
    if not deal.showroom_product_id:
        return
    for old in db.scalars(select(CarReservation).where(
            CarReservation.product_id == deal.showroom_product_id,
            CarReservation.status == "active",
            CarReservation.note == EXCH_NOTE + deal.number)).all():
        old.status = "released"
    db.add(CarReservation(product_id=deal.showroom_product_id, customer_name=deal.customer_name,
                          customer_phone=deal.customer_phone, amount=0, until_date=None,
                          note=EXCH_NOTE + deal.number, status="active"))
    detail = _row(db, deal.showroom_product_id)
    if detail is not None:
        detail.status = "reserved"
    db.flush()


def _release_hold(db: Session, deal: CarExchangeDeal) -> None:
    """إلغاء الصفقة أو رجوعها مسودة بيرجّع العربية «جاهزة للبيع» لو مفيش حجز تاني عليها."""
    from app.api.cars import _row
    from app.models import CarReservation
    if not deal.showroom_product_id:
        return
    mine = db.scalars(select(CarReservation).where(
        CarReservation.product_id == deal.showroom_product_id,
        CarReservation.status == "active",
        CarReservation.note == EXCH_NOTE + deal.number)).all()
    for row in mine:
        row.status = "released"
    db.flush()
    still = db.scalar(select(CarReservation).where(CarReservation.product_id == deal.showroom_product_id,
                                                  CarReservation.status == "active").limit(1))
    detail = _row(db, deal.showroom_product_id)
    if detail is not None and still is None and (detail.status or "") == "reserved":
        detail.status = "ready"
    db.flush()


@router.get("/exchanges")
def list_exchanges(status: str | None = None, q: str | None = None,
                   db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(CarExchangeDeal)
    if status:
        stmt = stmt.where(CarExchangeDeal.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(func.coalesce(CarExchangeDeal.customer_name, "").ilike(like)
                          | func.coalesce(CarExchangeDeal.customer_phone, "").ilike(like)
                          | func.coalesce(CarExchangeDeal.chassis_no, "").ilike(like)
                          | CarExchangeDeal.number.ilike(like))
    rows = db.scalars(stmt.order_by(CarExchangeDeal.id.desc()).limit(200)).all()
    return {"deals": [{"id": d.id, "number": d.number, "status": d.status,
                       "status_ar": STATUS_AR.get(d.status, d.status),
                       "customer_name": d.customer_name, "customer_phone": d.customer_phone,
                       "car": " ".join(x for x in (d.car_brand, d.car_model) if x),
                       "created_at": d.created_at.isoformat() if d.created_at else None} for d in rows],
            "statuses": [{"value": s, "label": STATUS_AR[s]} for s in STATUSES]}


@router.post("/exchanges", status_code=201)
def create_exchange(data: ExchangeIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """صفقة جديدة — لازم يكون فيها عميل من أول لحظة: مفيش صفقة من غير عميل."""
    cid = _cid(db)
    name = (data.customer_name or "").strip()
    cust = None
    if data.customer_id is not None:
        cust = db.get(Customer, data.customer_id)
        if cust is None or cust.company_id != cid:
            raise HTTPException(422, "العميل المختار مش موجود في عملاء المعرض")
    elif name:
        cust = db.scalar(select(Customer).where(Customer.company_id == cid,
                                               func.lower(Customer.name) == name.lower()))
    if cust is None and len(name) < 2:
        raise HTTPException(422, "مفيش صفقة استبدال من غير عميل — اختار عميل أو اكتب اسمه وموبايله")
    n = (db.scalar(select(func.count(CarExchangeDeal.id)).where(CarExchangeDeal.company_id == cid)) or 0) + 1
    deal = CarExchangeDeal(company_id=cid, number=f"EXC-{n:06d}", status="draft", created_by_id=user.id,
                           customer_id=cust.id if cust else None,
                           customer_name=cust.name if cust else name,
                           customer_phone=(cust.phone if cust else (data.customer_phone or "").strip() or None))
    db.add(deal)
    db.flush()
    db.commit()
    return _view(db, deal)


@router.get("/exchanges/{deal_id}")
def get_exchange(deal_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    return _view(db, deal)


@router.put("/exchanges/{deal_id}")
def save_exchange(deal_id: int, data: ExchangeIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """حفظ خطوة من خطوات الصفقة. كل خطوة ليها تحققها — مش ممكن تتخطى خطوة ناقصة."""
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status not in ("draft", "approved"):
        raise HTTPException(409, "الصفقة اتقفلت — مفيش تعديل بعد الإتمام أو الإلغاء")
    # بعد الاعتماد: بيانات عربية العميل (ماركة/شاسيه/لوحة/عداد) بتتعدل عادي وبتتحفظ.
    # اللي مش بيتعدل هو العميل نفسه — تغييره بيغيّر مين مدين بالفلوس والاعتماد اتعمل عليه.
    if deal.status == "approved" and (data.customer_id is not None or (data.customer_name or "").strip()):
        raise HTTPException(409, "العميل ما يتغيرش بعد الاعتماد — ارجع الصفقة مسودة (زرار «رجوع مسودة») وغيّره")
    # الخطوة ١: العميل — موجود في العملاء أو اسم وموبايل
    if data.customer_id is not None:
        cust = db.get(Customer, data.customer_id)
        if cust is None or cust.company_id != deal.company_id:
            raise HTTPException(422, "العميل المختار مش موجود في عملاء المعرض")
        deal.customer_id = cust.id
        deal.customer_name = cust.name
        deal.customer_phone = cust.phone
    elif (data.customer_name or "").strip():
        name = data.customer_name.strip()
        phone = (data.customer_phone or "").strip()
        if len(name) < 2:
            raise HTTPException(422, "اسم العميل قصير جداً")
        existing = db.scalar(select(Customer).where(Customer.company_id == deal.company_id,
                                                    func.lower(Customer.name) == name.lower()))
        if existing is not None:
            deal.customer_id = existing.id
            deal.customer_name = existing.name
            deal.customer_phone = existing.phone or phone or None
        else:
            deal.customer_id = None
            deal.customer_name = name
            deal.customer_phone = phone or None
    for f in ("car_brand", "car_model", "car_color", "chassis_no", "engine_no", "plate_no",
              "licence_status", "notes"):
        v = getattr(data, f)
        if v is not None:
            setattr(deal, f, (v or "").strip() or None)
    if data.car_year is not None:
        deal.car_year = data.car_year
    if data.odometer_km is not None:
        deal.odometer_km = data.odometer_km
    if data.licence_expires_on is not None:
        deal.licence_expires_on = data.licence_expires_on
    # الخطوة ٢: لو اتبعتت بيانات عربية، لازم تكتمل (ماركة + موديل + شاسيه)
    if any([data.car_brand, data.car_model, data.chassis_no]):
        missing = [ar for ar, v in (("الماركة", deal.car_brand), ("الموديل", deal.car_model),
                                    ("الشاسيه", deal.chassis_no)) if not v]
        if missing:
            raise HTTPException(422, "ناقص في عربية العميل: " + "، ".join(missing))
    db.commit()
    db.refresh(deal)
    return _view(db, deal)


class ValuationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: dict | None = None
    requested_price: Decimal | None = Field(default=None, ge=0)
    valuation_price: Decimal | None = Field(default=None, ge=0)
    repair_estimate: Decimal | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class ShowroomCarIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved_price: Decimal | None = Field(default=None, ge=0)


class CustomerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=50)


@router.patch("/exchanges/{deal_id}/customer")
def set_customer(deal_id: int, data: CustomerIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """ربط العميل بالاستبدال من ملف العملاء (بحث) أو بعد إضافة عميل جديد — بيانات بس."""
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status in ("completed", "cancelled"):
        raise HTTPException(400, "الصفقة دي اتقفلت — مش بيتعدل فيها")
    if data.customer_id is not None:
        cust = db.get(Customer, data.customer_id)
        if cust is None or cust.company_id != deal.company_id:
            raise HTTPException(422, "العميل المختار مش موجود في عملاء المعرض")
        deal.customer_id = cust.id
        deal.customer_name = cust.name
        deal.customer_phone = cust.phone
    else:
        name = (data.customer_name or "").strip()
        if len(name) < 2:
            raise HTTPException(422, "اكتب اسم العميل")
        deal.customer_name = name
        if data.customer_phone is not None:
            deal.customer_phone = data.customer_phone.strip() or None
    db.commit(); db.refresh(deal)
    return _view(db, deal)


@router.patch("/exchanges/{deal_id}/valuation")
def set_valuation(deal_id: int, data: ValuationIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """المرحلة ٣: بنود فحص عربية العميل وتقييم المعرض. بيانات بس — مفيش مخزون ولا قيد."""
    import json
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status in ("completed", "cancelled"):
        raise HTTPException(400, "الصفقة دي اتقفلت — مش بيتعدل فيها")
    # التقييم بيحرّك فلوس (فرق الاستبدال) — بعد الاعتماد لازم رجوع مسودة، ورسالة تقول كده
    # التعديل مسموح طول ما الصفقة ما اتعتمدتش. قبل كده كان «المسودة بس»، وأول حفظ
    # بينقل الحالة لـ«تحت التقييم» فالحفظ التاني كان بيترفض بـ409 والمستخدم فاكر إنه بيحفظ.
    if deal.status not in ("draft", "under_valuation", "pending_approval"):
        raise HTTPException(409, "التقييم اتقفل بعد الاعتماد — اضغط «رجوع مسودة» وغيّره")
    if data.items is not None:
        deal.valuation_json = json.dumps(data.items, ensure_ascii=False)
    if data.requested_price is not None:
        deal.requested_price = data.requested_price
    if data.valuation_price is not None:
        deal.valuation_price = data.valuation_price
    if data.repair_estimate is not None:
        deal.repair_estimate = data.repair_estimate
    if data.notes is not None:
        deal.notes = (data.notes or "").strip() or None
    if deal.status == "draft":
        deal.status = "under_valuation"
    try:
        db.commit()
    except Exception as exc:      # السبب الحقيقي لازم يوصل للمستخدم، مش «خطأ غير متوقع»
        db.rollback()
        raise HTTPException(400, "مقدرتش أحفظ التقييم: " + str(exc)[:200])
    db.refresh(deal)
    return _view(db, deal)


@router.patch("/exchanges/{deal_id}/showroom-car")
def pick_showroom_car(deal_id: int, data: ShowroomCarIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """المرحلة ٤: عربية المعرض اللي بتتباع للعميل. لازم تكون موجودة ومتاحة."""
    from app.api.cars import _row
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status in ("completed", "cancelled"):
        raise HTTPException(400, "الصفقة دي اتقفلت — مش بيتعدل فيها")
    detail = _row(db, data.product_id)
    if detail is None:
        raise HTTPException(404, "العربية مش موجودة في ملفات المعرض")
    if (detail.status or "") in ("sold", "delivered"):
        raise HTTPException(400, "العربية دي متباعة — اختار عربية تانية")
    other = _exchange_hold(db, data.product_id)
    if other is not None and other.note != EXCH_NOTE + deal.number:
        raise HTTPException(400, f"العربية دي محجوزة في صفقة استبدال تانية ({other.note.replace(EXCH_NOTE, '')})")
    busy = db.scalar(select(CarReservation).where(CarReservation.product_id == data.product_id,
                                                  CarReservation.status == "active",
                                                  CarReservation.note.notlike(EXCH_NOTE + "%")).limit(1))
    if busy is not None:
        raise HTTPException(400, f"العربية دي محجوزة لعميل آخر ({busy.customer_name or ''}) — فك الحجز الأول")
    deal.showroom_product_id = data.product_id
    db.commit(); db.refresh(deal)
    return _view(db, deal)


@router.post("/exchanges/{deal_id}/approve")
def approve_exchange(deal_id: int, data: ApproveIn, db: Session = Depends(get_db),
                     user: User = Depends(require_permission("cars.approve"))):
    """اعتماد سعر شراء عربية العميل. مينفعش تعتمد قبل التقييم واختيار عربية المعرض."""
    from datetime import datetime as _dt
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status in ("completed", "cancelled"):
        raise HTTPException(400, "الصفقة دي اتقفلت")
    # اعتماد على عربية فاضية = عقد فاضي: لازم ماركة وموديل وشاسيه الأول
    miss = [ar for ar, v in (("الماركة", deal.car_brand), ("الموديل", deal.car_model),
                             ("الشاسيه", deal.chassis_no)) if not (v or "").strip()]
    if miss:
        raise HTTPException(400, "سجّل عربية العميل الأول — ناقص: " + "، ".join(miss))
    items = _json(deal.valuation_json) or {}
    missing_items = [ar for k, ar in (("motor", "الموتور والفتيس"), ("chassis", "الشاسيه والهيكل"),
                                     ("paint", "الدهان"), ("suspension", "العفشة والفرامل"),
                                     ("electric", "الكهربا والتكييف"), ("docs", "المستندات والرخصة"))
                     if not items.get(k)]
    if missing_items:
        raise HTTPException(400, "الفحص ناقص — لسه ما اتسجلش: " + "، ".join(missing_items))
    if deal.valuation_price is None:
        raise HTTPException(400, "قيّم عربية العميل الأول — مفيش اعتماد من غير تقييم")
    if not deal.showroom_product_id:
        raise HTTPException(400, "اختار عربية المعرض اللي هتتباع للعميل الأول")
    price = data.approved_price if data.approved_price is not None else deal.valuation_price
    if price <= 0:
        raise HTTPException(400, "سعر الشراء المعتمد لازم يكون أكبر من صفر")
    other = _exchange_hold(db, deal.showroom_product_id)
    if other is not None and other.note != EXCH_NOTE + deal.number:
        raise HTTPException(400, f"العربية دي محجوزة في صفقة استبدال تانية ({other.note.replace(EXCH_NOTE, '')}) — الغِ الصفقة التانية الأول")
    deal.approved_price = price
    deal.approved_by_id = user.id
    deal.approved_at = _dt.now().astimezone()
    deal.status = "approved"
    # الاعتماد بيحجز عربية المعرض — مفيش وعد لعربية واحدة لعميلين
    _hold_car(db, deal)
    db.commit(); db.refresh(deal)
    return _view(db, deal)


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=300)


@router.post("/exchanges/{deal_id}/cancel")
def cancel_exchange(deal_id: int, data: StatusIn | None = None, db: Session = Depends(get_db),
                    user: User = Depends(UPDATE)):
    """إلغاء الصفقة: الحجز بيتفك والعربية ترجع «جاهزة للبيع». مفيش أي حركة مخزون أو قيد."""
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status == "completed":
        raise HTTPException(400, "الصفقة دي اكتملت — مش بتتلغي، اتعملها إرجاع")
    _release_hold(db, deal)
    deal.status = "cancelled"
    if data and (data.reason or "").strip():
        deal.notes = ((deal.notes or "") + " | إلغاء: " + data.reason.strip()).strip(" |")
    db.commit(); db.refresh(deal)
    return _view(db, deal)


@router.post("/exchanges/{deal_id}/reopen")
def reopen_exchange(deal_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """رجوع الصفقة مسودة: الاعتماد بيتشال والحجز بيتفك (لازم اعتماد تاني)."""
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status == "completed":
        raise HTTPException(400, "الصفقة دي اكتملت — مش بترجع مسودة")
    _release_hold(db, deal)
    deal.status = "draft"
    deal.approved_price = None
    deal.approved_by_id = None
    deal.approved_at = None
    db.commit(); db.refresh(deal)
    return _view(db, deal)



class CompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pay_method: str = "cash"        # cash / bank_transfer / credit (الباقي على العميل)
    confirm_loss: bool = False      # لو سعر عربية المعرض أقل من تكلفتها


@router.post("/exchanges/{deal_id}/complete")
def complete_exchange(deal_id: int, data: CompleteIn, db: Session = Depends(get_db),
                      user: User = Depends(UPDATE)):
    """إتمام الاستبدال في صفقة واحدة: بيع عربية المعرض + شراء عربية العميل بقيد واحد.

    بيعيد استخدام نفس مسار البيع الموجود (cars/deals + الفاتورة) عشان المخزون والإيراد
    والتكلفة والربح والاستبدال كلهم يتحسبوا بنفس الكود المُختبَر — مش نسخة تانية من الحسابات.
    """
    from starlette.requests import Request as _Request
    from app.api import car_deals as cd
    from app.services.periods import period_for

    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if deal.status == "completed":
        raise HTTPException(400, "الصفقة دي اتكملت قبل كده")
    if deal.status == "cancelled":
        raise HTTPException(400, "الصفقة دي ملغاة")
    if deal.status != "approved":
        raise HTTPException(400, "اعتمد سعر عربية العميل الأول — مفيش إتمام من غير اعتماد")
    show = _showroom(db, deal)
    if show is None:
        raise HTTPException(400, "الصفقة مش مربوطة بعربية معرض")
    if data.pay_method not in ("cash", "bank_transfer", "credit"):
        raise HTTPException(400, "طريقة سداد الفرق لازم تكون كاش أو تحويل أو آجل على العميل")
    # الشهر المقفول: بنقولها هنا برسالة واحدة مفهومة قبل ما نحاول نرحّل
    period = period_for(db, deal.company_id, date.today())
    if period is not None and period.status == "closed":
        raise HTTPException(400, (
            f"الفترة مقفولة حتى {period.ends_on:%d/%m/%Y} — مش ينفع تسجّل حركة بتاريخ {date.today():%d/%m/%Y}. "
            "غيّر التاريخ أو افتح الفترة من شاشة الحسابات ← إقفال الفترة"))

    diff = _difference(db, deal) or {}
    payable = float(diff.get("payable_by_customer") or 0)
    customer_due = float(diff.get("customer_due") or 0)
    # عربية العميل أغلى: الفرق بيتسجل تلقائي حسب اختيار صريح (كاش/تحويل/لاحقًا)، مش يسيب للنسيان
    if customer_due > 0.005 and data.pay_method not in ("cash", "bank_transfer", "credit"):
        raise HTTPException(400, "الفرق مستحق للعميل — اختار إزاي المعرض هيدفعه: كاش من الخزينة، تحويل بنكي، أو لاحقًا على حسابه")

    # الاستبدال في البيع بيتحط بقيمة عربية المعرض كحد أقصى (مسار البيع ما بيقبلش استبدال أكبر من الثمن)،
    # والزيادة بتتسجل بعد الفاتورة كقيمة مخزون حقيقية + رصيد للعميل.
    trade_value = min(float(deal.approved_price or 0), float(show["price"]))
    payload = cd.DealIn(
        product_id=deal.showroom_product_id,
        customer_id=deal.customer_id, customer_name=deal.customer_name, customer_phone=deal.customer_phone,
        asking_price=float(show["price"]), agreed_price=float(show["price"]),
        payments=[cd.PaymentIn(kind=(data.pay_method if payable > 0 else "cash"), amount=payable,
                               method_code=("cash" if data.pay_method == "cash" else data.pay_method))],
        tradein=cd.TradeInDealIn(
            brand=deal.car_brand, model=deal.car_model, year=deal.car_year,
            chassis_no=deal.chassis_no, plate_no=deal.plate_no,
            odometer_km=float(deal.odometer_km) if deal.odometer_km is not None else None,
            condition=deal.notes, value=trade_value,
            # عربية العميل بتدخل المخزن بقيمتها المعتمدة كاملة، حتى لو أغلى من عربية المعرض:
            # الفرق مش خسارة في تكلفتها، وبيتقفل كرصيد للعميل في ١٢٠٠ بنفس القيد.
            stock_value=float(deal.approved_price or 0),
            fair=float(deal.valuation_price) if deal.valuation_price is not None else None),
        note=f"استبدال {deal.number}")
    # الحجز بيمنع البيع (وده المطلوب)، فبنفكّه لحظة الإتمام. لو أي خطوة فشلت، بنرجّع الحجز
    # زي ما كان — العربية متسيبش مفتوحة لعميل تاني بسبب محاولة فاشلة.
    _release_hold(db, deal)
    db.commit()
    try:
        created = cd.create_deal(payload, db=db, user=user)
        cd_id = int(created["id"])
        from app.models import CarDeal
        car_deal = db.get(CarDeal, cd_id)
        # اعتماد التقييم في شاشة الاستبدال هو اعتماد الاستبدال نفسه
        # الاستبدال ممكن يغطي الثمن كله (فرق صفر): سطر دفع بقيمة صفر بيثبت إن طريقة السداد
        # اتحددت، من غير أي حركة فلوس (الفلاتر بتشيل الصفر من المدفوعات الحقيقية).
        from app.models import CarDealPayment
        if payable <= 0.005:
            db.add(CarDealPayment(deal_id=cd_id, kind="cash", method_code="cash", amount=0,
                                  collected=True, collected_on=date.today()))
            db.flush()
        car_deal.tradein_approved_by_id = user.id
        car_deal.approved_by_id = user.id
        car_deal.below_min = False
        db.commit()

        stub = _Request({"type": "http", "method": "POST", "path": f"/api/v1/cars/deals/{cd_id}/invoice",
                         "headers": [], "client": ("127.0.0.1", 0), "server": ("internal", 0),
                         "scheme": "http", "query_string": b""})
        res = cd.invoice_deal(cd_id, stub, cd.DealInvoiceIn(confirm_loss=data.confirm_loss), db=db, user=user)
    except Exception:
        db.rollback()
        _hold_car(db, deal)      # رجّع الحجز زي ما كان
        db.commit()
        raise
    # الزيادة (لو عربية العميل أغلى) مسجّلة أصلاً في قيد الاستبدال نفسه: العربية داخلة ١٣٢٠
    # بقيمتها الحقيقية و١٢٠٠ اتحمل بالرصيد اللي للعميل. مفيش قيد تاني للزيادة — القيد التاني
    # كان بيحطها في ١٣٠٠ (مخزون مبيعات) فيطلع الحساب بالسالب.
    # لو اختار كاش/تحويل، بيتصرف له فورًا ويقفل الرصيد.
    payout = None
    if customer_due > 0.005:
        from app.services.ledger import Line, post_entry
        from app.models import Customer
        from app.services.posting import method_by_code
        cust_id = deal.customer_id
        if cust_id is None:
            cust = db.scalar(select(Customer).where(Customer.company_id == deal.company_id,
                                                    func.lower(Customer.name) == (deal.customer_name or "").lower()))
            cust_id = cust.id if cust else None
        if cust_id is None:
            raise HTTPException(400, "الفرق مستحق للعميل ومحتاج عميل مسجل — سجّل العميل في شاشة العملاء الأول")
        if data.pay_method in ("cash", "bank_transfer"):
            method = method_by_code(db, deal.company_id, data.pay_method)
            entry, _created = post_entry(db, company_id=deal.company_id, entry_date=date.today(),
                                         source_type="cars_exchange_payout", source_id=deal.id,
                                         lines=[Line("1200", debit=customer_due, customer_id=cust_id, memo="سداد رصيد العميل"),
                                                Line(method.account_id, credit=customer_due, memo="صرف فرق استبدال")],
                                         memo=f"سداد فرق استبدال للعميل — {deal.number}", user_id=user.id)
            payout = {"amount": customer_due, "method": data.pay_method, "entry": entry.number}

    deal.status = "completed"
    _release_hold(db, deal)
    db.commit(); db.refresh(deal)
    return {"exchange": _view(db, deal), "sale": res, "payout": payout,
            "difference": diff, "payable": payable, "customer_due": customer_due}


@router.post("/exchanges/{deal_id}/photos", status_code=201)
def add_photo(deal_id: int, data: PhotoIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    count = db.scalar(select(func.count(CarExchangePhoto.id)).where(CarExchangePhoto.deal_id == deal_id)) or 0
    if count >= 10:
        raise HTTPException(422, "الحد الأقصى ١٠ صور لعربية العميل")
    p = CarExchangePhoto(deal_id=deal_id, image=data.image, position=count)
    db.add(p)
    db.commit()
    return _view(db, deal)


@router.delete("/exchanges/{deal_id}/photos/{photo_id}")
def del_photo(deal_id: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    p = db.get(CarExchangePhoto, photo_id)
    if p is None or p.deal_id != deal_id:
        raise HTTPException(404, "الصورة مش موجودة")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/exchanges/{deal_id}/documents", status_code=201)
def add_doc(deal_id: int, data: DocIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    deal = db.get(CarExchangeDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    d = CarExchangeDocument(deal_id=deal_id, kind=data.kind, number=data.number, image=data.image)
    db.add(d)
    db.commit()
    return _view(db, deal)
