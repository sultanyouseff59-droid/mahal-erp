"""The cars module: vehicle details on top of the normal product, plus what the car cost.

Nothing here sells, buys or moves stock — the core already does that. This adds the vehicle
facts (chassis, engine, year, odometer, plate, inspection) and a per-car cost/profit view built
from the same stock balances and the same invoice lines the rest of the program uses.
"""
import json
import re
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.services.modules import company_id as company_of
from app.core.database import get_db
from app.models import (CarDetail, CarDocument, CarExpense, CarFollowup, CarJob, CarJobLine, CarPhoto, CarReservation, CarSaleContract, CarStocktake,
                        CarInstallmentPart, CarInstallmentPlan, CarStocktakeExtra, CarStocktakeLine, CarTradeIn, CarWarranty,
                        Product, ProductVariant, PurchaseInvoice, PurchaseInvoiceLine,
                        SalesInvoice, SalesInvoiceLine, StockBalance, StockMove, User, Account, JournalEntry, JournalLine, Supplier)

router = APIRouter(prefix="/cars", tags=["cars"])

VIEW = require_permission("cars.view")
UPDATE = require_permission("cars.update")

STATUSES = ("available", "reserved", "sold", "service")


class CarIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chassis_no: str | None = None
    engine_no: str | None = None
    model_year: int | None = None
    odometer_km: float | None = None
    plate_no: str | None = None
    inspection_due: date | None = None
    status: str | None = None      # مش إجباري في التحديث الجزئي؛ لو جاي بيتحفظ زي ما هو
    notes: str | None = None
    commission_amount: float | None = None
    commission_to: str | None = None
    brand_text: str | None = None
    model: str | None = None
    trim: str | None = None
    color_text: str | None = None
    fuel: str | None = None
    gearbox: str | None = None
    engine_cc: int | None = None
    branch: str | None = None
    purchase_date: date | None = None
    purchase_price: float | None = None
    asking_price: float | None = None
    asking_price_max: float | None = None


def _row(db: Session, product_id: int) -> CarDetail | None:
    return db.scalar(select(CarDetail).where(CarDetail.product_id == product_id))


def _audit_car(db: Session, user: User | None, action: str, product_id: int | None = None,
               stocktake_id: int | None = None, before: dict | None = None, after: dict | None = None) -> None:
    """سجل حركة العربيات: كل تغيير على عربية أو جرد بيتكتب بمين وامتى — القيد نفسه بيتسجل في audit_logs."""
    from app.services.audit import log_audit
    entity, eid = ("car_stocktake", str(stocktake_id)) if stocktake_id else ("car", str(product_id))
    log_audit(db, user=user, action=action, entity=entity, entity_id=eid, before=before, after=after)


@router.get("/history")
def car_history(chassis: str | None = None, plate: str | None = None, engine: str | None = None,
                db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """كشف العربية قبل ما تتسجل: هل اتشرت أو اتباعت قبل كده في النظام؟

    بيرجع كل سجل سابق بنفس الشاسيه/اللوحة/الموتور — بائع، تاريخ شراء، سعر، وحالة البيع
    (فاتورة أو عقد) — عشان ما تتسجلش مرتين وما يتشراش نفس الشاسيه تاني من غير ما يعرف.
    """
    keys = {"chassis": _norm(chassis), "plate": _norm(plate), "engine": _norm(engine)}
    if not any(keys.values()):
        return {"seen_before": False, "matches": [], "reason": "مفيش رقم شاسيه أو لوحة أو موتور تبحث بيه"}
    out = []
    for detail, prod in db.execute(select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)).all():
        hit = [f for f in ("chassis", "plate", "engine")
               if keys[f] and _norm(getattr(detail, {"chassis": "chassis_no", "plate": "plate_no",
                                                     "engine": "engine_no"}[f])) == keys[f]]
        if not hit:
            continue
        sold = db.execute(select(SalesInvoice.number, SalesInvoice.created_at, SalesInvoice.total, SalesInvoice.customer_name)
                          .join(SalesInvoiceLine, SalesInvoiceLine.invoice_id == SalesInvoice.id)
                          .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                          .where(ProductVariant.product_id == prod.id, SalesInvoice.status == "posted")
                          .order_by(SalesInvoice.created_at.desc())).first()
        out.append({"product_id": prod.id, "code": prod.code, "name": prod.name,
                    "matched_on": hit, "status": _canon_status(detail.status),
                    "status_label": _status_label(detail.status),
                    "purchase_date": detail.purchase_date.isoformat() if detail.purchase_date else None,
                    "purchase_price": float(detail.purchase_price or 0),
                    "seller_name": detail.seller_name, "seller_phone": detail.seller_phone,
                    "sold_on": sold[1].date().isoformat() if sold and sold[1] else None,
                    "sold_invoice": sold[0] if sold else None,
                    "sold_price": float(sold[2]) if sold else None,
                    "sold_to": sold[3] if sold else None})
    return {"seen_before": bool(out), "matches": out,
            "reason": "" if out else "مفيش عربية بنفس الرقم مسجلة قبل كده"}


@router.get("/vehicles")
def vehicles(include_returned: bool = False, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Every product that carries vehicle details, with its current stock and what it sold for.

    العربية اللي رجعت للمورد بمستند مرتجع مُرحّل حالتها `returned_supplier` ومش في المعرض،
    فمش بتظهر في القايمة (ولا في البيع ولا الحجز ولا العروض). `include_returned=1` بترجّعها
    لأي شاشة عايزة تعرضها بالحالة.
    """
    stmt = (select(CarDetail, Product)
            .join(Product, Product.id == CarDetail.product_id)
            .order_by(CarDetail.id.desc()))
    rows = db.execute(stmt).all()
    # لو مرتجع مورد اتلغى/اترجّع والمخزون رجع، الحالة بترجع زي ما كانت أول ما القايمة تتقرا.
    _back = [d.product_id for d, _p in rows if (d.status or "").strip() == "returned_supplier"]
    if _back:
        sync_returned_car_status(db, _back)
        db.commit()          # الحالة المرجوعة تتثبت، وإلا القراءة بترجع من غير كتابة
        rows = db.execute(stmt).all()
    out = []
    for detail, prod in rows:
        if not include_returned and (detail.status or "").strip() == "returned_supplier":
            continue
        qty = db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                        .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
                        .where(ProductVariant.product_id == prod.id)) or 0
        sold = db.scalar(select(func.coalesce(func.sum(SalesInvoiceLine.qty * SalesInvoiceLine.unit_price), 0))
                         .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                         .where(ProductVariant.product_id == prod.id)) or 0
        cost = db.scalar(select(func.coalesce(func.sum(PurchaseInvoiceLine.qty * PurchaseInvoiceLine.unit_cost), 0))
                         .join(ProductVariant, ProductVariant.id == PurchaseInvoiceLine.variant_id)
                         .where(ProductVariant.product_id == prod.id)) or 0
        spent = db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                          .where(CarExpense.product_id == prod.id)) or 0
        # a car that came in as a trade-in carries its value from the exchange record, so its profit is
        # real without waiting for a purchase invoice to be typed
        traded = db.scalar(select(func.coalesce(func.max(CarTradeIn.amount), 0))
                           .where(CarTradeIn.tradein_product_id == prod.id)) or 0
        if float(cost) <= 0:
            # عربية جت استبدال: تكلفتها قيمتها المعتمدة كاملة (مش الجزء اللي قفل الفاتورة)،
            # وإلا ربحها لما تتباع يطلع مبالغ فيه بالزيادة اللي دفعها المعرض للعميل.
            _typed = db.scalar(select(func.coalesce(func.max(CarDetail.purchase_price), 0))
                               .where(CarDetail.product_id == prod.id)) or 0
            if float(_typed) > 0:
                cost = _typed
            elif float(traded) > 0:
                cost = traded
        res = db.scalar(select(CarReservation).where(CarReservation.product_id == prod.id,
                                                    CarReservation.status == "active")
                        .order_by(CarReservation.id.desc()))
        docs = db.scalars(select(CarDocument).where(CarDocument.product_id == prod.id)
                          .order_by(CarDocument.expires_on)).all()
        # تاريخ دخول العربية: أول فاتورة توريد، وإلا تاريخ إنشاء سجل العربية
        arrived = db.scalar(select(func.min(PurchaseInvoice.created_at))
                            .join(PurchaseInvoiceLine, PurchaseInvoiceLine.invoice_id == PurchaseInvoice.id)
                            .join(ProductVariant, ProductVariant.id == PurchaseInvoiceLine.variant_id)
                            .where(ProductVariant.product_id == prod.id))
        detail = _row(db, prod.id)
        if hasattr(arrived, "date"):
            arrived = arrived.date()
        arrived_on = arrived or (detail.purchase_date if detail and detail.purchase_date else
                                 (detail.created_at.date() if detail and detail.created_at else None))
        days_in = (date.today() - arrived_on).days if arrived_on else None
        limit = int(_setting(db, "car_aging_days", "60") or 60)
        commission = float(detail.commission_amount or 0) if detail else 0.0
        # المصاريف المرسملة بقت جزء من تكلفة المخزون (cost_pool) فمش بتتخصم تاني هنا
        cap = db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                        .where(CarExpense.product_id == prod.id, CarExpense.capitalised.is_(True))) or 0
        plain = db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                          .where(CarExpense.product_id == prod.id, CarExpense.capitalised.is_(False))) or 0
        from app.models import JournalEntry
        contract_id = db.scalar(select(func.max(JournalEntry.source_id)).where(
            JournalEntry.source_type == "cars_contract",
            JournalEntry.source_id.in_(select(CarInstallmentPlan.id).where(CarInstallmentPlan.product_id == prod.id))))
        out.append({
            "product_id": prod.id, "name": prod.name, "code": prod.code, "contract_id": contract_id,
            "cost": float(cost), "capitalised": float(cap), "expenses_total": float(plain),
            "total_cost": float(cost) + float(cap),
            "commission": commission, "commission_to": (detail.commission_to if detail else None),
            "arrived_on": arrived_on.isoformat() if arrived_on else None,
            "days_in_showroom": days_in, "aging_limit": limit,
            "aging": bool(days_in is not None and days_in >= limit),
            "profit": float(sold) - float(cost) - float(cap) - float(plain) - commission,
            "reserved_by": res.customer_name if res else None,
            "reserved_phone": res.customer_phone if res else None,
            "reserved_amount": float(res.amount) if res else None,
            "reserved_until": res.until_date.isoformat() if res and res.until_date else None,
            "documents": [{"id": d.id, "kind": d.kind, "number": d.number,
                           "expires_on": d.expires_on.isoformat() if d.expires_on else None} for d in docs],
            "licence_due": next((d.expires_on.isoformat() for d in docs
                                 if d.expires_on and d.kind in ("licence", "registration")), None),
            "chassis_no": detail.chassis_no, "engine_no": detail.engine_no,
            "model_year": detail.model_year, "odometer_km": float(detail.odometer_km) if detail.odometer_km is not None else None,
            "plate_no": detail.plate_no,
            "inspection_due": detail.inspection_due.isoformat() if detail.inspection_due else None,
            "status": detail.status, "notes": detail.notes,
            # الاستحواذ: البائع والفحص — بتظهر في ملف العربية عشان تفضل مع العربية مش في ورقة
            "car_kind": detail.car_kind or "used",
            "seller_kind": detail.seller_kind, "seller_name": detail.seller_name,
            "seller_phone": detail.seller_phone, "seller_national_id": detail.seller_national_id,
            "seller_address": detail.seller_address, "seller_source": detail.seller_source,
            "broker_id": detail.broker_id,
            "inspection_score": detail.inspection_score,
            "inspected_on": detail.inspected_on.isoformat() if detail.inspected_on else None,
            "inspection_items": (json.loads(detail.inspection_json) if detail.inspection_json else None),
            "on_hand": float(qty), "sold_value": float(sold),
        })
        # ملف المعرض: نفس أرقام الملف الواحد، عشان القايمة تعرض التكلفة الحقيقية والربح من غير نداء لكل عربية
        _cost = _cost_view(db, detail, prod)
        _ph = _photos(db, prod.id)
        # ربح القايمة بنفس أساس التكلفة الحقيقية (مش فواتير التوريد بس)
        _sold = float(out[-1].get("sold_value") or 0)
        out[-1]["profit"] = round(_sold - _cost["real_cost"] - _cost["commission"], 2) if _sold > 0 else 0.0
        out[-1].update({
            "brand": detail.brand_text, "model": detail.model, "car_type": detail.car_type,
            "display_name": _display_name(prod, detail),
            "trim": detail.trim, "branch": detail.branch,
            "status": _canon_status(detail.status), "status_label": _status_label(detail.status),
            "asking_price": _cost["asking_price"], "asking_price_max": _cost["asking_price_max"],
            "real_cost": _cost["real_cost"],
            "expected_profit": _cost["expected_profit"], "purchase_price": _cost["purchase_price"],
            "car_kind": detail.car_kind or "used",
            "photo": _ph[0]["image"] if _ph else None,
        })
    return {"vehicles": out}


@router.put("/vehicles/{product_id}")
def upsert_vehicle(product_id: int, payload: CarIn, db: Session = Depends(get_db),
                   user: User = Depends(UPDATE)):
    # تحديث جزئي: اللي جاي بس هو اللي بيتغير. الشاشة بتبعت الحقول اللي المستخدم عدّلها،
    # وكان قبل كده أي تحديث بيبعت الحقول كلها فالتحقق من brand/chassis بيفشل على شاشة الحالة.
    given = payload.model_dump(exclude_unset=True)
    if "status" in given and not (payload.status or "").strip():
        raise HTTPException(400, "اكتب حالة العربية")
    prod = db.get(Product, product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    row = _row(db, product_id)
    if row is None:
        row = CarDetail(product_id=product_id)
        db.add(row)
    # الوقود والفتيس: اختيارين بس. القيمة القديمة المسجّلة على نفس العربية بتعدي، وأي قيمة جديدة برة الاختيارين 422.
    _check_car_options(given.get("fuel"), given.get("gearbox"), row.fuel, row.gearbox)
    # رقم الشاسيه ميتكررش — القيد الوحيد الصلب في الشاشة.
    if "chassis_no" in given and payload.chassis_no is not None and not _norm(payload.chassis_no):
        raise HTTPException(400, "رقم الشاسيه مطلوب — العربية مش بتتسجل من غيره")
    if "plate_no" in given and payload.plate_no is not None and not _norm(payload.plate_no):
        raise HTTPException(400, "رقم اللوحة مطلوب — العربية مش بتتسجل من غيره")
    _refuse_duplicate(db, "chassis", given.get("chassis_no"), product_id)
    _refuse_duplicate(db, "engine", given.get("engine_no"), product_id)
    _refuse_duplicate(db, "plate", given.get("plate_no"), product_id)
    if "status" in given:
        # النص العربي (جاهزة للبيع/مباعة/…) بيتطبّع لكود الحالة قبل المقارنة وقبل الحفظ
        old = normalize_status(row.status)
        new = normalize_status(payload.status)
        if new:
            given = {**given, "status": new}
            payload = payload.model_copy(update={"status": new}) if hasattr(payload, "model_copy") else payload
        if new and new != old and new not in TRANSITIONS.get(old, ()):
            allowed = "، ".join(STATUS_LABEL.get(x, x) for x in TRANSITIONS.get(old, ()))
            raise HTTPException(409, f"مينفعش تنقل العربية من «{_status_label(old) or 'بدون حالة'}» لـ«{_status_label(new)}». "
                                     f"الخطوة اللي بعدها مسموح تكون: {allowed or 'مفيش'}.")
    before_price = float(row.purchase_price or 0)
    for field, value in given.items():
        if field == "status" and not (value or "").strip():
            continue
        setattr(row, field, value)
    row.chassis_no = (row.chassis_no or "").strip() or None
    # سعر البيع المطلوب هو سعر الفاريانت اللي البيع بيقرأه — بنخليهم رقم واحد مش رقمين.
    variant = _first_variant(db, product_id)
    if payload.asking_price is not None and variant is not None:
        variant.retail_price = payload.asking_price
    if variant is not None:
        variant.retail_price_max = payload.asking_price_max
    # تغيير سعر الشراء بعد التسجيل: القيد بيتعدّل بالفرق، والتكلفة في المخزون بتتحرك معاه.
    after_price = float(row.purchase_price or 0)
    delta = round(after_price - before_price, 2)
    if delta and variant is not None and _invoiced_cost(db, product_id) <= 0:
        # تعديل سعر الشراء بعد التسجيل: الفرق بيتسوّى على نفس الحساب اللي اتدفع بيه أصلًا
        # (عربية كاش → الخزينة، عربية آجل → المورد). الزيادة والنقصان الاتنين بقيد صح.
        _code = _purchase_credit_code(db, product_id)
        _post_purchase(db, prod, row, variant, user, delta, _code,
                       row.purchase_date or date.today(), delta=True)
    audit_after = {"fields": sorted(payload.model_dump(exclude_unset=True).keys())}
    if "status" in given and _canon_status(row.status) != _canon_status(given.get("status")):
        audit_after["status"] = {"from": _canon_status(row.status), "to": _canon_status(given.get("status"))}
    _audit_car(db, user, "update", product_id, after=audit_after)
    db.commit()
    return {"product_id": product_id, "status": row.status}


@router.get("/audit")
def car_audit(product_id: int | None = None, stocktake_id: int | None = None, limit: int = 50,
              db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """سجل حركة العربيات: مين عمل إيه وامتى. من غير فلتر بيرجّع آخر الحركات على كل العربيات."""
    from app.models import AuditLog
    q = select(AuditLog).where(AuditLog.entity.in_(["car", "car_stocktake"]))
    if product_id is not None:
        q = q.where(AuditLog.entity == "car", AuditLog.entity_id == str(product_id))
    if stocktake_id is not None:
        q = q.where(AuditLog.entity == "car_stocktake", AuditLog.entity_id == str(stocktake_id))
    rows = db.scalars(q.order_by(AuditLog.id.desc()).limit(max(1, min(limit, 200)))).all()
    return [{"id": r.id, "when": r.created_at.isoformat() if r.created_at else None,
             "who": r.username, "action": r.action, "entity": r.entity, "entity_id": r.entity_id,
             "before": r.before, "after": r.after} for r in rows]


@router.get("/alerts")
def alerts(days: int = 30, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """الورق اللي هيخلص: رخص ومستندات كل العربيات اللي تاريخها داخل في المدة الجاية، ومعاه أيام فاضلة."""
    today = date.today()
    until = today + timedelta(days=max(days, 0))
    rows = db.execute(select(CarDocument, Product).join(Product, Product.id == CarDocument.product_id)
                      .where(CarDocument.expires_on.is_not(None), CarDocument.expires_on <= until)
                      .order_by(CarDocument.expires_on)).all()
    out = []
    for doc, prod in rows:
        out.append({"product_id": prod.id, "car": prod.name, "code": prod.code, "kind": doc.kind,
                    "number": doc.number, "expires_on": doc.expires_on.isoformat(),
                    "days_left": (doc.expires_on - today).days, "expired": doc.expires_on < today})
    return {"days": days, "count": len(out), "expired": sum(1 for d in out if d["expired"]), "documents": out}


@router.get("/candidates")
def candidates(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Products with no vehicle details yet, so a car can be attached to an existing item."""
    taken = set(db.scalars(select(CarDetail.product_id)))
    rows = db.scalars(select(Product).order_by(Product.name).limit(500)).all()
    return {"products": [{"id": p.id, "name": p.name, "code": p.code} for p in rows if p.id not in taken]}


# ---------------------------------------------------------------- reservations
class ReserveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_name: str
    customer_phone: str | None = None
    amount: float = 0
    until_date: date | None = None
    note: str | None = None


@router.post("/vehicles/{product_id}/reserve")
def reserve(product_id: int, payload: ReserveIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """A reservation is a record: who, how much, until when — and the car is marked reserved."""
    if not payload.customer_name.strip():
        raise HTTPException(400, "اسم العميل مطلوب")
    prod = db.get(Product, product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    detail_now = _row(db, product_id)
    _v = _first_variant(db, product_id)
    if detail_now is not None and (detail_now.status == "sold" or (_v is not None and _sold_invoice(db, _v.id))):
        raise HTTPException(409, "العربية دي متباعة — مش بتتحجز")
    # العربية اللي رجعت للمورد مش في المعرض: مفيش حجز على حاجة مش موجودة
    if detail_now is not None and (detail_now.status or "").strip() == "returned_supplier":
        raise HTTPException(409, "العربية دي رجعت للمورد — مش في المعرض فمش بتتحجز")
    for old in db.scalars(select(CarReservation).where(CarReservation.product_id == product_id,
                                                       CarReservation.status == "active")).all():
        old.status = "released"
    # الحجز بيتوصل بعميل مسجل (بالرقم أو بالاسم، ولو مش موجود بيتعمل) عشان العربون
    # ورسوم الإلغاء يبانوا في ملفه وكشف حسابه — زي ما عملنا في الموردين.
    _cust = _customer_for(db, prod.company_id, payload.customer_name, payload.customer_phone, None)
    row = CarReservation(product_id=product_id, customer_name=payload.customer_name.strip(),
                         customer_phone=payload.customer_phone, amount=payload.amount,
                         customer_id=(_cust.id if _cust is not None else None),
                         until_date=payload.until_date, note=payload.note, status="active")
    db.add(row)
    detail = _row(db, product_id) or CarDetail(product_id=product_id)
    if detail.id is None:
        db.add(detail)
    detail.status = "reserved"
    db.flush()
    # العربون بيتحفظ كالتزام (2200) مش إيراد — قيد تلقائي من الحدث نفسه
    if (row.amount or 0) > 0:
        _ensure_deposit_account(db, prod.company_id)
        from app.services import cars_posting as cp
        from app.services.ledger import post_entry, Line
        post_entry(db, company_id=prod.company_id, entry_date=date.today(), source_type="cars_reservation",
                   source_id=row.id, lines=cp.reservation(row.amount), memo=f"عربون حجز — {row.customer_name}")
    _audit_car(db, user, "reserve", product_id, after={"customer": payload.customer_name, "amount": float(payload.amount or 0)})
    db.commit()
    return {"id": row.id, "status": detail.status}


@router.get("/reservations")
def reservations(status: str = "active", db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """الحجوزات النشطة — شاشة إلغاء الحجز ورد العربون بتختار منها."""
    stmt = select(CarReservation)
    if status:
        stmt = stmt.where(CarReservation.status == status)
    rows = db.scalars(stmt.order_by(CarReservation.id.desc()).limit(200)).all()
    out = []
    for r in rows:
        prod = db.get(Product, r.product_id)
        out.append({"id": r.id, "product_id": r.product_id, "car": prod.name if prod else None,
                    "customer_name": r.customer_name, "customer_phone": r.customer_phone,
                    "amount": float(r.amount or 0), "status": r.status,
                    "until_date": r.until_date.isoformat() if r.until_date else None})
    return {"reservations": out}


@router.post("/vehicles/{product_id}/release")
def release(product_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    prod = db.get(Product, product_id)
    for row in db.scalars(select(CarReservation).where(CarReservation.product_id == product_id,
                                                       CarReservation.status == "active")).all():
        row.status = "released"
        # العربون بيرجع: الالتزام بيتقفل والنقد بيخرج — قيد عكسي تلقائي
        if (row.amount or 0) > 0 and prod is not None:
            from app.services import cars_posting as cp
            from app.services.ledger import post_entry, Line
            post_entry(db, company_id=prod.company_id, entry_date=date.today(), source_type="cars_reservation_release",
                       source_id=row.id, lines=[cp.Line(cp.DEPOSITS, debit=row.amount, memo="رد العربون"),
                                                cp.Line(cp.CASH, credit=row.amount, memo="رد العربون")],
                       memo=f"رد عربون — {row.customer_name}")
    detail = _row(db, product_id)
    if detail is not None and detail.status in ("reserved", "available"):
        # إلغاء الحجز بيرجّع العربية معروضة للبيع، والأثر بيتسجل في سجل حركة العربيات
        detail.status = "ready"
    _audit_car(db, user, "release", product_id)
    db.commit()
    return {"status": detail.status if detail else "available"}




def _setting(db: Session, key: str, default: str = "") -> str:
    from app.models import AppSetting
    row = db.get(AppSetting, key)
    return row.value if row and row.value is not None else default

# ---------------------------------------------------------------- per-car expenses
class ExpenseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "other"
    amount: float
    spent_on: date | None = None
    note: str | None = None
    # capitalise into the car's cost (default) or keep it as a plain running expense
    capitalised: bool = True
    paid_from: str = "1000"   # 1000 cash, 1100 bank, 1110 card, 2000 supplier (on account)


@router.get("/vehicles/{product_id}/expenses")
def expenses(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.scalars(select(CarExpense).where(CarExpense.product_id == product_id)
                      .order_by(CarExpense.id.desc())).all()
    total = sum(float(r.amount) for r in rows)
    return {"total": total, "expenses": [
        {"id": r.id, "kind": r.kind, "amount": float(r.amount),
         "spent_on": r.spent_on.isoformat() if r.spent_on else None, "note": r.note} for r in rows]}


@router.post("/vehicles/{product_id}/expenses")
def add_expense(product_id: int, payload: ExpenseIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """مصروف على عربية. لو «مرسمل» (الافتراضي) بيتضاف على تكلفة العربية في المخزون،
    والقيد: مدين 1300 المخزون / دائن الحساب اللي دفع منه. مش مصروف في قائمة الأرباح."""
    from app.services import stock as _stock
    from app.services.ledger import Line, post_entry
    if payload.amount <= 0:
        raise HTTPException(400, "المبلغ لازم يكون أكبر من صفر")
    prod = db.get(Product, product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    row = CarExpense(product_id=product_id, kind=payload.kind or "other", amount=payload.amount,
                     spent_on=payload.spent_on or date.today(), note=payload.note,
                     capitalised=bool(payload.capitalised), paid_from=payload.paid_from or "1000")
    db.add(row)
    db.flush()
    if row.capitalised:
        variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == product_id)
                            .order_by(ProductVariant.id))
        if variant is None:
            raise HTTPException(400, "العربية ملهاش صنف/فاريانت في المخزون")
        try:
            _stock.add_cost_value(db, variant.id, row.amount)
        except ValueError:
            raise HTTPException(400, "مفيش كمية في المخزون ترسمل عليها — سجّل توريد العربية الأول")
        entry, _ = post_entry(db, company_id=prod.company_id, entry_date=row.spent_on or date.today(),
                              lines=[Line(account="1300", debit=row.amount),
                                     Line(account=row.paid_from, credit=row.amount)],
                              source_type="car_expense", source_id=row.id,
                              memo="تكلفة مرسملة على العربية " + prod.name,
                              user_id=getattr(user, "id", None))
        row.journal_id = entry.id
    else:
        # مصروف جاري على العربية (مش على تكلفتها): لازم يخرج من الخزينة ويتسجل في اليومية،
        # وإلا الشاشة بتعدّه والفاتورة والتقرير لأ — رقمين لنفس العربية.
        entry, _ = post_entry(db, company_id=prod.company_id, entry_date=row.spent_on or date.today(),
                              lines=[Line(account="6000", debit=row.amount),
                                     Line(account=row.paid_from, credit=row.amount)],
                              source_type="car_expense_running", source_id=row.id,
                              memo="مصروف جاري على العربية " + prod.name,
                              user_id=getattr(user, "id", None))
        row.journal_id = entry.id
    _audit_car(db, user, "expense", product_id, after={"amount": float(row.amount), "kind": row.kind})
    db.commit()
    return {"id": row.id, "capitalised": row.capitalised}


@router.delete("/expenses/{expense_id}")
def del_expense(expense_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """حذف مصروف قبل بيع العربية: القيد بيتعكس والقيمة بتتشال من تكلفة المخزون."""
    from app.services import stock as _stock
    from app.services.ledger import Line, post_entry
    row = db.get(CarExpense, expense_id)
    if row is None:
        raise HTTPException(404, "المصروف مش موجود")
    prod = db.get(Product, row.product_id)
    variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == row.product_id)
                        .order_by(ProductVariant.id)) if prod else None
    sold_qty = 0
    if variant is not None:
        sold_qty = db.scalar(select(func.coalesce(func.sum(SalesInvoiceLine.qty), 0))
                             .where(SalesInvoiceLine.variant_id == variant.id)) or 0
    if float(sold_qty) > 0:
        raise HTTPException(400, "العربية اتباعت — مصاريفها المرسملة مش بتتشال بعد البيع")
    if not row.capitalised and row.journal_id:
        from app.services.ledger import reverse_entry
        entry = db.get(JournalEntry, row.journal_id)
        if entry is not None:
            reverse_entry(db, entry, entry_date=date.today(), user_id=getattr(user, "id", None),
                          memo="عكس مصروف جاري على العربية " + prod.name)
    if row.capitalised and variant is not None:
        _stock.add_cost_value(db, variant.id, -float(row.amount))
        post_entry(db, company_id=prod.company_id, entry_date=date.today(),
                   lines=[Line(account=row.paid_from, debit=row.amount),
                          Line(account="1300", credit=row.amount)],
                   source_type="car_expense_reversal", source_id=row.id,
                   memo="عكس تكلفة مرسملة على العربية " + prod.name,
                   user_id=getattr(user, "id", None))
    db.delete(row)
    _audit_car(db, user, "expense_cancel", row.product_id, before={"amount": float(row.amount), "kind": row.kind})
    db.commit()
    return {"deleted": expense_id}


# ---------------------------------------------------------------- documents / licence
class DocIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "licence"
    number: str | None = None
    issued_on: date | None = None
    expires_on: date | None = None
    note: str | None = None


@router.post("/vehicles/{product_id}/documents")
def add_document(product_id: int, payload: DocIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    row = CarDocument(product_id=product_id, **payload.model_dump())
    db.add(row)
    _audit_car(db, user, "document", product_id, after={"kind": row.kind, "expires_on": str(row.expires_on or "")})
    db.commit()
    return {"id": row.id}


@router.delete("/documents/{doc_id}")
def del_document(doc_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    row = db.get(CarDocument, doc_id)
    if row is None:
        raise HTTPException(404, "المستند مش موجود")
    db.delete(row)
    _audit_car(db, user, "document_cancel", row.product_id, before={"kind": row.kind})
    db.commit()
    return {"deleted": doc_id}


# ---------------------------------------------------------------- trade-in
class TradeInIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tradein_product_id: int
    sold_product_id: int | None = None
    sale_invoice_id: int | None = None
    customer_name: str | None = None
    amount: float = 0
    note: str | None = None


@router.post("/tradeins")
def add_tradein(payload: TradeInIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """A car taken in part payment: the record says which sale, which car and for how much."""
    if db.get(Product, payload.tradein_product_id) is None:
        raise HTTPException(404, "عربية الاستبدال مش موجودة")
    row = CarTradeIn(**payload.model_dump())
    db.add(row)
    db.commit()
    return {"id": row.id, "amount": float(row.amount)}


@router.get("/tradeins")
def tradeins(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.scalars(select(CarTradeIn).order_by(CarTradeIn.id.desc())).all()
    return {"tradeins": [{"id": r.id, "tradein_product_id": r.tradein_product_id,
                          "sold_product_id": r.sold_product_id, "sale_invoice_id": r.sale_invoice_id,
                          "customer_name": r.customer_name, "amount": float(r.amount),
                          "note": r.note} for r in rows]}


# ---------------------------------------------------------------- vehicle stocktake
# الحالات اللي العربية فيها خرجت من المعرض: مش بتتحسب في الجرد ولا الناقص ولا العجز
STOCKTAKE_OUT = {"sold", "delivered"}
class ScanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str


def _display_name(prod, detail) -> str:
    """اسم العربية للعرض: لو الاسم فيه السنة مكررة في آخره بنشيل التكرار."""
    import re as _re
    name = (prod.name or "").strip()
    year = getattr(detail, "model_year", None)
    if year:
        name = _re.sub(r"\b((?:19|20)\d{2})\s+\1$", r"\1", name).strip()
    return name


def _car_rows(db: Session):
    stmt = (select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)
            .order_by(Product.name))
    return db.execute(stmt).all()


@router.post("/stocktake/open")
def open_stocktake(note: str | None = None, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    row = CarStocktake(note=note, company_id=company_of(db))
    db.add(row)
    _audit_car(db, user, "stocktake_open", stocktake_id=row.id, after={"note": note})
    db.commit()
    live = [1 for d, _p in _car_rows(db) if (d.status or "").strip() not in STOCKTAKE_OUT]
    return {"id": row.id, "cars": len(live)}


def _car_cost(db: Session, pid: int) -> float:
    """التكلفة الحقيقية للعربية من نفس مسار ملف العربية (شراء + جمارك + شحن + إصلاح)."""
    cost = 0.0
    try:
        detail_row = _row(db, pid)
        prod_row = db.get(Product, pid)
        if detail_row is not None and prod_row is not None:
            cost = float(_cost_view(db, detail_row, prod_row)["real_cost"] or 0)
            if cost <= 0:
                cost = float(getattr(detail_row, "purchase_price", 0) or 0)
                if cost <= 0:
                    from app.models import VariantCost
                    variant = _first_variant(db, pid)
                    if variant is not None:
                        pool = db.scalar(select(VariantCost).where(VariantCost.variant_id == variant.id))
                        qty = float(getattr(pool, "costed_qty", 0) or 0)
                        val = float(getattr(pool, "costed_value", 0) or 0)
                        cost = (val / qty) if qty > 0 else 0.0
    except Exception:
        import logging
        logging.getLogger("mam.cars").warning("stocktake cost lookup failed for %s", pid, exc_info=True)
        cost = 0.0
    return round(cost, 2)


def _stocktake_payload(db: Session, st: CarStocktake):
    counted = {l.product_id: l.by_code for l in
               db.scalars(select(CarStocktakeLine).where(CarStocktakeLine.stocktake_id == st.id)).all()}
    cars, missing, pending = [], [], []
    for detail, prod in _car_rows(db):
        status = (detail.status or "").strip()
        # المباعة والمتسلمة خرجت من المعرض خلاص: مش في الدفتر ومش ناقصة ومش عجز
        if status in STOCKTAKE_OUT:
            continue
        row = {"product_id": prod.id, "name": prod.name, "display_name": _display_name(prod, detail),
               "code": prod.code,
               "chassis_no": detail.chassis_no, "plate_no": detail.plate_no,
               "status": status, "status_label": _status_label(status),
               "counted": prod.id in counted, "by_code": counted.get(prod.id),
               "cost": _car_cost(db, prod.id)}
        cars.append(row)
        # العربية اللي ما اتجردتش لسه مش «ناقصة» — دي «لسه ما اتجردتش».
        # الناقص الحقيقي بيظهر بعد إقفال الجرد بس.
        if prod.id not in counted and status not in ("service", "inspection"):
            pending.append(row)
    # العجز بيتحسب بعد الإقفال بس — قبل كده مفيش عجز، فيه عربيات لسه ما اتجردتش
    closed = st.closed_at is not None
    if closed:
        missing = list(pending)
    shortage = []
    for row in (missing if closed else []):
        pid = row["product_id"]
        # التكلفة الحقيقية من نفس مسار ملف العربية (شراء + جمارك + شحن + إصلاح)
        cost = 0.0
        try:
            detail_row = _row(db, pid)
            prod_row = db.get(Product, pid)
            if detail_row is not None and prod_row is not None:
                cost = float(_cost_view(db, detail_row, prod_row)["real_cost"] or 0)
                if cost <= 0:
                    # عربية اتسجلت من غير فاتورة ولا سعر شراء: بناخد تكلفتها من المخزن
                    cost = float(getattr(detail_row, "purchase_price", 0) or 0)
                    if cost <= 0:
                        from app.models import VariantCost
                        variant = _first_variant(db, pid)
                        if variant is not None:
                            pool = db.scalar(select(VariantCost).where(VariantCost.variant_id == variant.id))
                            qty = float(getattr(pool, "costed_qty", 0) or 0)
                            val = float(getattr(pool, "costed_value", 0) or 0)
                            cost = (val / qty) if qty > 0 else 0.0
        except Exception:  # تكلفة عربية واحدة مش هتوقف الجرد
            import logging
            logging.getLogger("mam.cars").warning("stocktake cost lookup failed for %s", pid, exc_info=True)
            cost = 0.0
        shortage.append({**row, "cost": round(cost, 2)})
    extras = db.scalars(select(CarStocktakeExtra).where(CarStocktakeExtra.stocktake_id == st.id)).all()
    return {"id": st.id, "note": st.note,
            "extras": [{"id": e.id, "code": e.code, "note": e.note} for e in extras],
            "extras_count": len(extras),
            "opened_at": st.created_at.isoformat() if st.created_at else None,
            "closed_at": st.closed_at.isoformat() if st.closed_at else None,
            "closed_by_name": st.closed_by_name, "shortage_value": float(st.shortage_value or 0),
            "total": len(cars), "counted": sum(1 for row in cars if row["counted"]),
            "pending_count": len(pending), "pending": pending,
            "missing_count": len(missing), "missing": missing, "cars": cars,
            "shortage": shortage, "shortage_total": round(sum(x["cost"] for x in shortage), 2)}


@router.get("/stocktake/current")
def current_stocktake(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """الجرد المفتوح الحالي (لو فيه) عشان الشاشة ترجع لنفس القصة بدل ما تفتح واحدة جديدة."""
    st = db.scalar(select(CarStocktake).where(CarStocktake.closed_at.is_(None)).order_by(CarStocktake.id.desc()))
    if st is not None:
        return {"open": True, **_stocktake_payload(db, st)}
    # مفيش جرد مفتوح: بنرجّع آخر جرد مقفول بملخصه عشان الشاشة تفضل واردة الفرق اللي اتسجل
    last = db.scalar(select(CarStocktake).order_by(CarStocktake.id.desc()))
    if last is None:
        return {"open": False}
    return {"open": False, **_stocktake_payload(db, last)}


class ExtraIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    note: str | None = None


@router.post("/stocktake/{stocktake_id}/extra")
def add_stocktake_extra(stocktake_id: int, payload: ExtraIn, db: Session = Depends(get_db),
                        user: User = Depends(VIEW)):
    """عربية موجودة في المعرض ومش في الدفاتر: بتتسجل «زيادة» بالكود، مش بتتسجل عربية جديدة
    تلقائياً ومش بتتجاهل — تفضل في الجرد لحد ما تتراجع."""
    st = db.get(CarStocktake, stocktake_id)
    if st is None:
        raise HTTPException(404, "الجرد مش موجود")
    if st.closed_at is not None:
        raise HTTPException(400, "الجرد اتقفل")
    code = (payload.code or "").strip()
    if not code:
        raise HTTPException(400, "اكتب كود أو لوحة العربية")
    exists = db.scalar(select(CarStocktakeExtra).where(CarStocktakeExtra.stocktake_id == st.id,
                                                       func.lower(CarStocktakeExtra.code) == code.lower()))
    if exists is None:
        db.add(CarStocktakeExtra(stocktake_id=st.id, code=code, note=payload.note))
        db.commit()
    return {"id": st.id, "code": code, "already": exists is not None}


@router.get("/stocktake/{stocktake_id}")
def get_stocktake(stocktake_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    st = db.get(CarStocktake, stocktake_id)
    if st is None:
        raise HTTPException(404, "الجرد مش موجود")
    return _stocktake_payload(db, st)


def _norm_code(value: object) -> str:
    """تطبيع كود المسح: مسافات وشرطات وشرطة سفلية تتشال، والحروف تتوحد lowercase."""
    txt = str(value or "").strip().lower()
    for ch in (" ", "\t", "-", "_", "/", ".", ":", "\u00a0", "\u200f", "\u200e"):
        txt = txt.replace(ch, "")
    return txt


@router.post("/stocktake/{stocktake_id}/scan")
def scan_stocktake(stocktake_id: int, payload: ScanIn, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Scanning a plate or a chassis number marks that car counted — no confirmation, no extra click."""
    st = db.get(CarStocktake, stocktake_id)
    if st is None:
        raise HTTPException(404, "الجرد مش موجود")
    code = (payload.code or "").strip()
    if not code:
        raise HTTPException(400, "امسح اللوحة أو الشاسيه")
    hit, hit_status = None, None
    # المطابقة متسامحة: الشاسيه بيتكتب/بيتقرا بمسافات وشرطات وحالة حروف مختلفة،
    # والمسح اليدوي لازم يشتغل زي الكاميرا بالظبط (كان الشرط مطابقة حرفية، فأي مسافة كانت بتفشل).
    want = _norm_code(code)
    loose = None
    for detail, prod in _car_rows(db):
        keys = [_norm_code(x) for x in (detail.chassis_no, detail.plate_no, prod.code) if x]
        if want and want in keys:
            hit, hit_status = prod.id, (detail.status or "")
            break
        # احتياطي: كود طويل (٦ حروف/أرقام على الأقل) موجود جوه الشاسيه أو اللوحة
        if loose is None and len(want) >= 6 and any(want in k or k in want for k in keys if k):
            loose = (prod.id, (detail.status or ""))
    if hit is None and loose is not None:
        hit, hit_status = loose
    if hit is None:
        return {"found": False, "code": code}
    # المباعة مش في المعرض، فمسحها مش بيحسبها موجودة
    if hit_status in ("sold", "delivered"):
        return {"found": False, "code": code, "sold": True,
                "message": "العربية دي متباعة — مش بتتحسب في الجرد"}
    exists = db.scalar(select(CarStocktakeLine).where(CarStocktakeLine.stocktake_id == st.id,
                                                     CarStocktakeLine.product_id == hit))
    if exists is None:
        db.add(CarStocktakeLine(stocktake_id=st.id, product_id=hit, by_code=code))
        db.commit()
    return {"found": True, "product_id": hit, "already": exists is not None}


class CloseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: bool = False
    note: str | None = None


@router.post("/stocktake/{stocktake_id}/close")
def close_stocktake(stocktake_id: int, payload: CloseIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """إغلاق الجرد: تأكيد صريح، مرة واحدة بس، والعجز على العربيات المتاحة فقط."""
    st = db.get(CarStocktake, stocktake_id)
    if st is None:
        raise HTTPException(404, "الجرد مش موجود")
    if st.closed_at is not None:
        raise HTTPException(400, "الجرد ده اتقفل قبل كده — مش بيتقفل مرتين")
    if not payload.confirm:
        raise HTTPException(422, "لازم تأكيد الإغلاق بعد ما تشوف المعاينة")
    preview = _stocktake_payload(db, st)
    shortage, total = preview["shortage"], preview["shortage_total"]
    st.closed_at = date.today()
    st.closed_by_id = getattr(user, "id", None)
    st.closed_by_name = getattr(user, "full_name", None) or getattr(user, "username", None)
    st.shortage_value = total
    if payload.note:
        st.note = ((st.note or "") + " · " + payload.note).strip(" ·")[:300]
    if total > 0:
        from app.services import cars_posting as cp
        from app.services.ledger import post_entry, Line
        lines = []
        for row in shortage:
            if row["cost"] <= 0:
                continue
            lines.append(cp.Line("6300", debit=row["cost"], memo=f"عجز جرد — {row['name']}"))
            lines.append(cp.Line(cp.INVENTORY, credit=row["cost"], memo=f"عجز جرد — {row['name']}"))
        if lines:
            company_id = db.get(Product, shortage[0]["product_id"]).company_id
            post_entry(db, company_id=company_id, entry_date=date.today(), source_type="cars_stocktake",
                       source_id=st.id, lines=lines, memo="فرق جرد العربيات",
                       user_id=getattr(user, "id", None))
    _audit_car(db, user, "stocktake_close", stocktake_id=stocktake_id, after={"shortage_value": float(st.shortage_value or 0), "closed_by": st.closed_by_name})
    db.commit()
    return _stocktake_payload(db, st)


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("interest_mode")
    @classmethod
    def _mode_known(cls, v: str) -> str:
        # أي قيمة غير معروفة كانت بتحسب فايدة صفر في السكوت — بنرفضها بدل ما تخبّي الغلط
        if (v or "none").lower() not in ("none", "pct", "flat"):
            raise ValueError("طريقة الفايدة لازم تكون none أو pct أو flat")
        return (v or "none").lower()

    @field_validator("interest_basis")
    @classmethod
    def _basis_known(cls, v: str) -> str:
        if (v or "total").lower() not in ("total", "yearly"):
            raise ValueError("أساس الفايدة لازم يكون total أو yearly")
        return (v or "total").lower()
    customer_name: str
    customer_phone: str | None = None
    total: float
    down_payment: float = 0
    months: int = 0                      # 0 = الأقساط جاية من الشيكات بس
    starts_on: date | None = None
    note: str | None = None
    cheques: list[dict] = []             # [{no, bank, due_on, amount}]
    # فايدة التقسيط: نسبة أو مبلغ ثابت، على الباقي كله أو سنوي
    interest_mode: str = "none"          # none | pct | flat
    interest_value: float = 0
    interest_basis: str = "total"        # total | yearly


class ContractIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_name: str
    customer_phone: str | None = None
    sale_price: float
    deposit: float = 0
    tradein_product_id: int | None = None  # لو عربية العميل مسجلة عندنا كصنف
    tradein_value: float = 0          # قيمة الاتفاق
    tradein_fair: float | None = None  # القيمة العادلة (الافتراضي = قيمة الاتفاق)
    down_payment: float = 0
    months: int = 0
    interest: float = 0
    commission: float = 0
    commission_to: str | None = None
    contract_date: date | None = None
    note: str | None = None


@router.post("/vehicles/{product_id}/contract")
def make_contract(product_id: int, payload: ContractIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """عقد بيع واحد: عربون + مقدم + تقسيط + استبدال + عمولة، وكل قيوده بتترحّل لوحدها.

    القيد الأساسي + التكلفة + العمولة، وبعدها خطة الأقساط. لو أي خطوة فشلت، مفيش حاجة بتتحفظ.
    """
    from app.models import Company, JournalEntry, JournalLine
    from app.services import cars_posting as cp
    from app.services.ledger import post_entry, seed_ledger

    prod = db.get(Product, product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    company = db.get(Company, prod.company_id)
    seed_ledger(db, company)
    detail = _row(db, product_id)
    if detail is None:
        raise HTTPException(400, "العربية مفيهاش بيانات عربية")
    if detail.status == "sold":
        raise HTTPException(400, "العربية متباعة بالفعل")
    _sale_guard(db, detail)
    if payload.sale_price <= 0:
        raise HTTPException(400, "اكتب سعر البيع")
    fair = payload.tradein_value if payload.tradein_fair is None else payload.tradein_fair
    financed = round(payload.sale_price - payload.deposit - payload.tradein_value - payload.down_payment, 2)
    if financed < 0:
        raise HTTPException(400, "العربون والمقدم والاستبدال أكبر من سعر البيع")
    day = payload.contract_date or date.today()

    # تكلفة العربية من نفس مصدر البيع الكاش بالظبط (ملف العربية): فاتورة التوريد، أو سعر
    # الشراء المكتوب، أو قيمة الاستبدال — زائد المصاريف المرسملة. الرقمين ما يختلفوش أبدًا.
    total_cost = float(_cost_view(db, detail, prod)["real_cost"])

    plan = CarInstallmentPlan(created_by_id=user.id, product_id=product_id, customer_name=payload.customer_name.strip(),
                              customer_phone=payload.customer_phone, total=payload.sale_price,
                              down_payment=payload.down_payment, months=max(payload.months, 0),
                              starts_on=day, note=payload.note,
                              interest_amount=payload.interest, financed_total=financed,
                              total_payable=financed + payload.interest)
    db.add(plan)
    db.flush()

    # جدول الأقساط: الباقي + الفوايد موزعين بالتساوي على الشهور
    if plan.months > 0 and (financed + payload.interest) > 0:
        from datetime import timedelta
        per = round((financed + payload.interest) / plan.months, 2)
        for i in range(plan.months):
            due = day + timedelta(days=30 * (i + 1))
            amount = per if i < plan.months - 1 else round(financed + payload.interest - per * (plan.months - 1), 2)
            share_i = round(payload.interest / plan.months, 2)
            db.add(CarInstallmentPart(plan_id=plan.id, due_on=due, amount=amount, kind="installment",
                                      principal=round(amount - share_i, 2), interest=share_i))
        db.flush()

    e1, _ = post_entry(db, company_id=prod.company_id, entry_date=day, source_type="cars_contract",
                       source_id=plan.id, memo=f"عقد بيع — {plan.customer_name}",
                       lines=cp.contract(sale_price=payload.sale_price, deposit=payload.deposit,
                                         tradein_agreed=payload.tradein_value, tradein_fair=fair,
                                         down_payment=payload.down_payment, financed_principal=financed,
                                         interest=payload.interest),
                       user_id=getattr(user, "id", None))
    plan.journal_id = e1.id      # التحصيل بيقفل نفس الحساب اللي القيد ده فتحه (1210)
    e2, _ = post_entry(db, company_id=prod.company_id, entry_date=day, source_type="cars_contract_cost",
                       source_id=plan.id, memo=f"تكلفة العربية — {prod.name}",
                       lines=cp.cost_of_sold(total_cost), user_id=getattr(user, "id", None))
    numbers = [e1.number, e2.number]
    # صرف العربية من المخزن: الكاش بيصرف من فاتورة البيع، والتقسيط كان بيعمل القيود بس —
    # فالمخزون بيفضل فيه عربية زيادة لكل بيع تقسيط. بنصرف هنا بنفس مسار البيع.
    from app.services.stock import apply_move
    _v = _first_variant(db, product_id)
    _wh = _default_warehouse(db, prod.company_id)
    if _v is not None and _wh is not None:
        try:
            apply_move(db, _wh, _v, "sale", -1, user, f"عقد بيع — {plan.customer_name}")
        except HTTPException:
            raise HTTPException(400, "مفيش كمية في المخزون للعربية دي — سجّل توريدها الأول قبل البيع بالتقسيط")
    if payload.commission > 0:
        e3, _ = post_entry(db, company_id=prod.company_id, entry_date=day, source_type="cars_contract_commission",
                           source_id=plan.id, memo=f"عمولة سمسار — {plan.customer_name}",
                           lines=cp.commission(payload.commission), user_id=getattr(user, "id", None))
        numbers.append(e3.number)
        detail.commission_amount = payload.commission
        detail.commission_to = payload.commission_to
    detail.status = "sold"
    for res in db.scalars(select(CarReservation).where(CarReservation.product_id == product_id,
                                                       CarReservation.status == "active")).all():
        res.status = "done"
    if payload.tradein_value > 0 and payload.tradein_product_id:
        db.add(CarTradeIn(sold_product_id=product_id, tradein_product_id=payload.tradein_product_id,
                          amount=payload.tradein_value, customer_name=plan.customer_name))
    _audit_car(db, user, "contract", product_id, after={"plan_id": plan.id, "sale_price": payload.sale_price, "customer": payload.customer_name})
    db.commit()
    return {"plan_id": plan.id, "entries": numbers, "financed": financed,
            "profit": round(payload.sale_price - total_cost - payload.commission - max(payload.tradein_value - fair, 0), 2)}


class InterestIn(BaseModel):
    year: int
    month: int
    confirm: bool = False


@router.post("/interest/recognise")
def recognise_interest(payload: InterestIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """تثبيت فوايد الشهر: كل قسط لسه ما اتحصلش واستحقاقه في الشهر ده، فايدته بتتنقل من
    1215 (فوايد غير مكتسبة) لإيراد 4300. المعاينة الأول من غير confirm، والقيد ما بيترحّلش مرتين."""
    import calendar
    from datetime import date as _date
    from app.models import JournalEntry
    from app.services import cars_posting as cp
    from app.services.ledger import post_entry, Line
    if not (1 <= payload.month <= 12):
        raise HTTPException(400, "الشهر غلط")
    last = calendar.monthrange(payload.year, payload.month)[1]
    first_day, last_day = _date(payload.year, payload.month, 1), _date(payload.year, payload.month, last)
    parts = db.scalars(select(CarInstallmentPart).where(
        CarInstallmentPart.paid_on.is_(None),
        CarInstallmentPart.due_on >= first_day,
        CarInstallmentPart.due_on <= last_day)).all()
    by_plan: dict[int, list] = {}
    for part in parts:
        if float(part.interest or 0) > 0:
            by_plan.setdefault(part.plan_id, []).append(part)
    rows, total, posted = [], 0.0, []
    for plan_id, items in by_plan.items():
        plan = db.get(CarInstallmentPlan, plan_id)
        if plan is None:
            continue
        amount = round(sum(float(p.interest or 0) for p in items), 2)
        already = db.scalar(select(func.count(JournalEntry.id)).where(
            JournalEntry.source_type == "cars_interest", JournalEntry.source_id == plan_id,
            JournalEntry.entry_date >= first_day, JournalEntry.entry_date <= last_day)) or 0
        rows.append({"plan_id": plan_id, "customer_name": plan.customer_name, "amount": amount,
                     "parts": len(items), "already": bool(already)})
        if already:
            continue
        total = round(total + amount, 2)
        if payload.confirm and amount > 0:
            prod = db.get(Product, plan.product_id)
            entry, _ = post_entry(db, company_id=prod.company_id, entry_date=last_day,
                                  source_type="cars_interest", source_id=plan_id,
                                  memo=f"تثبيت فوايد {payload.month}/{payload.year} — {plan.customer_name}",
                                  lines=[Line(cp.UNEARNED_INTEREST, debit=amount, memo="فوايد الشهر"),
                                         Line(cp.INTEREST, credit=amount, memo="إيراد فوايد تقسيط")],
                                  user_id=getattr(user, "id", None))
            posted.append(entry.number)
    if payload.confirm:
        _audit_car(db, user, "interest_recognised", after={"year": payload.year, "month": payload.month, "entries": posted})
        db.commit()
    return {"year": payload.year, "month": payload.month, "confirmed": payload.confirm,
            "rows": rows, "total": total, "entries": posted}


@router.get("/contracts/{plan_id}")
def contract_doc(plan_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """بيانات العقد للطباعة: العربية + العميل + الأرقام + سطور القيود اللي اترحلت."""
    from app.models import JournalEntry, JournalLine
    plan = db.get(CarInstallmentPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "العقد مش موجود")
    prod = db.get(Product, plan.product_id)
    detail = _row(db, plan.product_id)
    entries = db.scalars(select(JournalEntry).where(JournalEntry.source_type.in_(
        ["cars_contract", "cars_contract_cost", "cars_contract_commission"]),
        JournalEntry.source_id == plan.id)).all()
    lines = []
    for e in entries:
        for l in db.scalars(select(JournalLine).where(JournalLine.entry_id == e.id)).all():
            from app.models import Account
            acc = db.get(Account, l.account_id)
            lines.append({"entry": e.number, "code": acc.code if acc else "", "name": acc.name_ar if acc else "",
                          "debit": float(l.debit), "credit": float(l.credit), "memo": l.memo})
    parts = db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == plan.id)
                       .order_by(CarInstallmentPart.due_on)).all()
    dep = trade = 0.0
    for e in entries:
        if e.source_type != "cars_contract":
            continue
        for l in db.scalars(select(JournalLine).where(JournalLine.entry_id == e.id)).all():
            a = db.get(Account, l.account_id)
            if a is None:
                continue
            if a.code == "2200":
                dep = float(l.debit)
            if a.code == "1320":
                trade = float(l.debit)
    return {"plan": {"id": plan.id, "customer_name": plan.customer_name, "customer_phone": plan.customer_phone,
                     "sale_price": float(plan.total), "down_payment": float(plan.down_payment),
                     "months": plan.months, "interest": float(plan.interest_amount or 0),
                     "financed": float(plan.financed_total or 0), "date": plan.starts_on.isoformat() if plan.starts_on else None,
                     "deposit": dep, "tradein": trade},
            "car": {"name": prod.name if prod else "", "code": prod.code if prod else "",
                    "chassis_no": detail.chassis_no if detail else None, "engine_no": detail.engine_no if detail else None,
                    "plate_no": detail.plate_no if detail else None, "model_year": detail.model_year if detail else None},
            "lines": lines,
            "parts": [{"due_on": p.due_on.isoformat(), "amount": float(p.amount)} for p in parts]}


@router.get("/vehicles/{product_id}/installments")
def get_plan(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    plan = db.scalar(select(CarInstallmentPlan).where(CarInstallmentPlan.product_id == product_id)
                     .order_by(CarInstallmentPlan.id.desc()))
    if plan is None:
        return {"plan": None}
    parts = db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == plan.id)
                       .order_by(CarInstallmentPart.due_on)).all()
    return {"plan": {"id": plan.id, "product_id": plan.product_id, "customer_name": plan.customer_name, "customer_phone": plan.customer_phone,
                     "total": float(plan.total), "down_payment": float(plan.down_payment),
                     "months": plan.months, "starts_on": plan.starts_on.isoformat() if plan.starts_on else None,
                     "note": plan.note, "interest_mode": plan.interest_mode,
                     "interest_value": float(plan.interest_value or 0), "interest_basis": plan.interest_basis,
                     "interest_amount": float(plan.interest_amount or 0),
                     "financed_total": float(plan.financed_total or 0),
                     "total_payable": float(plan.total_payable or 0)},
            "parts": [{"id": p.id, "due_on": p.due_on.isoformat(), "amount": float(p.amount), "kind": p.kind,
                       "principal": float(p.principal or 0), "interest": float(p.interest or 0),
                       "cheque_no": p.cheque_no, "bank": p.bank,
                       "paid_on": p.paid_on.isoformat() if p.paid_on else None} for p in parts],
            "remaining": sum(float(p.amount) for p in parts if p.paid_on is None)}


@router.post("/vehicles/{product_id}/installments")
def make_plan(product_id: int, payload: PlanIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """خطة تقسيط: مقدم + أقساط شهرية + شيكات مؤجلة. الباقي بعد المقدم بيتوزع على الشهور."""
    from app.models import Company
    from app.services.ledger import seed_ledger
    _prod = db.get(Product, product_id)
    if _prod is not None:
        seed_ledger(db, db.get(Company, _prod.company_id))   # حساب 4300 لازم يكون موجود قبل قيد الفوايد
    if payload.total <= 0:
        raise HTTPException(400, "اكتب إجمالي البيع")
    if payload.down_payment < 0 or payload.down_payment >= payload.total:
        raise HTTPException(400, "المقدم لازم يكون أقل من الإجمالي")
    rest = round(payload.total - payload.down_payment, 2)
    # ---- الفايدة (اختياري)
    mode = (payload.interest_mode or "none").lower()
    value = float(payload.interest_value or 0)
    years = max(1.0, float(payload.months or 12) / 12.0)
    if mode == "pct":
        rate = value / 100.0
        interest = round(rest * rate * (years if payload.interest_basis == "yearly" else 1), 2)
    elif mode == "flat":
        interest = round(value, 2)
    else:
        interest = 0.0
    if interest < 0:
        raise HTTPException(400, "الفايدة مش بالسالب")
    total_payable = round(rest + interest, 2)
    cheques = [c for c in (payload.cheques or []) if float(c.get("amount") or 0) > 0]
    cheque_total = round(sum(float(c.get("amount") or 0) for c in cheques), 2)
    if cheque_total > rest:
        raise HTTPException(400, "مجموع الشيكات أكبر من الباقي")
    plan = CarInstallmentPlan(created_by_id=user.id, product_id=product_id, customer_name=payload.customer_name.strip(),
                              customer_phone=(payload.customer_phone or "").strip() or None,
                              total=payload.total, down_payment=payload.down_payment,
                              months=int(payload.months or 0),
                              starts_on=payload.starts_on or date.today(), note=payload.note,
                              interest_mode=mode, interest_value=value,
                              interest_basis=payload.interest_basis or "total",
                              interest_amount=interest, financed_total=rest,
                              total_payable=total_payable)
    db.add(plan)
    db.flush()
    # الشيكات الأول (بتواريخها)، والباقي أقساط شهرية متساوية
    for c in cheques:
        due = c.get("due_on")
        db.add(CarInstallmentPart(plan_id=plan.id, due_on=date.fromisoformat(due) if due else (payload.starts_on or date.today()),
                                  amount=float(c.get("amount") or 0), kind="cheque",
                                  cheque_no=(c.get("no") or None), bank=(c.get("bank") or None)))
    monthly_rest = round(rest - cheque_total, 2)
    months = int(payload.months or 0)
    if monthly_rest > 0 and months > 0:
        each = round(monthly_rest / months, 2)
        start = payload.starts_on or date.today()
        for i in range(months):
            amount = each if i < months - 1 else round(monthly_rest - each * (months - 1), 2)
            y = start.year + (start.month - 1 + i + 1) // 12
            m = (start.month - 1 + i + 1) % 12 + 1
            db.add(CarInstallmentPart(plan_id=plan.id, due_on=date(y, m, min(start.day, 28)),
                                      amount=amount, kind="installment"))
    elif monthly_rest > 0:
        db.add(CarInstallmentPart(plan_id=plan.id, due_on=payload.starts_on or date.today(),
                                  amount=monthly_rest, kind="installment"))
    # توزيع الفايدة على الأجزاء بنسبة مبلغ كل جزء
    db.flush()
    parts = db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == plan.id)).all()
    base = sum(float(p.amount) for p in parts) or 1.0
    acc = 0.0
    for i, p in enumerate(parts):
        share = round(interest * float(p.amount) / base, 2) if interest else 0.0
        if i == len(parts) - 1 and interest:
            share = round(interest - acc, 2)   # آخر جزء ياخد الباقي عشان المجموع يطابق بالظبط
        acc += share
        p.principal = float(p.amount)
        p.interest = share
        p.amount = round(float(p.amount) + share, 2)
    # الترحيل: الفاتورة (لو العربية اتباعت) حصّلت الثمن كله كاش، والخطة هي اللي بتحصّل الباقي.
    # فبننقل المبلغ الممول من الخزينة لحساب الأقساط، والفايدة تتسجل «غير مكتسبة» لحد ما تتقبض
    # مع كل قسط — من غير ما نكرر الإيراد ولا نعدّ الفلوس مرتين.
    prod = db.get(Product, product_id)
    sale = _sale_view(db, product_id)
    if prod is not None and sale is not None:
        from app.services.ledger import Line, post_entry, seed_ledger
        from app.models import Company
        seed_ledger(db, db.get(Company, prod.company_id))
        _ensure_account(db, prod.company_id, "1215", "فوايد غير مكتسبة", "Unearned interest", "liability")
        # المديونية بتتسجل على حساب العميل نفسه (1200) باسمه، عشان تبان في كشف حسابه
        # وفي أعمار الديون، من غير أي تغيير في شاشة البيع.
        cust = _customer_for(db, prod.company_id, payload.customer_name, payload.customer_phone, None)
        entry, _ = post_entry(db, company_id=prod.company_id, entry_date=date.today(),
                              lines=[Line("1200", debit=round(rest + interest, 2),
                                          memo="أقساط مستحقة (أصل + فوايد)",
                                          customer_id=(cust.id if cust is not None else None)),
                                     Line("1000", credit=rest, memo="باقي الثمن اتحول لأقساط"),
                                     Line("1215", credit=interest, memo="فوايد غير مكتسبة")],
                              source_type="car_installment_plan", source_id=plan.id,
                              memo="تقسيط " + prod.name, user_id=getattr(user, "id", None))
        plan.journal_id = entry.id
    # العقد بيعرف خطة الأقساط بتاعته عشان تطلع مطبوعة على نفس الورقة
    contract = db.scalar(select(CarSaleContract).where(CarSaleContract.product_id == product_id)
                         .order_by(CarSaleContract.id.desc()))
    if contract is not None:
        contract.plan_id = plan.id
        contract.months = plan.months
        contract.interest_amount = plan.interest_amount
        contract.total_payable = plan.total_payable
        contract.deposit = plan.down_payment
    db.commit()
    return {"id": plan.id, "parts": len(parts), "interest": interest, "total_payable": total_payable}


@router.delete("/vehicles/{product_id}/installments/{plan_id}")
def del_plan(product_id: int, plan_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """حذف خطة تقسيط متدفعش منها حاجة: قيد الفوايد بيتعكس والأقساط بتتشال."""
    from app.models import JournalEntry
    from app.services.ledger import reverse_entry
    plan = db.get(CarInstallmentPlan, plan_id)
    if plan is None or plan.product_id != product_id:
        raise HTTPException(404, "الخطة مش موجودة")
    parts = db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == plan.id)).all()
    if any(p.paid_on for p in parts):
        raise HTTPException(400, "فيه أقساط متدفعة — الخطة مش بتتحذف")
    if plan.journal_id:
        entry = db.get(JournalEntry, plan.journal_id)
        if entry is not None:
            reverse_entry(db, entry, entry_date=date.today(),
                          user_id=getattr(user, "id", None), memo="عكس تقسيط " + plan.customer_name)
            # الخطة اتشالت، ورقمها ممكن يتستخدم تاني لخطة جديدة: نفصل القيد القديم عشان
            # القيد الجديد مايتلخبطش معاه (منع التكرار بيعتمد على نوع المصدر ورقمه).
            entry.source_type = "car_installment_interest_void"
            entry.source_id = -abs(entry.source_id or plan.id)
    for p in parts:
        db.delete(p)
    db.delete(plan)
    db.commit()
    return {"deleted": plan_id}


def _plan_receivable_account(db: Session, plan: CarInstallmentPlan) -> str:
    """الحساب اللي الخطة فتحت عليه المديونية: 1200 لو خطة الشاشة، 1210 لو عقد بيع.

    الخطة اللي جاية من العقد مالهاش journal_id، ومديونيتها في قيد العقد نفسه (cars_contract).
    من غير البحث في القيد ده، التحصيل كان بيقفل 1200 والعقد بيسيب 1210 مفتوح للأبد."""
    from app.models import Account, JournalEntry, JournalLine
    if plan is None:
        return "1200"
    entry_ids = [plan.journal_id] if plan.journal_id else []
    entry_ids += list(db.scalars(select(JournalEntry.id).where(
        JournalEntry.source_type == "cars_contract", JournalEntry.source_id == plan.id)).all())
    if entry_ids:
        code = db.execute(select(Account.code)
                          .join(JournalLine, JournalLine.account_id == Account.id)
                          .where(JournalLine.entry_id.in_(entry_ids), JournalLine.debit > 0,
                                 Account.code.in_(("1210", "1200")))
                          .order_by(Account.code)).scalars().first()
        if code:
            return code
    return "1200"


class PayPartIn(BaseModel):
    """المبلغ اللي اتقبض فعلاً. فاضي = قيمة القسط بالظبط."""
    model_config = ConfigDict(extra="forbid")
    amount: float | None = None


class WarrantyIn(BaseModel):
    product_id: int
    deal_id: int | None = None
    customer_name: str | None = None
    starts_on: date | None = None
    months: int = 12
    km_limit: Decimal | None = None
    provider: str | None = None
    note: str | None = None


@router.get("/deals/sold")
def sold_deals(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """العربيات المبيعة: لإلغاء بيع (برد المبلغ) أو استرجاع العربية بعد البيع."""
    from app.models import CarDeal, SalesInvoice
    deals = list(db.scalars(select(CarDeal).where(CarDeal.status.in_(("sold", "delivered", "cancelled", "bought_back")))
                            .order_by(CarDeal.id.desc())))
    prods = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([d.product_id for d in deals])))} if deals else {}
    invs = {i.id: i for i in db.scalars(select(SalesInvoice).where(SalesInvoice.id.in_([d.invoice_id for d in deals if d.invoice_id])))} if deals else {}
    out = []
    for d in deals:
        prod = prods.get(d.product_id)
        inv = invs.get(d.invoice_id) if d.invoice_id else None
        out.append({"deal_id": d.id, "product_id": d.product_id, "name": prod.name if prod else f"#{d.product_id}",
                    "customer_name": d.customer_name, "customer_phone": d.customer_phone,
                    "agreed_price": str(d.agreed_price or 0), "status": d.status,
                    "invoice_id": d.invoice_id, "invoice_number": inv.number if inv else None,
                    "invoice_status": inv.status if inv else None,
                    "sold_on": d.created_at.date().isoformat() if d.created_at else None,
                    "buyback_price": str(d.buyback_price) if getattr(d, "buyback_price", None) else None,
                    "bought_back_on": d.bought_back_on.isoformat() if getattr(d, "bought_back_on", None) else None})
    return {"deals": out}


class BuybackIn(BaseModel):
    price: Decimal = Field(gt=0, le=999999999.99)
    account_id: int
    bought_on: date | None = None
    note: str | None = Field(default=None, max_length=300)


@router.post("/deals/{deal_id}/buyback", status_code=201)
def buyback_deal(deal_id: int, payload: BuybackIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """استرجاع عربية اتباعت: بندفع للعميل، العربية ترجع للمخزن بتكلفة الاسترجاع، وقيد واحد
    (مدين 1300 مخزون / دائن الخزينة) — فالتكلفة الحقيقية للعربية بتتحدّث والربح بيتحسب صح."""
    from app.models import Account, CarDeal, CarDetail, JournalLine, SalesInvoice, Warehouse
    from app.services.ledger import Line, post_entry
    from app.services.stock import add_cost_pool, apply_move
    deal = db.get(CarDeal, deal_id)
    if deal is None:
        raise HTTPException(404, "الصفقة مش موجودة")
    if getattr(deal, "bought_back_on", None) is not None:
        raise HTTPException(409, "العربية دي اتسترجعت قبل كده")
    acc = db.get(Account, payload.account_id)
    if acc is None or not acc.is_cash_like or not acc.is_active:
        raise HTTPException(404, "الخزينة غير موجودة أو معطّلة")
    prod = db.get(Product, deal.product_id)
    if prod is None:
        raise HTTPException(404, "العربية مش موجودة")
    variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == prod.id))
    if variant is None:
        raise HTTPException(422, "العربية مالهاش صنف في المخزن")
    wh = db.scalar(select(Warehouse).limit(1))
    price = Decimal(str(payload.price)).quantize(Decimal("0.01"))
    bought_on = payload.bought_on or date.today()

    # الأقساط اللي لسه على العميل بتتقفل مع الاسترجاع: بتتخصم من مبلغ الاسترجاع، والباقي
    # بيتدفع كاش. من غير كده العميل بيفضل مدين بعربية رجعت المخزن، و1210 يفضل مفتوح للأبد.
    cp_receivable = "1210"
    plans = list(db.scalars(select(CarInstallmentPlan).where(CarInstallmentPlan.product_id == prod.id)).all())
    if plans:
        cp_receivable = _plan_receivable_account(db, plans[-1])
    outstanding = Decimal("0.00")
    for pl in plans:
        for part in db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == pl.id,
                                                               CarInstallmentPart.paid_on.is_(None))).all():
            outstanding += Decimal(str(part.amount or 0)).quantize(Decimal("0.01"))
            part.paid_on = bought_on          # مقفول بالتسوية، مش محصّل
    offset = min(outstanding, price)
    cash_out = (price - offset).quantize(Decimal("0.01"))
    writeoff = (outstanding - offset).quantize(Decimal("0.01"))   # دين أكبر من سعر الاسترجاع
    if cash_out > 0:
        bal = Decimal(str(db.scalar(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                                    .where(JournalLine.account_id == acc.id)) or 0))
        if cash_out > bal:
            raise HTTPException(409, f"رصيد «{acc.name_ar}» {bal} — الاسترجاع محتاج {cash_out} كاش")
    # سعر البيع والتكلفة الأصليين — الاسترجاع بيعكسهم، فالعربية بترجع بتكلفتها الحقيقية
    # والإيراد بيتشال، وفرق اللي فضل في إيد المعرض بيتسجل لوحده (6900).
    sale_total = Decimal("0.00")
    sale_cost = Decimal("0.00")
    inv = db.get(SalesInvoice, deal.invoice_id) if getattr(deal, "invoice_id", None) else None
    if inv is not None:
        sale_total = Decimal(str(inv.total or 0)).quantize(Decimal("0.01"))
        for ln in db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id)).all():
            if ln.unit_cost is not None:
                sale_cost += Decimal(str(ln.unit_cost or 0)) * Decimal(str(ln.qty or 0))
    elif plans:
        # العربية اللي اتباعت بعقد ملهاش فاتورة، فسعر البيع من العقد والتكلفة من ملف العربية.
        # (كان بستخدم `detail` قبل ما يتعرّف في الفرع ده → UnboundLocalError و500 عند الاسترجاع.)
        sale_total = Decimal(str(plans[-1].total or 0)).quantize(Decimal("0.01"))
        _det = db.scalar(select(CarDetail).where(CarDetail.product_id == prod.id))
        sale_cost = (Decimal(str(_cost_view(db, _det, prod)["real_cost"] or 0)).quantize(Decimal("0.01"))
                     if _det is not None else Decimal("0.00"))
    apply_move(db, wh, variant, "receive", 1, user, f"buyback deal {deal.id}")
    add_cost_pool(db, variant.id, 1, sale_cost if sale_cost > 0 else price)
    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == prod.id))
    if detail is not None:
        detail.status = "ready"
        detail.purchase_price = price
    deal.status = "bought_back"
    deal.buyback_price = price
    deal.bought_back_on = bought_on
    _ensure_account(db, prod.company_id, "4100", "مرتجعات المبيعات", "Sales returns", "revenue")
    _ensure_account(db, prod.company_id, "4950", "إيراد استرجاع عربيات", "Car buyback income", "revenue")
    _ensure_account(db, prod.company_id, "6910", "خسائر استرجاع عربيات", "Buyback losses", "expense")
    lines = []
    if sale_total > 0:
        lines.append(Line("4100", debit=sale_total, memo="عكس إيراد بيع عربية مرتجعة"))
    if sale_cost > 0:
        lines.append(Line("1300", debit=sale_cost, memo="العربية رجعت للمخزون بتكلفتها الأصلية"))
        lines.append(Line("5000", credit=sale_cost, memo="عكس تكلفة البيع"))
    elif price > 0:
        lines.append(Line("1300", debit=price, memo="العربية رجعت للمخزون بسعر الاسترجاع"))
    if cash_out > 0:
        lines.append(Line(acc.id, credit=cash_out, memo="مبلغ الاسترجاع المدفوع"))
    if outstanding > 0:
        lines.append(Line(cp_receivable, credit=outstanding,
                          memo="إقفال أقساط العربية المرتجعة"))
    _dr = sum((l.debit or 0) for l in lines)
    _cr = sum((l.credit or 0) for l in lines)
    _diff = Decimal(str(_dr)) - Decimal(str(_cr))
    if _diff > 0:
        # الفرق اللي فضل في إيد المعرض دخل مش خسارة — العربية رجعت ومعاها فلوس
        lines.append(Line("4950", credit=_diff, memo="إيراد استرجاع — الفرق اللي فضل بعد رد المبلغ"))
    elif _diff < 0:
        lines.append(Line("6910", debit=-_diff, memo="خسارة استرجاع"))
    post_entry(db, company_id=prod.company_id, entry_date=bought_on, lines=lines,
               source_type="car_buyback", source_id=deal.id,
               memo=f"استرجاع عربية — {prod.name}", user_id=user.id)
    db.commit()
    return {"deal_id": deal.id, "price": str(price), "bought_on": bought_on.isoformat(), "status": deal.status,
            "installments_settled": str(offset), "cash_paid": str(cash_out), "written_off": str(writeoff)}


@router.get("/warranties")
def list_warranties(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """ضمانات العربيات المبيعة وحالتها: سارية / خلصت."""
    rows = list(db.scalars(select(CarWarranty).order_by(CarWarranty.starts_on.desc(), CarWarranty.id.desc())))
    prods = {p.id: p.name for p in db.scalars(select(Product).where(Product.id.in_([r.product_id for r in rows])))} if rows else {}
    today = date.today()
    out = []
    for w in rows:
        ends = w.starts_on + timedelta(days=30 * int(w.months or 0))
        live = w.status == "active" and ends >= today
        out.append({"id": w.id, "product_id": w.product_id, "product_name": prods.get(w.product_id, ""),
                    "deal_id": w.deal_id, "customer_name": w.customer_name,
                    "starts_on": w.starts_on.isoformat(), "ends_on": ends.isoformat(),
                    "months": w.months, "km_limit": str(w.km_limit) if w.km_limit is not None else None,
                    "provider": w.provider, "note": w.note,
                    "status": "active" if live else ("expired" if w.status == "active" else w.status),
                    "days_left": (ends - today).days if live else 0})
    return {"warranties": out, "active": sum(1 for r in out if r["status"] == "active"),
            "expired": sum(1 for r in out if r["status"] == "expired")}


@router.post("/warranties", status_code=201)
def start_warranty(payload: WarrantyIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """بدء ضمان لعربية اتباعت: التاريخ والمددة وحد الكيلومترات والمسؤول."""
    prod = db.get(Product, payload.product_id)
    if prod is None:
        raise HTTPException(404, "العربية مش موجودة")
    if payload.months <= 0:
        raise HTTPException(422, "المدة لازم تكون شهر على الأقل")
    w = CarWarranty(company_id=prod.company_id, product_id=prod.id, deal_id=payload.deal_id,
                    customer_name=payload.customer_name, starts_on=payload.starts_on or date.today(),
                    months=payload.months, km_limit=payload.km_limit, provider=payload.provider,
                    note=payload.note, status="active", created_by_id=user.id)
    db.add(w)
    db.commit()
    db.refresh(w)
    return {"id": w.id, "starts_on": w.starts_on.isoformat(), "months": w.months}


@router.post("/warranties/{warranty_id}/void")
def void_warranty(warranty_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    w = db.get(CarWarranty, warranty_id)
    if w is None:
        raise HTTPException(404, "الضمان مش موجود")
    w.status = "voided"
    db.commit()
    return {"id": w.id, "status": w.status}


@router.get("/profit-analysis")
def profit_analysis(salesperson_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """تحليل الربح بعد كل المصاريف، لكل عربية اتباعت.

    البيع − (سعر الشراء + المصاريف المرسملة + مصاريف التشغيل + عمولة السمسار + عمولة البياع)
    = صافي ربح العربية. الفايدة بتاعة التقسيط مش جزء من ربح العربية (إيراد تمويل لوحده)."""
    from app.models import CarDeal, JournalEntry
    _q = select(CarDeal).where(CarDeal.status.in_(("sold", "delivered")))
    if salesperson_id is not None:
        # نفس خانة البياع: الموظف المسؤول، وإلا اللي أنشأ الصفقة (الصفوف القديمة)
        _q = _q.where(func.coalesce(CarDeal.salesperson_id, CarDeal.created_by_id) == salesperson_id)
    deals = list(db.scalars(_q))
    by_product: dict[int, CarDeal] = {}
    for dl in deals:
        by_product[dl.product_id] = dl
    out = []
    tot = {"sale": Decimal(0), "purchase": Decimal(0), "capitalised": Decimal(0), "running": Decimal(0),
           "broker": Decimal(0), "sales": Decimal(0), "net": Decimal(0)}
    for pid, dl in by_product.items():
        prod = db.get(Product, pid)
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
        if prod is None:
            continue
        sale = Decimal(str(dl.agreed_price or 0)) - Decimal(str(dl.discount or 0)) + Decimal(str(dl.extra_fees or 0))
        purchase = Decimal(str(detail.purchase_price or 0)) if detail else Decimal(0)
        cap = Decimal(str(db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                              .where(CarExpense.product_id == pid, CarExpense.capitalised.is_(True))) or 0))
        run = Decimal(str(db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                              .where(CarExpense.product_id == pid, CarExpense.capitalised.is_(False))) or 0))
        broker = Decimal(str(dl.broker_commission or 0))
        sales = Decimal(str(dl.salesperson_commission or 0))
        tradein = Decimal(str(dl.tradein_value or 0))
        net = sale - purchase - cap - run - broker - sales
        tot["sale"] += sale; tot["purchase"] += purchase; tot["capitalised"] += cap
        tot["running"] += run; tot["broker"] += broker; tot["sales"] += sales; tot["net"] += net
        out.append({"product_id": pid, "deal_id": dl.id,
                    "name": prod.name, "customer_name": dl.customer_name,
                    "sale": str(sale), "purchase": str(purchase), "capitalised": str(cap),
                    "running": str(run), "broker": str(broker), "salesperson": str(sales),
                    "tradein": str(tradein), "net": str(net),
                    "margin_pct": round(float(net) / float(sale) * 100, 1) if sale > 0 else None,
                    "sold_on": (dl.created_at.date().isoformat() if dl.created_at else None)})
    out.sort(key=lambda r: float(r["net"]), reverse=True)
    return {"cars": out, "totals": {k: str(v) for k, v in tot.items()},
            "margin_pct": round(float(tot["net"]) / float(tot["sale"]) * 100, 1) if tot["sale"] > 0 else None}


@router.get("/installments/board")
def installments_board(source: str | None = None, db: Session = Depends(get_db),
                       user: User = Depends(VIEW)):
    """لوحة الأقساط والمتأخرات: كل قسط في كل خطة، بحالته (مدفوع/مستحق/متأخر) وإجمالياته.
    الأرقام من نفس جدول الأقساط اللي التحصيل بيعدّل فيه — مفيش رقم محسوب في مكان تاني."""
    from datetime import date as _date
    today = _date.today()
    # الخطة ممكن تكون على عربية أو على فاتورة مبيعات — الاتنين في نفس اللوحة
    parts = db.execute(select(CarInstallmentPart, CarInstallmentPlan, Product.name)
                       .join(CarInstallmentPlan, CarInstallmentPlan.id == CarInstallmentPart.plan_id)
                       .outerjoin(Product, Product.id == CarInstallmentPlan.product_id)
                       .order_by(CarInstallmentPart.due_on, CarInstallmentPart.id)).all()
    rows = []
    tot_due = tot_over = tot_paid = Decimal(0)
    for part, plan, pname in parts:
        src = getattr(plan, "source", None) or "car"
        if source and source != "all" and src != source:
            continue
        amt = Decimal(str(part.amount or 0))
        if part.paid_on is not None:
            status = "paid"
            tot_paid += amt
        elif part.due_on < today:
            status = "overdue"
            tot_over += amt
        else:
            status = "due"
            tot_due += amt
        rows.append({"part_id": part.id, "plan_id": plan.id, "product_id": plan.product_id,
                     "source": getattr(plan, "source", None) or "car",
                     "invoice_id": getattr(plan, "invoice_id", None),
                     "product_name": pname, "customer_name": plan.customer_name,
                     "customer_phone": plan.customer_phone, "kind": part.kind,
                     "due_on": part.due_on.isoformat(), "amount": str(amt),
                     "paid_on": part.paid_on.isoformat() if part.paid_on else None,
                     "status": status, "cheque_no": part.cheque_no, "bank": part.bank,
                     "days_late": (today - part.due_on).days if status == "overdue" else 0})
    return {"rows": rows, "due": str(tot_due), "overdue": str(tot_over), "paid": str(tot_paid),
            "count_overdue": sum(1 for r in rows if r["status"] == "overdue"),
            "count_due": sum(1 for r in rows if r["status"] == "due"),
            "count_paid": sum(1 for r in rows if r["status"] == "paid")}


@router.post("/installments/{part_id}/pay")
def pay_part(part_id: int, payload: PayPartIn | None = None, db: Session = Depends(get_db),
             user: User = Depends(UPDATE)):
    """تحصيل قسط. المبلغ الزيادة بيروح للأقساط اللي بعده — ومفيش جنيه بيضيع ولا بيتحسب مرتين."""
    part = db.get(CarInstallmentPart, part_id)
    if part is None:
        raise HTTPException(404, "القسط مش موجود")
    if part.paid_on is not None:
        raise HTTPException(400, f"القسط ده مدفوع خلاص بتاريخ {part.paid_on:%d/%m/%Y}")
    plan = db.get(CarInstallmentPlan, part.plan_id)
    prod = db.get(Product, plan.product_id) if (plan is not None and plan.product_id) else None
    # خطة الفاتورة مالهاش عربية: الشركة بتتجاب من الفاتورة، والعميل من اسمه/تليفونه.
    company_id = None
    if prod is not None:
        company_id = prod.company_id
    elif plan is not None and getattr(plan, "invoice_id", None):
        from app.models import SalesInvoice
        inv = db.get(SalesInvoice, plan.invoice_id)
        company_id = inv.company_id if inv is not None else None
    due_amount = float(part.amount or 0)
    amount = float(payload.amount) if (payload is not None and payload.amount is not None) else due_amount
    if amount <= 0:
        raise HTTPException(400, "المبلغ لازم يكون أكبر من صفر")
    if amount + 0.009 < due_amount:
        raise HTTPException(400, f"المبلغ {amount:,.0f} أقل من قيمة القسط ({due_amount:,.0f}) — القسط بيتحصّل كامل")
    later = db.scalars(select(CarInstallmentPart).where(
        CarInstallmentPart.plan_id == part.plan_id,
        CarInstallmentPart.paid_on.is_(None),
        CarInstallmentPart.id != part.id).order_by(CarInstallmentPart.due_on, CarInstallmentPart.id)).all()
    today = date.today()
    left = amount
    to_pay: list[CarInstallmentPart] = []
    for row in [part] + list(later):
        value = float(row.amount or 0)
        if left + 0.009 < value:
            break
        to_pay.append(row)
        left = round(left - value, 2)
    if not to_pay:
        raise HTTPException(400, "المبلغ مش كفاية لتحصيل القسط")
    from app.services import cars_posting as cp
    from app.services.ledger import post_entry
    cust = _customer_for(db, company_id, plan.customer_name, plan.customer_phone, None) if company_id else None
    # التحصيل لازم يقفل نفس الحساب اللي الخطة فتحت عليه المديونية: خطة الشاشة بتفتح على
    # حساب العميل 1200، والعقد بيفتح على 1210 — لو قفلنا غيرهم المديونية عمرها ما بتتقفل.
    receivable = _plan_receivable_account(db, plan)
    paid_ids = []
    for row in to_pay:
        value = float(row.amount or 0)
        row.paid_on = today
        paid_ids.append(row.id)
        if company_id and value > 0:
            post_entry(db, company_id=company_id, entry_date=today, source_type="cars_installment_paid",
                       source_id=row.id,
                       lines=cp.installment_paid(cash=value, interest_part=row.interest or 0,
                                                 receivable=receivable,
                                                 customer_id=(cust.id if cust is not None else None)),
                       memo=f"قسط محصّل — {plan.customer_name}")
    prepaid = 0.0
    if left > 0.009 and company_id:
        # الزيادة مش بتضيع: بتتسجل دفعة مقدمة على حساب الأقساط بتاع العميل
        post_entry(db, company_id=company_id, entry_date=today, source_type="cars_installment_prepaid",
                   source_id=part.id,
                   lines=[cp.Line(cp.CASH, debit=left, memo="دفعة مقدمة على الأقساط"),
                          cp.Line(receivable, credit=left,
                                  memo="دفعة مقدمة على الأقساط",
                                  customer_id=(cust.id if cust is not None else None))],
                   memo=f"دفعة مقدمة — {plan.customer_name}")
        prepaid = round(left, 2)
    db.commit()
    return {"id": part.id, "paid_on": today.isoformat(), "paid_ids": paid_ids,
            "applied": round(amount - prepaid, 2), "prepaid": prepaid}

# ================================================================ ملف المعرض
# الشريحة الأولى: تسجيل عربية من الموبايل في دقيقة، وملف عربية واحد بيقرأ التكلفة الحقيقية
# والربح المتوقع من نفس أرقام المخزون والحسابات اللي البرنامج كله بيمشي عليها.
# الـ١٠ حالات الرسمية. الترتيب هو ترتيب دورة حياة العربية من لحظة الشراء للتسليم أو الرفض.
STATUS_SUGGESTIONS = [
    ("under_purchase", "تحت الشراء"),
    ("received", "مستلمة"),
    ("inspection", "تحت الفحص"),
    ("service", "تحت الصيانة"),
    ("ready", "جاهزة للبيع"),
    ("reserved", "محجوزة"),
    ("sold", "مباعة"),
    ("delivered", "تم التسليم"),
    ("returned", "مرتجعة"),
    ("returned_supplier", "مرتجعة للمورد"),
    ("rejected", "مرفوضة"),
]

# الانتقالات المسموحة: الحالة ← اللي ينفع تروح له. أي انتقال مش هنا بيترفض برسالة عربية
# بتقول الحالات المسموحة. «الشراء ≠ الاستلام، والاستلام ≠ جاهز للبيع».
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "under_purchase": ("received", "rejected"),
    "received": ("inspection", "service", "ready", "rejected"),
    "inspection": ("ready", "service", "rejected"),
    "service": ("inspection", "ready", "rejected"),
    "ready": ("reserved", "sold", "service", "inspection", "rejected"),
    "reserved": ("ready", "sold", "rejected"),
    "sold": ("delivered", "returned"),
    "delivered": ("returned",),
    "returned": ("ready", "service", "rejected"),
    "rejected": ("under_purchase",),
}
# الحالات القديمة (r139) والقيم الإنجليزية القديمة بتتحوّل للحالة القانونية، ومفيش صف بيتغيّر.
# «workshop» كانت بتوصل للشاشة زي ما هي وتعمل شريحة عاشرة إنجليزي جانب «تحت الصيانة».
LEGACY_STATUS = {"available": "جاهزة للبيع"}
LEGACY_CANON = {"available": "ready", "workshop": "service", "in_workshop": "service",
                "under_repair": "service", "maintenance": "service", "repair": "service",
                "inspection_pending": "inspection", "stock": "ready", "in_stock": "ready",
                "sold_out": "sold", "purchased": "under_purchase", "under_purchase ": "under_purchase"}
STATUS_LABEL = dict(STATUS_SUGGESTIONS)
STATUS_LABEL.update(LEGACY_STATUS)

COST_KINDS = [("transport", "النقل والشحن"), ("inspection", "الفحص والمعاينة"),
              ("maintenance", "الصيانة وتغيير الزيوت"), ("clearance", "التخليص والترخيص"),
              ("other", "مصروفات تانية")]
# المصاريف القديمة (ترخيص/تصليح) بتتجمع في نفس بنود الملف الجديدة بدل ما تختفي.
COST_BUCKET = {"transport": "transport", "inspection": "inspection", "registration": "clearance",
               "clearance": "clearance", "repair": "maintenance", "maintenance": "maintenance",
               "other": "other"}
COST_LABEL = dict(COST_KINDS)


# العربي ← القانوني: أي نص عربي (أو إنجليزي قديم) بيرجع لكود الحالة الرسمي.
# من غير ده العربية كانت بتتحفظ بـ«جاهزة للبيع» كنص، والبيع يرفضها برسالة تقول
# «حالتها جاهزة للبيع — مش جاهزة للبيع»، وأي محاولة تصليح ترجع «من جاهزة للبيع لجاهزة للبيع».
AR_TO_STATUS = {ar: code for code, ar in STATUS_SUGGESTIONS}
# (الاسم العربي القديم «available» كان بيترجم لـ«available» نفسه ويقلب الحالة — اتشال)
AR_TO_STATUS.update({"جاهزة": "ready", "مباع": "sold", "محجوز": "reserved", "تحت الصيانة": "service",
                     "صيانة": "service", "تم التسليم": "delivered", "مرتجعة للمورد": "returned_supplier"})


def normalize_status(value: str | None) -> str | None:
    """يطبّع أي نص حالة (عربي أو قديم) لكود الحالة الرسمي — في مكان واحد."""
    v = (value or "").strip()
    if not v:
        return None
    v = _canon_status(v) if v in LEGACY_CANON else v
    return AR_TO_STATUS.get(v, v)


def _canon_status(value: str | None) -> str:
    """الحالة القانونية: «available» كانت اسم الحالة القديم لـ«جاهزة للبيع» (ready).

    الصفوف القديمة لسه مكتوب فيها available، فلما الشاشة تفلتر على ready ما كانتش تلاقيها
    وترجع «مفيش عربيات مطابقة» رغم إن العربية موجودة. بنحوّلها هنا في مكان واحد.
    """
    v = (value or "").strip()
    return LEGACY_CANON.get(v, v)


def sync_returned_car_status(db: Session, product_ids: list[int]) -> None:
    """حالة العربية تتبع المخزون الحقيقي.

    مرتجع مورد مُرحّل بيسحب العربية من المخزن (الكمية تبقى صفر)، فحالتها لازم تبقى «مرتجعة
    للمورد» وتخرج من البيع والقوايم. ولو المرتجع اتلغى/اترجّع ورجعت الكمية، الحالة ترجع زي ما
    كانت بالظبط — عشان كده بنحفظ الحالة اللي قبلها في `status_before_return`.
    """
    from app.models import PurchaseReturn, PurchaseReturnLine
    for pid in {p for p in (product_ids or []) if p}:
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
        if detail is None:
            continue
        on_hand = db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                            .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
                            .where(ProductVariant.product_id == pid)) or 0
        returns = db.scalar(select(func.count(PurchaseReturnLine.id))
                            .join(PurchaseReturn, PurchaseReturn.id == PurchaseReturnLine.return_id)
                            .join(ProductVariant, ProductVariant.id == PurchaseReturnLine.variant_id)
                            .where(ProductVariant.product_id == pid)) or 0
        cur = (detail.status or "").strip()
        if float(on_hand) <= 0 and int(returns) > 0:
            if cur != "returned_supplier":
                detail.status_before_return = cur or "ready"
                detail.status = "returned_supplier"
        elif cur == "returned_supplier" and float(on_hand) > 0:
            detail.status = detail.status_before_return or "ready"
            detail.status_before_return = None


def _status_label(value: str | None) -> str:
    """التسمية العربية للحالة. أي قيمة إنجليزية قديمة بتتحوّل للقانونية الأول،
    فأي نص إنجليزي مش بيتعرض للمستخدم مهما كان اللي متخزّن."""
    if not value:
        return ""
    canon = _canon_status(value)
    label = STATUS_LABEL.get(canon) or STATUS_LABEL.get(value)
    if label:
        return label
    return canon if re.search(r"[\u0600-\u06FF]", canon) else "غير محددة"


ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _norm(value: str | None) -> str:
    """مفتاح مقارنة موحّد لأرقام العربية: مسافات زيادة، شرطات، وأرقام عربية كلها واحد.

    «ABC١٢٣» و «abc-123 » و «ABC 123» بيبقوا نفس المفتاح، فالنسخة المكررة بتتكشف.
    """
    text = (value or "").translate(ARABIC_DIGITS).upper()
    return "".join(ch for ch in text if ch.isalnum())


# الأسماء القديمة بتفضل شغالة (نفس الدالة) عشان أي كود قديم بينده عليها
_vin_key = _norm
_plate_key = _norm


def _car_holding(db: Session, field: str, value: str | None, product_id: int | None = None) -> dict | None:
    """العربية اللي ماسكة نفس الرقم في الخانة دي (شاسيه/موتور/لوحة) بعد التوحيد."""
    key = _norm(value)
    if not key:
        return None
    column = {"chassis": CarDetail.chassis_no, "engine": CarDetail.engine_no,
              "plate": CarDetail.plate_no}[field]
    for detail, prod in db.execute(select(CarDetail, Product)
                                   .join(Product, Product.id == CarDetail.product_id)
                                   .where(column.is_not(None))).all():
        if product_id is not None and detail.product_id == product_id:
            continue
        if _norm(getattr(detail, column.key)) == key:
            return {"product_id": detail.product_id, "name": prod.name, "code": prod.code}
    return None


FIELD_LABEL = {"chassis": "رقم الشاسيه", "engine": "رقم الموتور", "plate": "رقم اللوحة"}


def _refuse_duplicate(db: Session, field: str, value: str | None, product_id: int | None = None) -> None:
    """يرفض الرقم المكرر ويقول للعربية اللي ماسكاه — في التسجيل وفي التعديل."""
    holder = _car_holding(db, field, value, product_id)
    if holder is not None:
        who = holder["name"] + (f" ({holder['code']})" if holder.get("code") else "")
        extra = ""
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == holder["product_id"]))
        if detail is not None:
            bits = []
            if detail.purchase_date:
                bits.append(f"اتشرت {detail.purchase_date}")
            if detail.seller_name:
                bits.append(f"من {detail.seller_name}")
            if detail.status:
                bits.append(f"حالتها {_status_label(detail.status) or detail.status}")
            if bits:
                extra = " — " + " · ".join(bits)
        raise HTTPException(409, f"{FIELD_LABEL[field]} ده مسجّل لعربية تانية: {who}{extra} — العربية مش بتتسجل مرتين")


def _vin_taken(db: Session, vin: str, product_id: int | None = None) -> bool:
    return _car_holding(db, "chassis", vin, product_id) is not None


def _plate_taken(db: Session, plate: str | None, product_id: int | None = None) -> bool:
    return _car_holding(db, "plate", plate, product_id) is not None


def _first_variant(db: Session, product_id: int) -> ProductVariant | None:
    return db.scalar(select(ProductVariant).where(ProductVariant.product_id == product_id)
                     .order_by(ProductVariant.id))


def _photos(db: Session, product_id: int) -> list[dict]:
    rows = db.scalars(select(CarPhoto).where(CarPhoto.product_id == product_id)
                      .order_by(CarPhoto.is_primary.desc(), CarPhoto.position, CarPhoto.id)).all()
    return [{"id": p.id, "image": p.image, "is_primary": bool(p.is_primary)} for p in rows]


def _invoiced_cost(db: Session, product_id: int) -> float:
    """تكلفة العربية من فواتير التوريد لو اتسجلت — الفاتورة هي المرجع وقتها."""
    bought = db.scalar(select(func.coalesce(func.sum(PurchaseInvoiceLine.qty * PurchaseInvoiceLine.unit_cost), 0))
                       .join(ProductVariant, ProductVariant.id == PurchaseInvoiceLine.variant_id)
                       .where(ProductVariant.product_id == product_id)) or 0
    if float(bought) > 0:
        return float(bought)
    # عربية جت استبدال: تكلفتها قيمتها المعتمدة كاملة (car_details.purchase_price)، مش الجزء
    # اللي قفل الفاتورة (CarTradeIn.amount) — الفرق بيبقى رصيد للعميل ومش خصم من تكلفتها.
    typed = db.scalar(select(func.coalesce(func.max(CarDetail.purchase_price), 0))
                      .where(CarDetail.product_id == product_id)) or 0
    if float(typed) > 0:
        return float(typed)
    traded = db.scalar(select(func.coalesce(func.max(CarTradeIn.amount), 0))
                       .where(CarTradeIn.tradein_product_id == product_id)) or 0
    return float(traded)


def _cost_view(db: Session, detail: CarDetail, prod: Product) -> dict:
    """التكلفة الحقيقية والربح المتوقع — نفس الأرقام اللي بتحكم البيع والحسابات."""
    invoiced = _invoiced_cost(db, prod.id)
    purchase = invoiced if invoiced > 0 else float(detail.purchase_price or 0)
    source = "invoice" if invoiced > 0 else ("typed" if detail.purchase_price else "none")
    buckets: dict[str, dict] = {k: {"kind": k, "label": COST_LABEL[k], "amount": 0.0, "ids": []} for k, _ in COST_KINDS}
    # المصاريف المرسملة بس هي اللي على تكلفة العربية. المصروف الجاري ليه قيده في اليومية
    # ومش بيدخل تكلفة المخزون، فالشاشة والفاتورة والتقرير بيقولوا نفس الرقم.
    for row in db.scalars(select(CarExpense).where(CarExpense.product_id == prod.id,
                                                   CarExpense.capitalised.is_(True))).all():
        bucket = COST_BUCKET.get((row.kind or "other").lower(), "other")
        buckets[bucket]["amount"] = round(buckets[bucket]["amount"] + float(row.amount), 2)
        buckets[bucket]["ids"].append(row.id)
    lines = [buckets[k] for k, _ in COST_KINDS]
    extras = round(sum(b["amount"] for b in lines), 2)
    plain_expenses = round(float(db.scalar(select(func.coalesce(func.sum(CarExpense.amount), 0))
                                           .where(CarExpense.product_id == prod.id,
                                                  CarExpense.capitalised.is_(False))) or 0), 2)
    real_cost = round(purchase + extras, 2)
    commission = float(detail.commission_amount or 0)
    variant = _first_variant(db, prod.id)
    asking = float(detail.asking_price or (variant.retail_price if variant is not None else 0) or 0)
    # عربية لسه من غير سعر بيع مطلوب: مفيش ربح متوقع (مش خسارة بالسالب)
    profit = round(asking - real_cost - commission, 2) if asking > 0 else None
    return {
        "purchase_price": round(purchase, 2), "purchase_source": source,
        "cost_lines": lines, "extras": extras, "real_cost": real_cost,
        "commission": commission, "commission_to": detail.commission_to,
        "running_expenses": plain_expenses,
        "asking_price": asking, "asking_price_max": float(variant.retail_price_max) if (variant is not None and variant.retail_price_max is not None) else None,
        "expected_profit": profit,
        "margin_pct": round(profit / asking * 100, 1) if asking else None,
        "break_even": round(real_cost + commission, 2),
    }


def _active_reservation(db: Session, product_id: int) -> CarReservation | None:
    return db.scalar(select(CarReservation).where(CarReservation.product_id == product_id,
                                                 CarReservation.status == "active")
                     .order_by(CarReservation.id.desc()))


def _sale_view(db: Session, product_id: int) -> dict | None:
    """البيع الفعلي للعربية: الفاتورة والتكلفة اللي اتسحبت من المخزون والربح الحقيقي."""
    from app.models import SalesInvoice
    variant = _first_variant(db, product_id)
    if variant is None:
        return None
    row = db.execute(select(SalesInvoice, SalesInvoiceLine)
                     .join(SalesInvoiceLine, SalesInvoiceLine.invoice_id == SalesInvoice.id)
                     .where(SalesInvoiceLine.variant_id == variant.id,
                            SalesInvoice.status == "posted")
                     .order_by(SalesInvoice.id.desc())).first()
    if row is None:
        return None
    inv, line = row
    # تاريخ البيع بتوقيت المحل: قيد الفاتورة بياخد business_date()، مش created_at (UTC)
    from app.models import JournalEntry
    sold_on = db.scalar(select(JournalEntry.entry_date).where(
        JournalEntry.source_type == "sales_invoice", JournalEntry.source_id == inv.id).limit(1))
    detail = _row(db, product_id)
    cost = float((line.unit_cost or 0) * (line.costed_qty or 0))
    commission = float(detail.commission_amount or 0) if detail else 0.0
    price = float(line.unit_price * line.qty)
    return {"invoice_id": inv.id, "number": inv.number,
            "date": (sold_on or (inv.created_at.date() if inv.created_at else None)).isoformat()
                    if (sold_on or inv.created_at) else None,
            "customer_name": inv.customer_name, "price": round(price, 2),
            "cost": round(cost, 2), "commission": commission,
            "profit": round(price - cost - commission, 2)}


def _insp_items(detail: CarDetail) -> dict | None:
    """بنود الفحص المحفوظة (JSON) أو None — قراية آمنة، نص تالف مايوقعش الشاشة."""
    raw = (detail.inspection_json or "").strip()
    if not raw:
        return None
    try:
        val = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return val if isinstance(val, dict) else None


def _file_payload(db: Session, detail: CarDetail, prod: Product) -> dict:
    res = _active_reservation(db, prod.id)
    cost = _cost_view(db, detail, prod)
    photos = _photos(db, prod.id)
    licence = db.scalar(select(CarDocument).where(CarDocument.product_id == prod.id,
                                                  CarDocument.kind.in_(("licence", "registration")),
                                                  CarDocument.expires_on.is_not(None))
                        .order_by(CarDocument.expires_on.desc()))
    docs = db.scalars(select(CarDocument).where(CarDocument.product_id == prod.id)
                      .order_by(CarDocument.expires_on)).all()
    contract_id = db.scalar(select(func.max(JournalEntry.source_id)).where(
        JournalEntry.source_type == "cars_contract",
        JournalEntry.source_id.in_(select(CarInstallmentPlan.id).where(CarInstallmentPlan.product_id == prod.id))))
    return {
        "product_id": prod.id, "code": prod.code, "name": prod.name,
        "brand": detail.brand_text, "model": detail.model, "trim": detail.trim,
        "model_year": detail.model_year, "color": detail.color_text,
        "vin": detail.chassis_no, "engine_no": detail.engine_no, "plate_no": detail.plate_no,
        # نوع العربية بيحدد هل خانة اللوحة موجودة أصلاً في الشاشات والطبع — الجديدة مالهاش لوحة
        "car_kind": (detail.car_kind or "used").strip().lower(),
        "odometer_km": float(detail.odometer_km) if detail.odometer_km is not None else None,
        "fuel": detail.fuel, "gearbox": detail.gearbox, "engine_cc": detail.engine_cc,
        "branch": detail.branch, "status": detail.status, "status_label": _status_label(detail.status),
        "purchase_date": detail.purchase_date.isoformat() if detail.purchase_date else None,
        "licence_due": licence.expires_on.isoformat() if licence and licence.expires_on else
                       (detail.inspection_due.isoformat() if detail.inspection_due else None),
        "licence_doc_id": licence.id if licence else None,
        # الفحص: الملف لازم يرجّع بيانات الفحص — من غيرها الكارت بيفضل يقول «مش متسجل»
        # حتى بعد ما الحفظ ينجح (الطلب كان بيمشي والبيانات بتتحفظ، والعرض ما كانش بيشوفها)
        "inspected_on": detail.inspected_on.isoformat() if detail.inspected_on else None,
        "inspection_score": float(detail.inspection_score) if detail.inspection_score is not None else None,
        "inspection_items": _insp_items(detail),
        "documents": [{"id": d.id, "kind": d.kind, "number": d.number,
                       "expires_on": d.expires_on.isoformat() if d.expires_on else None} for d in docs],
        "contract_id": contract_id,
        "notes": detail.notes,
        "photos": photos,
        "sale": _sale_view(db, prod.id),
        "jobs": [_job_view(db, j) for j in db.scalars(select(CarJob).where(CarJob.product_id == prod.id)
                                                       .order_by(CarJob.id.desc())).all()],
        "reservation": ({"id": res.id, "customer_name": res.customer_name, "customer_phone": res.customer_phone,
                         "amount": float(res.amount),
                         "date": res.until_date.isoformat() if res.until_date else None,
                         "note": res.note} if res else None),
        **cost,
    }


def _default_warehouse(db: Session, company_id: int):
    from app.models import Warehouse
    wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id,
                                           Warehouse.code == "WH-MAIN"))
    if wh is None:
        wh = db.scalar(select(Warehouse).where(Warehouse.company_id == company_id).order_by(Warehouse.id))
    return wh


def _supplier_for_seller(db: Session, company_id: int, detail: CarDetail) -> int | None:
    """بائع العربية اللي ليه فلوس علينا.

    القيد كان بينزل على حساب الموردين (2000) من غير صاحب، فالفلوس كانت بتتسجل في الدفاتر ومحاسبة
    المورد تفضل صفر — يعني «اشتريت بالآجل ومفيش حساب أجل نزل فيه فلوس للمورد». هنا بنربط البيع
    بملف المورد: لو موجود بالتليفون أو الاسم بنستخدمه، ولو مش موجود بنعمله عشان الدين يبان في
    حسابه ويتدفع من شاشة الموردين.
    """
    name = (getattr(detail, "seller_name", None) or "").strip()
    phone = (getattr(detail, "seller_phone", None) or "").strip()
    if not name:
        return None
    base = select(Supplier).where(Supplier.company_id == company_id)
    if phone:
        found = db.scalar(base.where(Supplier.phone == phone))
        if found is not None:
            return found.id
    found = db.scalar(base.where(func.lower(Supplier.name) == name.lower()))
    if found is not None:
        return found.id
    last = db.scalar(select(func.max(Supplier.id)).where(Supplier.company_id == company_id)) or 0
    sup = Supplier(company_id=company_id, code=f"S{last + 1}", name=name[:200],
                   phone=phone[:50] or None, opening_balance=0)
    db.add(sup)
    db.flush()
    return sup.id


FUEL_OPTIONS = ("بنزين", "ديزل")
GEARBOX_OPTIONS = ("أوتوماتيك", "مانيوال")


def _check_car_options(fuel, gearbox, current_fuel=None, current_gearbox=None) -> None:
    """الوقود والفتيس اختيارين بس — والسيرفر بيرفض أي قيمة تانية.

    القيمة القديمة المسجّلة على نفس العربية بتعدي (عشان تعديل عربية قديمة ما يتكسرش)،
    وأي قيمة جديدة برة الاختيارين = 422.
    """
    f = (fuel or "").strip()
    g = (gearbox or "").strip()
    if f and f not in FUEL_OPTIONS and f != (current_fuel or "").strip():
        raise HTTPException(422, "الوقود لازم يكون بنزين أو ديزل")
    if g and g not in GEARBOX_OPTIONS and g != (current_gearbox or "").strip():
        raise HTTPException(422, "الفتيس لازم يكون أوتوماتيك أو مانيوال")


def _resolve_payment_code(db, company_id, amount, paid_from, payments, seller_name) -> str:
    """طريقة دفع الباقي — بنفس قاعدة «استلام دفعة» (car_batches) بالحرف:

    - فيه مدفوعات كافية → مفيش باقي، مفيش سطر.
    - مفيش اختيار + فيه مورد → آجل على المورد (صفر أثر على الخزينة).
    - مفيش اختيار + مفيش مورد → 422، مفيش تخمين ومفيش سحب من الخزينة.
    - اختيار صريح → زي ما هو (كاش = الخزينة بالمبلغ بالظبط).
    """
    total = Decimal(str(round(float(amount or 0), 2)))
    if total <= 0:
        return ""
    covered = Decimal(0)
    for row in (payments or []):
        code = str((row or {}).get("method_code") or "").strip()
        amt = Decimal(str(round(float((row or {}).get("amount") or 0), 2)))
        if code and amt > 0:
            covered += amt
    if covered >= total:
        return ""
    code = str(paid_from or "").strip()
    seller = (seller_name or "").strip()
    # الآجل بيمشي على حساب الموردين (2000)، فمحتاج اسم مورد مسجل. الرسالة القديمة كانت
    # «اختار طريقة الدفع أو حدّد المورد» وده مضلل لما طريقة الدفع مختارة فعلًا وآجل.
    credit_msg = "الدفع الآجل لازم يكون لمورد مسجل. اختار مورد أو غيّر الدفع لكاش"
    if not code:
        if not seller:
            raise HTTPException(422, "اختار طريقة الدفع (كاش/تحويل/بطاقة) أو حدّد مورد لو الدفع آجل")
        return "2000"
    if code == "2000" and not seller:
        raise HTTPException(422, credit_msg)
    return code


def _purchase_credit_code(db, product_id: int) -> str:
    """الحساب اللي اتقفل عليه شراء العربية الأصلي: 1000 كاش، 1100 بنك، 2000 مورد.

    بنقراه من قيد الشراء نفسه، عشان تعديل السعر يمشي على نفس المسار بدل ما يخترع مسار جديد.
    """
    from app.models import Account, JournalEntry, JournalLine
    rows = db.execute(
        select(Account.code)
        .join(JournalLine, JournalLine.account_id == Account.id)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(JournalEntry.source_type == "car_purchase", JournalEntry.source_id == product_id,
               Account.code != "1300", JournalLine.credit.is_not(None))
        .order_by(JournalLine.id)).all()
    for (code,) in rows:
        if code:
            return code
    return "2000"


def _post_purchase(db: Session, prod: Product, detail: CarDetail, variant: ProductVariant,
                   user: User, amount: float, paid_from: str, entry_date: date, delta: bool = False,
                   splits: list[dict] | None = None) -> None:
    """شراء العربية بيمشي على نفس محرك اليومية: مخزون 1300 مقابل الخزينة/المورد.

    القيمة بتترسمل على الوحدة في مجمع التكلفة، فربح البيع بيطلع صح من غير ما نعمل مسار فلوس تاني.
    """
    from app.models import Company
    from app.services import stock as _stock
    from app.services.ledger import Line, post_entry, seed_ledger
    if not amount:
        return
    wh = _default_warehouse(db, prod.company_id)
    if wh is None:
        raise HTTPException(400, "مفيش مخزن رئيسي — اعمل مخزن الأول من الإعدادات")
    seed_ledger(db, db.get(Company, prod.company_id))
    _doc_move = None
    if not delta:
        received = db.scalar(select(func.coalesce(func.sum(StockMove.qty), 0))
                             .where(StockMove.variant_id == variant.id)) or 0
        if float(received) <= 0:
            _move, _ = _stock.apply_move(db, wh, variant, "receive", 1, user, "توريد عربية من ملف المعرض")
            _stock.add_cost_pool(db, variant.id, 1, amount)
            _doc_move = _move
    else:
        _stock.add_cost_value(db, variant.id, amount)
    # تقسيم الدفع: كل جزء بيتخصم من الحساب اللي طريقته بتملكه (الخزينة/المحفظة/البنك/المورد).
    # اللي ما اتغطاش بالمدفوعات بيتحط على paid_from (زي الآجل على المورد أو الباقي كاش).
    # مبلغ سالب = تنزيل سعر الشراء: قيد عكسي (دائن 1300 مقابل مدين حساب الدفع)
    negative = Decimal(str(amount)) < 0
    mag = abs(Decimal(str(amount)))
    lines = ([Line("1300", credit=mag, memo="تعديل سعر شراء")]
             if negative else [Line("1300", debit=mag, memo="شراء عربية")])
    covered = Decimal(0)
    if splits:
        from app.services.posting import method_by_code, resolve_wallet
        for row in splits:
            code = str((row or {}).get("method_code") or "").strip()
            amt = Decimal(str(round(float((row or {}).get("amount") or 0), 2)))
            if not code or amt <= 0:
                continue
            if amt > mag - covered + Decimal("0.01"):
                raise HTTPException(422, "مجموع طرق الدفع أكبر من سعر شراء العربية")
            method = method_by_code(db, prod.company_id, code)
            # حساب الطريقة بيتحدد بكوده (1100 بنك، 1010 فودافون…) — الدفتر بيفهم الكود مش الـid
            resolve_wallet(db, prod.company_id, method, (row or {}).get("wallet_id"))
            acc = db.get(Account, method.account_id) if method.account_id else None
            if acc is None:
                raise HTTPException(422, f"طريقة الدفع {code} مش مربوطة بحساب — راجع إعدادات طرق الدفع")
            lines.append(Line(acc.code, credit=amt, memo="شراء عربية") if not negative
                         else Line(acc.code, debit=amt, memo="تعديل سعر شراء"))
            covered += amt
    rest = mag - covered
    if rest > 0:
        # الآجل على المورد لازم يبقى ليه صاحب، وإلا الدين بيتحسب في حساب الموردين العام ومحاسبة
        # المورد تفضل صفر (والمبلغ مايتدفعش من شاشته).
        pay_code = str(paid_from or "").strip()
        if not pay_code:
            raise HTTPException(422, "اختار طريقة الدفع — مفيش خصم من الخزينة من غير ما تختارها")
        # التنزيل بيفضل على نفس حساب الشراء (مورد/خزينة) — والدين بيتصلح على صاحبه
        supplier_id = _supplier_for_seller(db, prod.company_id, detail) if pay_code == "2000" else None
        # الفرعين لازم يحملوا supplier_id، وإلا حساب المورد في الدفتر ما يطابقش رصيد المورد
        lines.append(Line(pay_code, debit=rest, memo="تعديل سعر شراء", supplier_id=supplier_id) if negative
                     else Line(pay_code, credit=rest, memo="شراء عربية", supplier_id=supplier_id))
    post_entry(db, company_id=prod.company_id, entry_date=entry_date,
               source_type="car_purchase" if not delta else "car_purchase_adjust",
               source_id=prod.id,
               source_key="" if not delta else f"d{int(round(abs(amount) * 100))}-{entry_date.isoformat()}",
               lines=lines, memo=("شراء عربية — " if not delta else "تعديل سعر شراء — ") + prod.name,
               user_id=getattr(user, "id", None))
    # شراء العربية لازم ينتج مستند شراء حقيقي (أمر شراء + استلام)، وإلا مفيش حاجة مرتجع المورد
    # يتعلّق بيها: الشاشة كانت بتفضل فاضية والمرتجع مستحيل. القيد مش بيتكرر — المستند بيربط
    # على نفس قيد الشراء (car_purchase) اللي اترحّل فوق.
    if not delta:
        _purchase_document(db, prod, detail, variant, user, Decimal(str(amount)),
                           _supplier_for_seller(db, prod.company_id, detail),
                           entry_date, splits or [], _doc_move, str(paid_from or ""))


def _purchase_document(db: Session, prod: Product, detail: CarDetail, variant: ProductVariant, user: User,
                       amount: Decimal, supplier_id: int | None, entry_date: date,
                       splits: list[dict], move, paid_from: str = "") -> None:
    """مستند شراء العربية: فاتورة شراء بسطر واحد (العربية) مربوطة بالمورد والمخزن وحركة الاستلام.

    الأرقام نفس أرقام شاشة المشتريات (PO-000001…) عشان تبقى دورة واحدة: شراء ← استلام ← مرتجع.
    القيد مش بيترحّل هنا: قيد الشراء (car_purchase) هو قيد المستند، والمرتجع بيعرف يلاقيه.
    """
    from app.models import Company, PaymentMethod, PurchaseInvoice, PurchaseInvoiceLine, PurchasePayment
    from app.services.posting import method_by_code
    company_id = prod.company_id
    wh = _default_warehouse(db, company_id)
    if wh is None:
        return
    count = db.scalar(select(func.count(PurchaseInvoice.id)).where(PurchaseInvoice.company_id == company_id)) or 0
    sup_name = None
    if supplier_id is not None:
        from app.models import Supplier
        sup = db.get(Supplier, supplier_id)
        sup_name = sup.name if sup is not None else None
    if sup_name is None:
        sup_name = (getattr(detail, "seller_name", None) or None)
    inv = PurchaseInvoice(company_id=company_id, number=f"PO-{count + 1:06d}", warehouse_id=wh.id,
                          supplier_id=supplier_id, supplier_name=sup_name,
                          total=Decimal(str(amount)).quantize(Decimal("0.01")),
                          note=f"شراء عربية — {prod.name}", created_by_id=getattr(user, "id", 1))
    db.add(inv)
    db.flush()
    db.add(PurchaseInvoiceLine(invoice_id=inv.id, variant_id=variant.id, qty=Decimal(1),
                               unit_cost=Decimal(str(amount)).quantize(Decimal("0.01")),
                               line_total=Decimal(str(amount)).quantize(Decimal("0.01")),
                               move_id=move.id if move is not None else
                               (db.scalar(select(StockMove.id).where(StockMove.variant_id == variant.id)
                                          .order_by(StockMove.id.desc()).limit(1)) or 0)))
    # المدفوع عند الشراء بيتسجل كدفعة على المستند، فالآجل بيبان صح (الإجمالي − المدفوع − المرتجعات).
    # الشراء الكاش (من الخزينة/البنك) كان بيطلع «غير مدفوعة» ومدفوع 0.00 لأن مفيش دفعة اتسجلت
    # عليه خالص — الحالة لازم تتحسب من المدفوع على المستند نفسه مش من رصيد حساب الموردين.
    _paid = Decimal(0)
    for row in splits or []:
        code = str((row or {}).get("method_code") or "").strip()
        amt = Decimal(str(round(float((row or {}).get("amount") or 0), 2)))
        if not code or amt <= 0:
            continue
        method = method_by_code(db, company_id, code)
        if method is None:
            continue
        db.add(PurchasePayment(invoice_id=inv.id, method_id=method.id, amount=amt,
                               wallet_id=(row or {}).get("wallet_id")))
        _paid += amt
    _rest = Decimal(str(amount)).quantize(Decimal("0.01")) - _paid
    _code = (paid_from or "").strip()
    if _rest > 0 and _code and _code != "2000":
        # مش آجل على المورد: اتدفع كاش/بنك/محفظة عند الشراء — بيتسجل دفعة على المستند
        from app.models import Account as _Acc, PaymentMethod as _PM
        _acc = db.scalar(select(_Acc).where(_Acc.company_id == company_id, _Acc.code == _code))
        _method = db.scalar(select(_PM).where(_PM.company_id == company_id,
                                              _PM.account_id == (_acc.id if _acc is not None else -1))) if _acc else None
        if _method is not None:
            db.add(PurchasePayment(invoice_id=inv.id, method_id=_method.id, amount=_rest))
    db.flush()


class CarDocIn(BaseModel):
    """مستند على العربية: الرخصة أو التأمين أو الفحص الفني أو أي ورق تاني."""
    model_config = ConfigDict(extra="forbid")
    kind: str = "licence"
    number: str | None = None
    issued_on: date | None = None
    expires_on: date | None = None
    note: str | None = None


class CarCreateIn(BaseModel):
    """تسجيل عربية: الحقول كلها نص حر، والمطلوب بس الماركة والموديل."""
    model_config = ConfigDict(extra="forbid")
    asking_price_max: float | None = None      # آخر المدى في سعر البيع (اختياري)
    brand: str
    model: str
    trim: str | None = None
    model_year: int | None = None
    color: str | None = None
    vin: str | None = None
    engine_no: str | None = None
    plate_no: str | None = None
    odometer_km: float | None = None
    fuel: str | None = None
    gearbox: str | None = None
    engine_cc: int | None = None
    branch: str | None = None
    status: str = "under_purchase"
    car_kind: str | None = None          # new / used — بيحدد الفحص مطلوب ولا لأ
    car_type: str | None = None          # نوع العربية — نص حر (ملاكي/نصف نقل/ميكروباص…)
    purchase_date: date | None = None
    licence_due: date | None = None
    notes: str | None = None
    purchase_price: float | None = None
    asking_price: float | None = None
    # 1000 خزينة، 2000 مورد (شراء آجل) — مفيش افتراضي: المستخدم هو اللي بيختار،
    # والسيرفر بيرفض بدل ما يخمّن ويسحب من الخزينة
    paid_from: str | None = None
    # تقسيم الدفع: [{method_code, amount, wallet_id?}] — كل جزء على حسابه
    payments: list[dict] | None = None
    photo: str | None = None
    # ---- الاستحواذ: البائع والفحص والورق. كلها اختيارية، والشاشة بتجمّعها على خطوات.
    seller_kind: str | None = None          # owner / dealer / broker / company
    seller_name: str | None = None
    seller_phone: str | None = None
    seller_national_id: str | None = None
    seller_address: str | None = None
    seller_source: str | None = None
    broker_id: int | None = None
    inspection: dict[str, str] | None = None   # {"motor": "ok", "paint": "paint", ...}
    inspection_score: int | None = None        # من 10
    inspected_on: date | None = None
    documents: list[CarDocIn] | None = None


def sale_guard_reason(db: Session, detail: CarDetail) -> str | None:
    """سبب منع البيع (فحص ناقص أو مستند منتهي) كنص، أو None لو البيع مسموح.

    نفس القاعدة اللي بتتنفذ وقت إصدار الفاتورة — بس بتتنادي كمان وقت عرض العربية،
    عشان السبب يبان من أول الشاشة مش عند الزر الأخير."""
    try:
        _items = json.loads(detail.inspection_json) if detail.inspection_json else {}
    except (ValueError, TypeError):
        _items = {}
    if isinstance(_items, dict) and _items.get("legacy"):
        return None
    if (detail.car_kind or "used").lower() == "new":
        return None
    if detail.inspected_on is None and not (detail.inspection_json or "").strip():
        return "الفحص مطلوب قبل البيع — سجّله من ملف العربية (كارت الفحص) أو أقفل أمر فحص من «فحص وأوامر شغل»"
    today = date.today()
    expired = db.scalars(select(CarDocument).where(CarDocument.product_id == detail.product_id,
                                                  CarDocument.expires_on.is_not(None),
                                                  CarDocument.expires_on < today)).all()
    if expired:
        names = {"licence": "الرخصة", "insurance": "التأمين", "inspection": "الفحص الفني"}
        labels = sorted({names.get((e.kind or "").strip(), e.kind or "مستند") for e in expired})
        return "مستند منتهي بيمنع البيع: " + "، ".join(labels) + " — جدّده أو امسح تاريخه"
    return None


def _sale_guard(db: Session, detail: CarDetail) -> None:
    """قواعد البيع: الفحص لازم يكون متسجل، ومفيش مستند منتهي (رخصة/تأمين/فحص فني).

    الشراء مسموح من غير فحص (قرار الإدارة)، لكن البيع لأ — العربية بتخرج من المعرض بضمان إن
    حالتها معروفة وورقها سليم."""
    why = sale_guard_reason(db, detail)
    if why:
        raise HTTPException(400, why)


class InspectionIn(BaseModel):
    """فحص العربية: بنود + درجة. بيتسجل من ملف العربية، وبيسمح بالبيع بعد كده."""
    model_config = ConfigDict(extra="forbid")
    items: dict[str, str] = {}
    score: int | None = None
    inspected_on: date | None = None


@router.post("/vehicles/{product_id}/inspection")
def save_inspection(product_id: int, payload: InspectionIn, db: Session = Depends(get_db),
                    user: User = Depends(UPDATE)):
    """تسجيل فحص العربية — ده اللي بيفتح البيع لو العربية اتشرت من غير فحص."""
    detail = _row(db, product_id)
    if detail is None:
        raise HTTPException(404, "ملف العربية مش موجود")
    if payload.score is not None and not (0 <= float(payload.score) <= 10):
        raise HTTPException(400, "تقييم الفحص من ٠ لـ١٠ بس — الفحص عنده ١٠ بنود")
    detail.inspection_json = json.dumps(payload.items or {}, ensure_ascii=False)
    detail.inspection_score = payload.score
    detail.inspected_on = payload.inspected_on or date.today()
    _audit_car(db, user, "inspection", product_id, after={"score": payload.score})
    db.commit()
    return {"product_id": product_id, "inspected_on": detail.inspected_on.isoformat(),
            "score": detail.inspection_score}


@router.post("/vehicles", status_code=201)
def create_vehicle(payload: CarCreateIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """تسجيل عربية جديدة: صنف + فاريانت واحد + ملف العربية، وفي نفس اللحظة قيد الشراء والمخزون."""
    out = _register_car(db, user, payload, post_purchase=True)
    db.commit()
    return out


def _register_car(db: Session, user: User, payload: CarCreateIn, post_purchase: bool = True,
                  require_ids: bool = True) -> dict:
    """العربية كصنف + فاريانت + ملف. `post_purchase=False` للاستبدال: العربية داخلة بقيمتها
    من صفقة، مش بفلوس خارجة من الخزينة، فالقيد بيتكتب في مكانه هناك."""
    from app.api.products import _make_product, _resolve_or_create_brand
    from app.services.audit import log_audit
    from app.services.barcode import internal_barcode
    _check_car_options(payload.fuel, payload.gearbox)
    pay_code = payload.paid_from
    if post_purchase:
        from app.models import Company as _Company
        _cid = db.scalar(select(_Company.id).limit(1))
        pay_code = _resolve_payment_code(db, _cid, payload.purchase_price or 0, payload.paid_from,
                                         payload.payments, payload.seller_name)
    brand_name = (payload.brand or "").strip()
    model_name = (payload.model or "").strip()
    if not brand_name or not model_name:
        raise HTTPException(400, "اكتب ماركة وموديل العربية")
    if not (payload.status or "").strip():
        raise HTTPException(400, "اكتب حالة العربية")
    kind = (payload.car_kind or "used").strip().lower()
    if require_ids:
        # التسجيل اليدوي لعربية واحدة: الشاسيه إجباري دايمًا، واللوحة للمستعملة بس.
        # العربية الجديدة مالهاش لوحة خالص (قرار سلطان)، وكانت الشاشة بتخفي الخانة والسيرفر
        # بيطلبها، فشراء عربية جديدة كان بيقف بـ400 «رقم اللوحة مطلوب».
        if not _norm(payload.vin):
            raise HTTPException(400, "رقم الشاسيه مطلوب — العربية مش بتتسجل من غيره")
        if kind == "used" and not _norm(payload.plate_no):
            raise HTTPException(400, "رقم اللوحة مطلوب للعربية المستعملة")
        if kind != "used" and _norm(payload.plate_no):
            raise HTTPException(400, "العربية الجديدة مالهاش لوحة — امسح خانة اللوحة")
    else:
        # دفعة استلام: الشاسيه اختياري، واللوحة إجبارية للمستعملة بس — والجديدة مالهاش لوحة خالص
        if kind == "used" and not _norm(payload.plate_no):
            raise HTTPException(400, "رقم اللوحة مطلوب للعربية المستعملة")
        if kind != "used" and _norm(payload.plate_no):
            raise HTTPException(400, "العربية الجديدة مالهاش لوحة — امسح خانة اللوحة")
    _refuse_duplicate(db, "chassis", payload.vin)
    _refuse_duplicate(db, "engine", payload.engine_no)
    _refuse_duplicate(db, "plate", payload.plate_no)
    brand = _resolve_or_create_brand(db, None, user, brand_name)
    year = payload.model_year
    # السنة بتتضاف للاسم مرة واحدة بس — لو الموديل مكتوب فيه السنة مش بنكررها
    name = f"{brand_name} {model_name}"
    if year and str(year) not in model_name:
        name = f"{name} {year}"
    prod = _make_product(db, user, brand, None, None, name, None)
    db.add(prod)
    db.flush()
    variant = ProductVariant(product_id=prod.id, size_id=None, color_id=None,
                             sku=f"{prod.code}-1", barcode=None,
                             retail_price=payload.asking_price or 0,
                             retail_price_max=payload.asking_price_max,
                             wholesale_price=payload.purchase_price)
    db.add(variant)
    db.flush()
    variant.barcode = internal_barcode(variant.id)
    detail = CarDetail(product_id=prod.id, chassis_no=(payload.vin or "").strip() or None,
                       engine_no=payload.engine_no, model_year=year, odometer_km=payload.odometer_km,
                       plate_no=payload.plate_no, status=payload.status, notes=payload.notes,
                       brand_text=brand_name, model=model_name, trim=payload.trim,
                       color_text=payload.color, fuel=payload.fuel, gearbox=payload.gearbox,
                       engine_cc=payload.engine_cc, branch=payload.branch,
                       purchase_date=payload.purchase_date or date.today(),
                       purchase_price=payload.purchase_price, asking_price=payload.asking_price,
                       inspection_due=payload.licence_due)
    detail.car_kind = (payload.car_kind or "used").strip().lower()
    detail.seller_kind = (payload.seller_kind or None)
    detail.seller_name = (payload.seller_name or None)
    detail.seller_phone = (payload.seller_phone or None)
    detail.seller_national_id = (payload.seller_national_id or None)
    detail.seller_address = (payload.seller_address or None)
    detail.seller_source = (payload.seller_source or None)
    detail.broker_id = payload.broker_id or None
    if payload.inspection:
        detail.inspection_json = json.dumps(payload.inspection, ensure_ascii=False)
        detail.inspected_on = payload.inspected_on or date.today()
        detail.inspection_score = payload.inspection_score
    db.add(detail)
    db.flush()
    docs = list(payload.documents or [])
    if payload.licence_due and not any((d.kind or "") == "licence" for d in docs):
        db.add(CarDocument(product_id=prod.id, kind="licence", expires_on=payload.licence_due))
    for d in docs:
        db.add(CarDocument(product_id=prod.id, kind=(d.kind or "licence"), number=d.number,
                           issued_on=d.issued_on, expires_on=d.expires_on, note=d.note))
    if payload.photo:
        db.add(CarPhoto(product_id=prod.id, image=payload.photo, position=0, is_primary=True))
    if post_purchase and (payload.purchase_price or 0) > 0:
        _post_purchase(db, prod, detail, variant, user, float(payload.purchase_price),
                       pay_code, detail.purchase_date or date.today(),
                       splits=payload.payments)
    log_audit(db, user=user, action="create", entity="car", entity_id=str(prod.id),
              after={"name": name, "vin": detail.chassis_no, "status": detail.status})
    _audit_car(db, user, "create", prod.id, after={"name": prod.name, "status": _canon_status(detail.status)})
    return {"product_id": prod.id, "code": prod.code, "name": prod.name,
            "variant_id": variant.id, "barcode": variant.barcode}


@router.get("/vehicles/{product_id}")
def car_file(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """ملف العربية كامل: البيانات + الصور + التكلفة الحقيقية + الربح المتوقع + الحجز."""
    prod = db.get(Product, product_id)
    detail = _row(db, product_id)
    if prod is None or detail is None:
        raise HTTPException(404, "ملف العربية مش موجود")
    return _file_payload(db, detail, prod)


@router.get("/statuses")
def statuses(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """الحالات المقترحة + أي حالة كتبها هو قبل كده، عشان يقدر يضيف حالته من غير ما يتقيد."""
    # الشرائح من المجموعة القانونية بس: مفيش شريحة بتظهر من قيمة متخزّنة،
    # فأي قيمة قديمة أو إنجليزية بتتحوّل للحالة القانونية وما بتعملش شريحة زيادة.
    return {"statuses": [{"value": k, "label": v, "next": list(TRANSITIONS.get(k, ()))}
                         for k, v in STATUS_SUGGESTIONS]}


SUGGEST_FIELDS = {"brand": "brand_text", "model": "model", "trim": "trim", "color": "color_text",
                  "fuel": "fuel", "gearbox": "gearbox", "branch": "branch"}


@router.get("/suggestions")
def suggestions(field: str, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """القيم اللي اتكتبت قبل كده في خانة من خانات العربية — اقتراحات بس، والكتابة الحرة مسموحة."""
    col = SUGGEST_FIELDS.get(field)
    if col is None:
        raise HTTPException(400, "الخانة دي مش من خانات العربية")
    attr = getattr(CarDetail, col)
    rows = db.scalars(select(attr).where(attr.is_not(None), attr != "").distinct().limit(200)).all()
    return {"field": field, "values": sorted({str(v).strip() for v in rows if v and str(v).strip()})}


class PhotoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image: str


@router.post("/vehicles/{product_id}/photos", status_code=201)
def add_photo(product_id: int, payload: PhotoIn, db: Session = Depends(get_db),
              user: User = Depends(UPDATE)):
    """صورة للعربية (data URL صغيرة زي صورة الصنف). أول صورة بتبقى الرئيسية لوحدها."""
    if db.get(Product, product_id) is None:
        raise HTTPException(404, "الصنف مش موجود")
    count = db.scalar(select(func.count(CarPhoto.id)).where(CarPhoto.product_id == product_id)) or 0
    row = CarPhoto(product_id=product_id, image=payload.image, position=int(count),
                   is_primary=(count == 0))
    db.add(row)
    _audit_car(db, user, "photo", product_id, after={"photos": int(count) + 1})
    db.commit()
    return {"id": row.id, "is_primary": bool(row.is_primary)}


@router.put("/photos/{photo_id}")
def replace_photo(photo_id: int, payload: PhotoIn, db: Session = Depends(get_db),
                  user: User = Depends(UPDATE)):
    """قص/استبدال صورة موجودة — نفس الصف، مفيش صورة زيادة بتتكرر."""
    row = db.get(CarPhoto, photo_id)
    if row is None:
        raise HTTPException(404, "الصورة مش موجودة")
    row.image = payload.image
    _audit_car(db, user, "photo_edit", row.product_id, after={"photo": row.id})
    db.commit()
    return {"id": row.id, "is_primary": bool(row.is_primary)}


@router.delete("/photos/{photo_id}")
def del_photo(photo_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    row = db.get(CarPhoto, photo_id)
    if row is None:
        raise HTTPException(404, "الصورة مش موجودة")
    product_id, was_primary = row.product_id, row.is_primary
    db.delete(row)
    db.flush()
    if was_primary:
        nxt = db.scalar(select(CarPhoto).where(CarPhoto.product_id == product_id)
                        .order_by(CarPhoto.position, CarPhoto.id))
        if nxt is not None:
            nxt.is_primary = True
    _audit_car(db, user, "photo_remove", product_id)
    db.commit()
    return {"deleted": photo_id}


@router.post("/photos/{photo_id}/primary")
def set_primary_photo(photo_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    row = db.get(CarPhoto, photo_id)
    if row is None:
        raise HTTPException(404, "الصورة مش موجودة")
    for other in db.scalars(select(CarPhoto).where(CarPhoto.product_id == row.product_id)).all():
        other.is_primary = other.id == row.id
    _audit_car(db, user, "photo_primary", row.product_id, after={"photo": row.id})
    db.commit()
    return {"id": row.id, "is_primary": True}

# ---------------------------------------------------------------- بيع العربية
def _ensure_account(db: Session, company_id: int, code: str, name_ar: str, name_en: str,
                    type_: str):
    """حسابات المعرض (2200 مقدمات، 1320 عربيات مستعملة) بتتعمل مع بروفايل نشاط العربيات —
    وبنضمنها هنا كمان عشان الحجز والاستبدال مايفشلوش على تركيب لسه مااختارش النشاط."""
    from app.models import Account
    acc = db.scalar(select(Account).where(Account.company_id == company_id, Account.code == code))
    if acc is None:
        acc = Account(company_id=company_id, code=code, name_ar=name_ar, name_en=name_en,
                      type=type_, normal_side="credit" if type_ in ("liability", "equity", "revenue") else "debit")
        db.add(acc)
        db.flush()
    return acc


def _ensure_deposit_account(db: Session, company_id: int):
    return _ensure_account(db, company_id, "2200", "مقدمات حجز", "Reservation deposits", "liability")


def _deposit_method(db: Session, company_id: int):
    """طريقة دفع «عربون حجز» بترحّل على 2200: العربي�� اللي دفع عربون قبل كده مبيتحسبش
    تحصيل كاش تاني وقت البيع — الالتزام بيتقفل والإيراد بيتسجل كامل."""
    from app.models import Account, PaymentMethod
    row = db.scalar(select(PaymentMethod).where(PaymentMethod.company_id == company_id,
                                                PaymentMethod.code == "deposit"))
    if row is not None:
        return row
    acc = _ensure_deposit_account(db, company_id)
    row = PaymentMethod(company_id=company_id, code="deposit", name_ar="عربون حجز",
                        name_en="Reservation deposit", account_id=acc.id)
    db.add(row)
    db.flush()
    return row


class TradeInIn(BaseModel):
    """عربية العميل الداخلة في الصفقة: إما مسجلة عندنا (product_id) أو بتتسجل هنا بقيمتها.

    value = الجزء اللي بيسدد الفاتورة (محدود بثمن عربية المعرض — مسار البيع ما بيقبلش أكبر من الثمن).
    stock_value = قيمة العربية الحقيقية لما تكون أغلى من عربية المعرض: العربية بتدخل المخزن
    بتكلفتها الحقيقية، والزيادة بتفضل رصيد للعميل — مش تتخصم من تكلفتها.
    """
    model_config = ConfigDict(extra="forbid")
    product_id: int | None = None
    value: float
    stock_value: float | None = None   # القيمة الحقيقية للمخزون (افتراضي = value)
    brand: str | None = None
    model: str | None = None
    model_year: int | None = None
    vin: str | None = None
    plate_no: str | None = None
    color: str | None = None
    odometer_km: float | None = None
    notes: str | None = None


class BuyerIn(BaseModel):
    """بيانات المشتري في عقد البيع — كلها اختيارية، واللي يتكتب بس هو اللي بيطبع."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    national_id: str | None = None
    address: str | None = None
    phone: str | None = None


class ExtraFieldIn(BaseModel):
    """خانة زيادة في العقد: اسم وأي قيمة. مفيش قايمة ثابتة — اللي يكتبه بيتحفظ ويتطبع."""
    model_config = ConfigDict(extra="forbid")
    label: str = ""
    value: str = ""


class SellIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sale_price: float
    method_code: str = "cash"
    customer_id: int | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    warehouse_id: int | None = None
    note: str | None = None
    apply_deposit: bool = True      # يخصم العربون المحصّل من سعر البيع
    # شاشة البيع بمراحلها بتبعت المدفوعات نفسها (أكتر من وسيلة في نفس الصفقة).
    # لو موجودة، هي اللي بتبني التحصيل بدل طريقة واحدة؛ ولو فاضية، السلوك القديم زي ما هو.
    payments: list[dict] | None = None
    # آجل: الباقي مديونية على العميل (1200). من غير العلامة دي، بيعة بمدفوعات أقل من السعر
    # كانت بتتحول لتحصيل نقدي كامل (لأن قايمة المدفوعات الفاضية معناها «دفع كله كاش»).
    rest_on_credit: bool = False
    tradein: TradeInIn | None = None
    buyer: BuyerIn | None = None            # بيانات العقد
    extras: list[ExtraFieldIn] = []          # خانات العقد الزيادة (كلها اختيارية)
    # البياع: لو الشاشة بعتت موظف محدد يكسب، وإلا المستخدم اللي داخل (الافتراضي في السيرفر)
    salesperson_id: int | None = None


def _sold_invoice(db: Session, variant_id: int):
    """فاتورة البيع القائمة على العربية دي — وبتتجاهل الفاتورة اللي اترجعت بالكامل.

    العربية اللي اتعمل عليها مرتجع بيع كامل بترجع المخزن، فلازم تبقى قابلة للبيع تاني؛
    من غير ده كانت بتفضل «مباعة» للأبد ومش بتظهر في بيع عربية ولا في اختيار الاستبدال.
    """
    from app.models import SalesInvoice, SalesReturn, SalesReturnLine
    inv = db.scalar(select(SalesInvoice).join(SalesInvoiceLine, SalesInvoiceLine.invoice_id == SalesInvoice.id)
                    .where(SalesInvoiceLine.variant_id == variant_id,
                           SalesInvoice.status == "posted")
                    .order_by(SalesInvoice.id.desc()))
    if inv is None:
        return None
    lines = db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id)).all()
    if not lines:
        return inv
    for ln in lines:
        qty = Decimal(str(ln.qty or 0))
        back = db.scalar(select(func.coalesce(func.sum(SalesReturnLine.qty), 0))
                         .join(SalesReturn, SalesReturn.id == SalesReturnLine.return_id)
                         .where(SalesReturnLine.invoice_line_id == ln.id)) or 0
        if Decimal(str(back)) < qty:
            return inv
    return None   # كل سطور الفاتورة اترجعت — العربية مش متباعة



def _customer_for(db: Session, company_id: int, name: str | None, phone: str | None, customer_id: int | None):
    """عميل الصفقة: موجود بالرقم أو بالاسم، وإلا بيتعمل — لأن فرق الاستبدال مديونية عليه لحد
    ما عربيته تدخل المخزن."""
    from app.models import Customer
    if customer_id:
        return db.get(Customer, customer_id)
    if not (name or "").strip():
        return None
    row = db.scalar(select(Customer).where(Customer.company_id == company_id,
                                           func.lower(Customer.name) == name.strip().lower()).limit(1))
    if row is not None:
        if phone and not row.phone:
            row.phone = phone
        return row
    n = (db.scalar(select(func.count(Customer.id)).where(Customer.company_id == company_id)) or 0) + 1
    code = f"CU{n:04d}"
    while db.scalar(select(Customer.id).where(Customer.company_id == company_id, Customer.code == code)):
        n += 1
        code = f"CU{n:04d}"
    row = Customer(company_id=company_id, code=code, name=name.strip(), phone=phone)
    db.add(row)
    db.flush()
    return row


def _take_tradein(db: Session, user: User, sold_prod: Product, invoice_id: int,
                  trade: "TradeInIn", customer) -> dict:
    """عربية العميل بتدخل المخزن بتقييمها، والفرق اللي عليه بيتسدد بعربيته مش بكاش.

    القيد: مدين 1320 عربيات مستعملة / دائن 1200 العميل — فالمديونية اللي الفاتورة سابتها بتتقفل،
    والعربية بتبقى أصل في المخزن بتكلفتها الحقيقية (تقييمها) عشان ربح بيعها بعد كده يطلع صح.
    """
    from app.models import Company
    from app.services import stock as _stock
    from app.services.ledger import Line, post_entry, seed_ledger
    if trade.value <= 0:
        raise HTTPException(400, "اكتب تقييم عربية العميل")
    # العربية بتدخل المخزن بقيمتها الحقيقية: لو أغلى من عربية المعرض، الزيادة مش بتتخصم من تكلفتها
    # (وإلا ربحها لما تتباع يطلع مبالغ فيه، والرصيد اللي للعميل ما يبانش في ١٢٠٠).
    real_value = float(trade.stock_value) if trade.stock_value and trade.stock_value > 0 else float(trade.value)
    if trade.product_id:
        prod = db.get(Product, trade.product_id)
        if prod is None:
            raise HTTPException(404, "عربية الاستبدال مش موجودة")
        if prod.id == sold_prod.id:
            raise HTTPException(400, "مش ممكن تستبدل العربية بنفسها")
        detail = _row(db, prod.id)
        if detail is not None and detail.status == "sold":
            raise HTTPException(409, "عربية العميل دي متباعة قبل كده — مش بتدخل المخزن تاني")
    else:
        if not (trade.brand or "").strip() or not (trade.model or "").strip():
            raise HTTPException(400, "اكتب ماركة وموديل عربية العميل")
        created = _register_car(db, user, CarCreateIn(
            brand=trade.brand, model=trade.model, model_year=trade.model_year,
            vin=trade.vin, plate_no=trade.plate_no, color=trade.color,
            odometer_km=trade.odometer_km, notes=trade.notes, status="ready",
            purchase_price=trade.value, asking_price=None), post_purchase=False)
        prod = db.get(Product, created["product_id"])
        detail = _row(db, prod.id)
    variant = _first_variant(db, prod.id)
    wh = _default_warehouse(db, sold_prod.company_id)
    received = db.scalar(select(func.coalesce(func.sum(StockMove.qty), 0))
                         .where(StockMove.variant_id == variant.id)) or 0
    if float(received) <= 0:
        # مفيش عربية تتسجل في المخزن مرتين: لو الوحدة موجودة أصلاً، بنكتفي بالقيمة والتقييم
        _stock.apply_move(db, wh, variant, "receive", 1, user, "استبدال — عربية العميل")
        _stock.add_cost_pool(db, variant.id, 1, real_value)
    else:
        _stock.add_cost_value(db, variant.id, real_value)
    if detail is not None:
        detail.status = "ready"
        detail.purchase_price = real_value
    seed_ledger(db, db.get(Company, sold_prod.company_id))
    _ensure_account(db, sold_prod.company_id, "1320", "عربيات مستعملة", "Used cars", "asset")
    # سطر 1200 لازم يتحمل اسم العميل، وإلا التسوية بتتسجل في الهوا وبتبان كأن العميل
    # لسه مديون بالعربية كلها (الفاتورة بتحمّل 1200 عليه باسمه، والتسوية من غير اسم).
    post_entry(db, company_id=sold_prod.company_id, entry_date=date.today(),
               source_type="cars_tradein", source_id=invoice_id,
               lines=[Line("1320", debit=real_value, memo="عربية مستعملة داخلة في صفقة"),
                      Line("1200", credit=real_value, customer_id=(customer.id if customer is not None else None),
                           memo="تسوية مديونية العميل بعربيته")],
               memo=f"استبدال — {prod.name}", user_id=getattr(user, "id", None))
    # CarTradeIn.amount = الجزء اللي قفل الفاتورة (value)، مش قيمة العربية كلها — الشاشات
    # بتقرا منه «قد إيه من الفاتورة اتسدد باستبدال».
    db.add(CarTradeIn(sale_invoice_id=invoice_id, tradein_product_id=prod.id,
                      sold_product_id=sold_prod.id,
                      customer_name=(customer.name if customer is not None else None),
                      amount=trade.value))
    return {"product_id": prod.id, "name": prod.name, "value": round(float(trade.value), 2),
            "stock_value": round(real_value, 2)}


# ---------------------------------------------------------------- عقد بيع العربية
# البيع بيتسجل على عقد: بيانات المشتري والعربية والشروط وخانات زيادة حرة.
# الفلوس ما اتغيرتش: الفاتورة والقيد والترحيل زي ما هما بالحرف.
def _contract_number(db: Session) -> str:
    n = (db.scalar(select(func.count(CarSaleContract.id))) or 0) + 1
    while db.scalar(select(CarSaleContract.id).where(CarSaleContract.number == f"عقد-{n:05d}")):
        n += 1
    return f"عقد-{n:05d}"


def _extras_json(extras) -> str | None:
    """الخانات الحرة: بنحفظ اللي اتكتب بس. الخانة الفاضية مش بتتحفظ ومش بتطبع."""
    rows = []
    for e in extras or []:
        label = (getattr(e, "label", "") or "").strip()
        value = (getattr(e, "value", "") or "").strip()
        if value:
            rows.append({"label": label or "بند إضافي", "value": value})
    return json.dumps(rows, ensure_ascii=False) if rows else None


def _extras_list(raw: str | None) -> list[dict]:
    try:
        rows = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    return [r for r in rows if isinstance(r, dict) and (r.get("value") or "").strip()]


def _contract_settlement(db: Session, invoice_id: int | None) -> dict | None:
    """فلوس العقد من الفاتورة نفسها: المدفوع والاستبدال والمتبقي وطريقة الدفع الحقيقية.

    الورقة كانت بتطبع «المدفوع نقدًا = السعر كله» و«طريقة الدفع: نقدي» على بيعة آجلة،
    لأن العقد كان بياخد طريقة الدفع من الشاشة مش من الفاتورة. العقد بيتوقع — فلازم يطابق الفاتورة.
    """
    from app.models import SalesInvoice, SalesPayment, SalesReturn
    from app.services.tradein import settled_for
    if not invoice_id:
        return None
    inv = db.get(SalesInvoice, invoice_id)
    if inv is None:
        return None
    paid = float(db.scalar(select(func.coalesce(func.sum(SalesPayment.amount), 0))
                           .where(SalesPayment.invoice_id == inv.id)) or 0)
    back = float(db.scalar(select(func.coalesce(func.sum(func.coalesce(SalesReturn.cash_refunded, 0)), 0))
                           .where(SalesReturn.invoice_id == inv.id)) or 0)
    credited = float(db.scalar(select(func.coalesce(
        func.sum(SalesReturn.refund_total - func.coalesce(SalesReturn.cash_refunded, 0)), 0))
        .where(SalesReturn.invoice_id == inv.id)) or 0)
    tradein = float(settled_for(db, inv.id))
    total = float(inv.total or 0)
    remaining = max(0.0, round(total - paid - credited - tradein, 2))
    last = db.scalar(select(SalesPayment).where(SalesPayment.invoice_id == inv.id)
                     .order_by(SalesPayment.id.desc()))
    method = None
    if last is not None and last.method_id:
        from app.models import PaymentMethod
        pm = db.get(PaymentMethod, last.method_id)
        method = pm.code if pm is not None else None
    return {"invoice": inv.number, "total": total, "cash_paid": round(paid - back, 2),
            "tradein": tradein, "remaining": remaining,
            # آجل = لسه عليه فلوس، مش «نقدي» لأن الشاشة كانت مفتوحة على كاش
            "method_code": ("credit" if remaining > 0.005 else (method or "cash"))}


def _make_sale_contract(db: Session, prod: Product, detail: CarDetail | None, payload: "SellIn",
                        invoice_id: int | None, user, status_before: str | None = None) -> CarSaleContract:
    """عقد البيع: صورة من بيانات العربية وقت البيع + اللي المشتري كتبه.

    عقد واحد لكل فاتورة: اللي بيتعمل وقت ترحيل الفاتورة (car_sold_from_invoice) بيتحدّث
    بدل ما يتعمل عقد تاني — الصفقة كانت بتطلع بعقدين واللي بيطبع هو التاني.
    """
    buyer = payload.buyer
    _settle = _contract_settlement(db, invoice_id) or {}
    row = db.scalar(select(CarSaleContract).where(CarSaleContract.sale_invoice_id == invoice_id,
                                                  CarSaleContract.product_id == prod.id)) if invoice_id else None
    if row is None:
        row = CarSaleContract(number=_contract_number(db), product_id=prod.id, sale_invoice_id=invoice_id,
                              issued_on=date.today())
        db.add(row)
    row.issued_on = date.today()
    row.buyer_name = ((buyer.name if buyer else None) or payload.customer_name or None)
    row.buyer_national_id = ((buyer.national_id if buyer else None) or None)
    row.buyer_address = ((buyer.address if buyer else None) or None)
    row.buyer_phone = ((buyer.phone if buyer else None) or payload.customer_phone or None)
    row.car_make = (getattr(detail, "brand_text", None) or None)
    row.car_model = (getattr(detail, "model", None) or None)
    row.car_year = (getattr(detail, "model_year", None) or None)
    row.car_color = (getattr(detail, "color_text", None) or None)
    row.car_chassis = (getattr(detail, "chassis_no", None) or None)
    row.car_engine = (getattr(detail, "engine_no", None) or None)
    row.car_plate = (getattr(detail, "plate_no", None) or None)
    row.car_code = (prod.code or None)
    row.price = float(_settle.get("total") or payload.sale_price or 0)
    row.deposit = float(_settle.get("cash_paid") or 0)
    row.tradein_value = float(_settle.get("tradein") or (payload.tradein.value if payload.tradein else 0))
    row.method_code = _settle.get("method_code") or (payload.method_code or "cash")
    row.extras = _extras_json(payload.extras)
    row.note = (payload.note or None)
    row.status_before = status_before
    row.created_by_id = getattr(user, "id", None)
    db.flush()
    return row


DEFAULT_TERMS = [
    "أقر الطرفان بصحة البيانات المذكورة في هذا العقد وبأنها مطابقة للواقع.",
    "المشتري عاين السيارة معاينة تامة وقبلها بحالتها الظاهرة وقت التوقيع.",
    "الثمن المتفق عليه هو المذكور أعلاه، ولا يحق لأي طرف المطالبة بزيادة أو تخفيض بعد التوقيع.",
    "السيارة مسجلة باسم المشتري بعد سداد كامل الثمن، ونقل الملكية على نفقة المشتري.",
    "أي نزاع بين الطرفين يحل وديًا، وإلا فالمحكمة المختصة.",
]


def _terms_text(row) -> list[str]:
    """سطور شروط العقد: المحفوظ على العقد، وإلا الشروط الافتراضية."""
    raw = getattr(row, "terms_text", None)
    if raw:
        try:
            import json as _json
            data = _json.loads(raw)
            if isinstance(data, list):
                return [str(x) for x in data if str(x).strip()]
        except Exception:
            pass
    return list(DEFAULT_TERMS)


def _contract_out(row: CarSaleContract, db: Session | None = None) -> dict:
    settle = _contract_settlement(db, row.sale_invoice_id) if db is not None else None
    # اسم الموظف اللي البيعة بتتحسب عليه — بيتطبع فوق سطر توقيع البائع
    _seller_name = None
    if db is not None and row.sale_invoice_id:
        from app.models import SalesInvoice as _SI
        from app.services import salesperson as _sp
        _inv = db.get(_SI, row.sale_invoice_id)
        if _inv is not None:
            _seller_name = _sp.name_for(db, getattr(_inv, "salesperson_id", None),
                                        getattr(_inv, "salesperson_name", None),
                                        getattr(_inv, "created_by_id", None))
    if not _seller_name and getattr(row, "created_by_id", None):
        from app.services import salesperson as _sp
        _seller_name = _sp.name_for(db, None, None, row.created_by_id)
    return {
        "id": row.id, "number": row.number, "product_id": row.product_id,
        "salesperson": _seller_name,
        "sale_invoice_id": row.sale_invoice_id, "plan_id": row.plan_id,
        "issued_on": row.issued_on.isoformat() if row.issued_on else None,
        "buyer": {"name": row.buyer_name, "national_id": row.buyer_national_id,
                  "address": row.buyer_address, "phone": row.buyer_phone},
        "car": {"make": row.car_make, "model": row.car_model, "year": row.car_year,
                "color": row.car_color, "chassis": row.car_chassis, "engine": row.car_engine,
                "plate": row.car_plate, "code": row.car_code},
        "terms": {"price": float(row.price or 0), "deposit": float(row.deposit or 0),
                  "tradein_value": float(row.tradein_value or 0), "method_code": row.method_code,
                  "months": row.months, "interest_amount": (float(row.interest_amount)
                                                            if row.interest_amount is not None else None),
                  "total_payable": (float(row.total_payable) if row.total_payable is not None else None)},
        # فلوس العقد من الفاتورة: المدفوع والاستبدال والمتبقي وطريقة الدفع الحقيقية
        "settlement": settle,
        "extras": _extras_list(row.extras), "note": row.note,
        "terms_text": _terms_text(row),
        "voided_on": row.voided_on.isoformat() if row.voided_on else None,
    }


def car_sold_from_invoice(db: Session, invoice, user) -> None:
    """أي بيع فيه عربية بيقفل العربية: الحالة «مباعة» وعقد بيع بيتعمل للفاتورة.

    شاشة الكاشير بتبيع بمسح الباركود، ومن غير ده العربية تفضل «تحت الشراء» وهي متباعة.
    """
    from app.models import SalesInvoiceLine as _Line
    lines = db.scalars(select(_Line).where(_Line.invoice_id == invoice.id)).all()
    for line in lines:
        variant = db.get(ProductVariant, line.variant_id)
        if variant is None:
            continue
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == variant.product_id))
        if detail is None:
            continue                       # صنف عادي، مش عربية
        prod = db.get(Product, variant.product_id)
        if prod is None or detail.status == "sold":
            continue
        already = db.scalar(select(CarSaleContract).where(CarSaleContract.sale_invoice_id == invoice.id,
                                                          CarSaleContract.product_id == prod.id))
        status_before = detail.status
        detail.status = "sold"
        if already is not None:
            continue
        buyer_name = getattr(invoice, "customer_name", None)
        # صفقة العربية بتاخد نفس البياع اللي على الفاتورة — الفلتر في أرباح العربيات بيقراها
        from app.models import CarDeal as _CarDeal
        deal = db.scalar(select(_CarDeal).where(_CarDeal.product_id == prod.id,
                                                _CarDeal.invoice_id == invoice.id))
        if deal is not None and not getattr(deal, "salesperson_id", None):
            from app.services import salesperson as _sp
            deal.salesperson_id = _sp.effective_id(getattr(invoice, "salesperson_id", None),
                                                   getattr(invoice, "created_by_id", None))
            if not (deal.salesperson or "").strip():
                deal.salesperson = _sp.name_for(db, getattr(invoice, "salesperson_id", None),
                                                getattr(invoice, "salesperson_name", None),
                                                getattr(invoice, "created_by_id", None))
        contract = CarSaleContract(
            number=_contract_number(db), product_id=prod.id, sale_invoice_id=invoice.id,
            issued_on=date.today(), buyer_name=buyer_name,
            buyer_phone=(getattr(invoice, "customer_phone", None) or None),
            car_make=(getattr(detail, "brand_text", None) or None),
            car_model=(getattr(detail, "model", None) or None),
            car_year=(getattr(detail, "model_year", None) or None),
            car_color=(getattr(detail, "color_text", None) or None),
            car_chassis=(getattr(detail, "chassis_no", None) or None),
            car_engine=(getattr(detail, "engine_no", None) or None),
            car_plate=(getattr(detail, "plate_no", None) or None),
            car_code=(prod.code or None),
            price=float(line.line_total or 0), method_code=None,
            status_before=status_before, created_by_id=getattr(user, "id", None),
        )
        db.add(contract)
        db.flush()


@router.get("/sale-contracts")
def list_sale_contracts(product_id: int | None = None, limit: int = 200,
                        db: Session = Depends(get_db), user: User = Depends(VIEW)):
    q = select(CarSaleContract).order_by(CarSaleContract.id.desc()).limit(min(max(limit, 1), 500))
    if product_id is not None:
        q = q.where(CarSaleContract.product_id == product_id)
    rows = db.scalars(q).all()
    return {"contracts": [{"id": r.id, "number": r.number, "product_id": r.product_id,
                           "sale_invoice_id": r.sale_invoice_id,
                           "issued_on": r.issued_on.isoformat() if r.issued_on else None,
                           "buyer_name": r.buyer_name, "price": float(r.price or 0)} for r in rows]}


@router.get("/sale-contracts/by-invoice/{invoice_id}")
def sale_contract_of_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """عقد البيع اللي ورا فاتورة معينة — عشان شاشة الفواتير تعيد طباعة العقد مش الفاتورة."""
    row = db.scalar(select(CarSaleContract).where(CarSaleContract.sale_invoice_id == invoice_id)
                    .order_by(CarSaleContract.id.desc()))
    if row is None:
        raise HTTPException(404, "مفيش عقد على الفاتورة دي")
    return {"id": row.id, "number": row.number}


@router.get("/sale-contracts/{contract_id}")
def get_sale_contract(contract_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    row = db.get(CarSaleContract, contract_id)
    if row is None:
        raise HTTPException(404, "العقد مش موجود")
    out = _contract_out(row, db)
    plan = db.get(CarInstallmentPlan, row.plan_id) if row.plan_id else None
    if plan is not None:
        parts = db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == plan.id)
                           .order_by(CarInstallmentPart.due_on)).all()
        out["plan"] = {"id": plan.id, "months": plan.months, "total_payable": float(plan.total_payable or 0),
                       "interest_amount": float(plan.interest_amount or 0),
                       "down_payment": float(plan.down_payment or 0),
                       "parts": [{"due_on": p.due_on.isoformat(), "amount": float(p.amount),
                                  "paid_on": p.paid_on.isoformat() if p.paid_on else None} for p in parts]}
    return out


class ContractEditIn(BaseModel):
    """تعديل بيانات العقد بعد البيع: المشتري، الخانات الحرة، والملاحظة. الأرقام مش بتتعدل هنا."""
    model_config = ConfigDict(extra="forbid")
    buyer: BuyerIn | None = None
    extras: list[ExtraFieldIn] | None = None
    note: str | None = None
    terms_text: list[str] | None = None


@router.patch("/sale-contracts/{contract_id}")
def edit_sale_contract(contract_id: int, payload: ContractEditIn, db: Session = Depends(get_db),
                       user: User = Depends(UPDATE)):
    row = db.get(CarSaleContract, contract_id)
    if row is None:
        raise HTTPException(404, "العقد مش موجود")
    if payload.terms_text is not None:
        import json as _json
        row.terms_text = _json.dumps([s.strip() for s in payload.terms_text if (s or "").strip()], ensure_ascii=False)
    if payload.buyer is not None:
        b = payload.buyer
        if b.name is not None:
            row.buyer_name = b.name.strip() or None
        if b.national_id is not None:
            row.buyer_national_id = b.national_id.strip() or None
        if b.address is not None:
            row.buyer_address = b.address.strip() or None
        if b.phone is not None:
            row.buyer_phone = b.phone.strip() or None
    if payload.extras is not None:
        row.extras = _extras_json(payload.extras)
    if payload.note is not None:
        row.note = payload.note.strip() or None
    _audit_car(db, user, "sale_contract_edit", row.product_id, after={"contract": row.id})
    db.commit()
    return _contract_out(row, db)


@router.post("/vehicles/{product_id}/sell", status_code=201)
def sell_car(product_id: int, payload: SellIn, request: Request, db: Session = Depends(get_db),
             user: User = Depends(UPDATE)):
    """بيع العربية: فاتورة بيع حقيقية (مخزون + إيراد + تكلفة) والحالة «مباعة» في نفس العملية.

    العربية متتباعش مرتين: الحالة أو فاتورة قائمة بتمنع البيع. والربح الفعلي بيتقاس على التكلفة
    اللي الفاتورة سحبتها من المخزون — يعني شاملة أي صيانة أو مصاريف اتحطت على العربية قبل البيع.
    """
    from app.api import sales as sales_api
    from app.models import SalesInvoice
    from app.schemas.sales import InvoiceCreate, SaleLineIn, TenderIn
    prod = db.get(Product, product_id)
    detail = _row(db, product_id)
    if prod is None or detail is None:
        raise HTTPException(404, "ملف العربية مش موجود")
    variant = _first_variant(db, product_id)
    if variant is None:
        raise HTTPException(400, "العربية ملهاش صنف في المخزون")
    if payload.sale_price <= 0:
        raise HTTPException(400, "اكتب سعر البيع")
    if detail.status == "sold" or _sold_invoice(db, variant.id) is not None:
        raise HTTPException(409, "العربية دي متباعة بالفعل — مش بتتباع مرتين")
    # عربية عليها حجز نشط: تتباع لصاحب الحجز (والعربون بيتخصم)، وتترفض لأي حد تاني باسمه
    _held = _active_reservation(db, product_id)
    if (detail.status or "") == "reserved" and _held is not None:
        if not (payload.customer_name or "").strip():
            raise HTTPException(422, f"العربية عليها حجز لـ{_held.customer_name} — اكتب اسم المشتري أو الغِ الحجز الأول")
        if _name_key(payload.customer_name) != _name_key(_held.customer_name):
            raise HTTPException(422, f"العربية عليها حجز لـ{_held.customer_name} — الغِ الحجز الأول")
        detail.status = "ready"     # نفس عميل الحجز: البيع يعدي والحجز يبقى متمم تحت
    _sale_guard(db, detail)
    from app.models import Warehouse
    wh = db.get(Warehouse, payload.warehouse_id) if payload.warehouse_id else _default_warehouse(db, prod.company_id)
    if wh is None:
        raise HTTPException(400, "مفيش مخزن — اعمل مخزن الأول")
    deposit = 0.0
    res = _active_reservation(db, product_id)
    if res is not None and payload.apply_deposit:
        deposit = float(res.amount or 0)
    trade_value = float(payload.tradein.value) if payload.tradein else 0.0
    if deposit >= payload.sale_price:
        raise HTTPException(400, "العربون أكبر من سعر البيع — عدّل السعر")
    # الاستبدال شغال من غير عميل محفوظ: بنعمل عميل للصفقة (زي أي بيع آجل) عشان الفرق
    # يبقى على حسابه بدل ما الصفقة تترفض. عربية العميل أغلى من عربيتنا = هو اللي ليه فلوس.
    customer_name = payload.customer_name
    if payload.tradein is not None and not (customer_name or "").strip():
        customer_name = "عميل استبدال" + (f" — {payload.tradein.plate_no}" if payload.tradein.plate_no else "")
    customer = _customer_for(db, prod.company_id, customer_name, payload.customer_phone,
                             payload.customer_id)
    tenders = []
    if payload.payments:
        for row in payload.payments:
            code = str((row or {}).get("method_code") or "cash")
            amt = round(float((row or {}).get("amount") or 0), 2)
            if amt > 0:
                tenders.append(TenderIn(method_code=code, amount=amt))
        # العربون جزء من السداد: بيتضاف كدفعة على حساب 2200 حتى لو المستخدم كتب الدفعات بإيده.
        # والمطلوب دلوقتي = السعر − العربون، فأي زيادة في الدفعات المكتوبة بتتقلّص بدل ما الصفقة تترفض.
        if deposit > 0:
            _deposit_method(db, prod.company_id)
            want = round(float(payload.sale_price) - deposit, 2)
            have = round(sum(float(t.amount) for t in tenders), 2)
            if have > want:
                left = round(have - want, 2)
                for t in reversed(tenders):
                    cut = min(left, float(t.amount))
                    t.amount = round(float(t.amount) - cut, 2)
                    left = round(left - cut, 2)
                    if left <= 0:
                        break
                tenders = [t for t in tenders if float(t.amount) > 0]
            tenders.insert(0, TenderIn(method_code="deposit", amount=deposit))
        cash_part = round(sum(float(t.amount) for t in tenders), 2)
    else:
        if deposit > 0:
            _deposit_method(db, prod.company_id)   # حساب 2200 لازم يكون موجود بس لما فيه عربون بنخصمه
            tenders.append(TenderIn(method_code="deposit", amount=deposit))
        cash_part = round(max(payload.sale_price - deposit - trade_value, 0), 2)
        if payload.rest_on_credit:
            cash_part = 0.0          # الباقي على حساب العميل، مش كاش
        if cash_part > 0:
            tenders.append(TenderIn(method_code=payload.method_code or "cash", amount=cash_part))
    data = InvoiceCreate(warehouse_id=wh.id,
                         salesperson_id=payload.salesperson_id,
                         customer_id=(customer.id if customer is not None else None),
                         customer_name=customer_name or (customer.name if customer is not None else None),
                         note=payload.note or f"بيع عربية — {prod.name}",
                         payments=tenders,
                         lines=[SaleLineIn(variant_id=variant.id, qty=1, unit_price=payload.sale_price)])
    trade_out = None
    real_commit = db.commit
    db.commit = db.flush  # type: ignore[method-assign]  # commit واحد في الآخر
    try:
        inv = sales_api.post_invoice(data, request, db, user, idempotency_key=None)
        if payload.tradein is not None:
            trade_out = _take_tradein(db, user, prod, getattr(inv, "id", 0), payload.tradein, customer)
        status_before = detail.status
        detail.status = "sold"
        contract = _make_sale_contract(db, prod, detail, payload, getattr(inv, "id", None), user,
                                       status_before=status_before)
        for old in db.scalars(select(CarReservation).where(CarReservation.product_id == product_id,
                                                           CarReservation.status == "active")).all():
            old.status = "done"
        _audit_car(db, user, "sell", product_id,
                   after={"invoice": getattr(inv, "number", None), "price": float(payload.sale_price),
                          "deposit_used": deposit, "tradein": trade_out})
    except BaseException:
        db.commit = real_commit  # type: ignore[method-assign]
        db.rollback()
        raise
    db.commit = real_commit  # type: ignore[method-assign]
    db.commit()
    line = db.scalar(select(SalesInvoiceLine).where(SalesInvoiceLine.variant_id == variant.id)
                     .order_by(SalesInvoiceLine.id.desc()))
    cost = float((line.unit_cost or 0) * (line.costed_qty or 0)) if line is not None else 0.0
    commission = float(detail.commission_amount or 0)
    return {"invoice_id": getattr(inv, "id", None), "number": getattr(inv, "number", None),
            "contract_id": contract.id, "contract_number": contract.number,
            "sale_price": float(payload.sale_price), "deposit_used": deposit,
            "tradein": trade_out, "cash_received": cash_part,
            "cost": round(cost, 2), "commission": commission,
            "profit": round(float(payload.sale_price) - cost - commission, 2)}


# ---------------------------------------------------------------- الفحص وأوامر الشغل
class JobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "work"                 # inspection | work
    title: str
    vendor: str | None = None
    opened_on: date | None = None
    odometer_km: float | None = None
    notes: str | None = None


class JobLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    amount: float
    paid_from: str = "1000"
    capitalised: bool = True           # على تكلفة العربية (الافتراضي) ولا مصروف جاري


def _job_view(db: Session, job: CarJob) -> dict:
    lines = db.scalars(select(CarJobLine).where(CarJobLine.job_id == job.id)
                       .order_by(CarJobLine.id)).all()
    return {"id": job.id, "kind": job.kind, "title": job.title, "vendor": job.vendor,
            "status": job.status,
            "opened_on": job.opened_on.isoformat() if job.opened_on else None,
            "closed_on": job.closed_on.isoformat() if job.closed_on else None,
            "odometer_km": float(job.odometer_km) if job.odometer_km is not None else None,
            "notes": job.notes,
            "total": round(sum(float(l.amount) for l in lines), 2),
            "lines": [{"id": l.id, "description": l.description, "amount": float(l.amount)}
                      for l in lines]}


@router.get("/vehicles/{product_id}/jobs")
def list_jobs(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.scalars(select(CarJob).where(CarJob.product_id == product_id)
                      .order_by(CarJob.id.desc())).all()
    views = [_job_view(db, j) for j in rows]
    return {"jobs": views, "total": round(sum(v["total"] for v in views), 2)}


@router.get("/jobs")
def all_jobs(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """كل الفحوص وأوامر الشغل في المعرض في مكان واحد — شاشة «فحص وأوامر شغل».

    status=open يقفلها على المفتوح، وأي حالة تانية بتفلتر عليها. الحد 500 صف عشان الشاشة
    تفضل سريعة، والقديم بيتقرا من ملف العربية.
    """
    q = select(CarJob).order_by(CarJob.status, CarJob.id.desc())
    if status:
        q = q.where(CarJob.status == status)
    rows = db.scalars(q.limit(500)).all()
    ids = {j.product_id for j in rows}
    cars = {c.id: c for c in db.scalars(select(Product).where(Product.id.in_(ids))).all()} if ids else {}
    out = []
    for j in rows:
        v = _job_view(db, j)
        car = cars.get(j.product_id)
        v["product_id"] = j.product_id
        v["car"] = car.name if car else None
        v["code"] = car.code if car else None
        out.append(v)
    return {"jobs": out, "count": len(out),
            "open": sum(1 for j in rows if j.status == "open"),
            "total": round(sum(v["total"] for v in out), 2)}


@router.post("/vehicles/{product_id}/jobs", status_code=201)
def open_job(product_id: int, payload: JobIn, db: Session = Depends(get_db),
             user: User = Depends(UPDATE)):
    """فتح فحص أو أمر شغل على العربية: الاسم والورشة والعداد، وبيتسجل في سجل حركة العربيات."""
    prod = db.get(Product, product_id)
    if prod is None or _row(db, product_id) is None:
        raise HTTPException(404, "ملف العربية مش موجود")
    if not (payload.title or "").strip():
        raise HTTPException(400, "اكتب اسم الفحص أو أمر الشغل")
    job = CarJob(product_id=product_id, kind=(payload.kind or "work").strip(),
                 title=payload.title.strip(), vendor=payload.vendor,
                 opened_on=payload.opened_on or date.today(),
                 odometer_km=payload.odometer_km, notes=payload.notes)
    db.add(job)
    db.flush()
    detail = _row(db, product_id)
    if detail is not None and detail.status in ("received", "ready", "available"):
        detail.status = "inspection" if job.kind == "inspection" else "service"
    _audit_car(db, user, "job_open", product_id, after={"job": job.id, "title": job.title, "kind": job.kind})
    db.commit()
    return _job_view(db, job)


@router.post("/jobs/{job_id}/lines", status_code=201)
def add_job_line(job_id: int, payload: JobLineIn, db: Session = Depends(get_db),
                 user: User = Depends(UPDATE)):
    """بند في أمر الشغل: بيتسجل كتكلفة على العربية (مرسملة) وبيرحّل قيده — نفس مسار المصاريف."""
    from app.services import stock as _stock
    from app.services.ledger import Line, post_entry
    job = db.get(CarJob, job_id)
    if job is None:
        raise HTTPException(404, "أمر الشغل مش موجود")
    if job.status != "open":
        raise HTTPException(400, "أمر الشغل مقفول — مش بيتضاف عليه بنود")
    if payload.amount <= 0:
        raise HTTPException(400, "المبلغ لازم يكون أكبر من صفر")
    if not (payload.description or "").strip():
        raise HTTPException(400, "اكتب البند")
    prod = db.get(Product, job.product_id)
    kind = "inspection" if job.kind == "inspection" else "maintenance"
    expense = CarExpense(product_id=job.product_id, kind=kind, amount=payload.amount,
                         spent_on=date.today(), note=f"{job.title} — {payload.description}"[:300],
                         capitalised=bool(payload.capitalised), paid_from=payload.paid_from or "1000")
    db.add(expense)
    db.flush()
    if expense.capitalised:
        variant = _first_variant(db, job.product_id)
        if variant is None:
            raise HTTPException(400, "العربية ملهاش صنف في المخزون")
        _stock.add_cost_value(db, variant.id, expense.amount)
        entry, _ = post_entry(db, company_id=prod.company_id, entry_date=expense.spent_on,
                              lines=[Line("1300", debit=expense.amount),
                                     Line(expense.paid_from, credit=expense.amount)],
                              source_type="car_expense", source_id=expense.id,
                              memo=f"تكلفة على العربية — {job.title}", user_id=getattr(user, "id", None))
        expense.journal_id = entry.id
    line = CarJobLine(job_id=job.id, description=payload.description.strip(),
                      amount=payload.amount, expense_id=expense.id)
    db.add(line)
    _audit_car(db, user, "job_line", job.product_id,
               after={"job": job.id, "description": line.description, "amount": float(line.amount)})
    db.commit()
    return _job_view(db, job)


@router.post("/jobs/{job_id}/close")
def close_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """إغلاق أمر الشغل: بيرجّع العربية «جاهزة للبيع» لو كانت في الفحص/الصيانة."""
    job = db.get(CarJob, job_id)
    if job is None:
        raise HTTPException(404, "أمر الشغل مش موجود")
    if job.status != "open":
        return _job_view(db, job)
    job.status = "done"
    job.closed_on = date.today()
    detail = _row(db, job.product_id)
    if detail is not None and detail.status in ("inspection", "service"):
        detail.status = "ready"
    # أمر شغل نوعه «فحص» بيسجل الفحص نفسه: من غير كده العربية بتفضل مرفوضة في البيع
    # رغم إن الفحص اتعمل واتقفل — البوابة بتقرا inspected_on بس.
    if detail is not None and (job.kind or "") == "inspection" and not detail.inspected_on:
        detail.inspected_on = job.closed_on or date.today()
        try:
            items = json.loads(detail.inspection_json) if detail.inspection_json else {}
        except (ValueError, TypeError):
            items = {}
        if not isinstance(items, dict):
            items = {}
        items.setdefault("source", f"work_order:{job.id}")
        detail.inspection_json = json.dumps(items, ensure_ascii=False)
    _audit_car(db, user, "job_close", job.product_id, after={"job": job.id})
    db.commit()
    return _job_view(db, job)


# ---------------------------------------------------------------- تقرير المعرض
def _ledger_balance(db: Session, code: str) -> float:
    """رصيد حساب من الدفتر (مدين - دائن)."""
    from app.models import Account as _Acc, JournalLine as _JL
    total = db.scalar(select(func.coalesce(func.sum(_JL.debit - _JL.credit), 0))
                      .join(_Acc, _Acc.id == _JL.account_id)
                      .where(_Acc.code == code)) or 0
    return round(float(total), 2)


def _ledger_car_cost(db: Session, product_id: int) -> float | None:
    """تكلفة العربية زي ما هي مسجلة في الدفتر (1300)، مش زي آخر رقم مكتوب على ملفها.

    عربية رجعت بالاسترجاع: قيد الاسترجاع بيرجّعها للمخزون بتكلفتها الأصلية، لكن ملفها بقى
    شايل سعر الاسترجاع. لو التقرير قرا من الملف، رأس المال يطلع أقل من 1300 بفرق، وده كان
    بيخلي رقمين لنفس الحاجة. القيد هو الأصل.
    """
    from app.models import Account as _Acc, CarDeal as _Deal, JournalEntry as _JE, JournalLine as _JL
    deal_ids = list(db.scalars(select(_Deal.id).where(_Deal.product_id == product_id,
                                                      _Deal.status == "bought_back")).all())
    if not deal_ids:
        return None
    total = db.scalar(select(func.coalesce(func.sum(_JL.debit - _JL.credit), 0))
                      .join(_JE, _JE.id == _JL.entry_id)
                      .join(_Acc, _Acc.id == _JL.account_id)
                      .where(_JE.source_type == "car_buyback", _JE.source_id.in_(deal_ids),
                             _Acc.code == "1300")) or 0
    return float(total) or None


@router.get("/report")
def showroom_report(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """تقرير المعرض: كل عربية اتباعت بكام وقعدت كام يوم، واللي واقف من غير ما يتحرك 30/60/90 يوم،
    ورأس المال المحبوس في المعرض دلوقتي."""
    today_ = date.today()
    rows = db.execute(select(CarDetail, Product).join(Product, Product.id == CarDetail.product_id)
                      .order_by(CarDetail.id)).all()
    on_lot, sold, stagnant = [], [], []
    capital = expected = 0.0
    for detail, prod in rows:
        cost = _cost_view(db, detail, prod)
        arrived = detail.purchase_date or (detail.created_at.date() if detail.created_at else None)
        sale = _sale_view(db, prod.id)
        # التصنيف بيتحكم بحالة العربية نفسها (on_hand) مش بوجود فاتورة:
        # عربية رجعت بالاسترجاع حالتها بترجع «جاهزة» → على الأرض حتى لو ليها فاتورة قديمة،
        # وعربية حالتها «مباعة» بتتحسب مبيعة حتى لو سجل البيع مش مكتمل.
        status = (detail.status or "").strip()
        on_lot_status = status in ("available", "ready", "reserved", "under_purchase", "service", "in_preparation", "")
        status_sold = not on_lot_status
        ledger_cost = _ledger_car_cost(db, prod.id) if on_lot_status else None
        if ledger_cost is not None:
            cost = {**cost, "real_cost": ledger_cost,
                    "expected_profit": round(float(cost["asking_price"] or 0) - ledger_cost, 2)}
        if on_lot_status:
            days = (today_ - arrived).days if arrived else None
            capital = round(capital + cost["real_cost"], 2)
            expected = round(expected + (cost["expected_profit"] or 0), 2)
            row = {"product_id": prod.id, "name": prod.name, "plate_no": detail.plate_no,
                   "status": detail.status, "status_label": _status_label(detail.status),
                   "days_on_lot": days, "real_cost": cost["real_cost"],
                   "asking_price": cost["asking_price"], "expected_profit": cost["expected_profit"]}
            on_lot.append(row)
            if days is not None and days >= 30:
                bucket = 90 if days >= 90 else (60 if days >= 60 else 30)
                stagnant.append({**row, "bucket": bucket})
            continue
        if sale is None and status_sold:
            plan = db.scalar(select(CarInstallmentPlan).where(CarInstallmentPlan.product_id == prod.id)
                             .order_by(CarInstallmentPlan.id.desc()))
            if plan is not None:
                sold_on = plan.starts_on or (plan.created_at.date() if plan.created_at else None)
                days = (sold_on - arrived).days if (sold_on and arrived) else None
                sold.append({"product_id": prod.id, "name": prod.name, "plate_no": detail.plate_no,
                             "vin": detail.chassis_no, "bought_on": arrived.isoformat() if arrived else None,
                             "sold_on": sold_on.isoformat() if sold_on else None, "days_on_lot": days,
                             "price": float(plan.total or 0), "cost": cost["real_cost"],
                             "profit": round(float(plan.total or 0) - float(cost["real_cost"]), 2),
                             "invoice": f"#{plan.id} عقد تقسيط"})
                continue
            sold.append({"product_id": prod.id, "name": prod.name, "plate_no": detail.plate_no,
                         "vin": detail.chassis_no, "bought_on": arrived.isoformat() if arrived else None,
                         "sold_on": None, "days_on_lot": None, "price": 0.0,
                         "cost": cost["real_cost"], "profit": None,
                         "invoice": "بيع من غير سجل"})
            continue
        if sale is not None:
            sold_on = date.fromisoformat(sale["date"]) if sale.get("date") else None
            days = (sold_on - arrived).days if (sold_on and arrived) else None
            sold.append({"product_id": prod.id, "name": prod.name, "plate_no": detail.plate_no,
                         "vin": detail.chassis_no, "bought_on": arrived.isoformat() if arrived else None,
                         "sold_on": sale["date"], "days_on_lot": days,
                         "price": sale["price"], "cost": sale["cost"], "profit": sale["profit"],
                         "invoice": sale["number"]})
            continue
        days = (today_ - arrived).days if arrived else None
        capital = round(capital + cost["real_cost"], 2)
        expected = round(expected + (cost["expected_profit"] or 0), 2)
        row = {"product_id": prod.id, "name": prod.name, "plate_no": detail.plate_no,
               "status": detail.status, "status_label": _status_label(detail.status),
               "days_on_lot": days, "real_cost": cost["real_cost"],
               "asking_price": cost["asking_price"], "expected_profit": cost["expected_profit"]}
        on_lot.append(row)
        if days is not None and days >= 30:
            bucket = 90 if days >= 90 else (60 if days >= 60 else 30)
            stagnant.append({**row, "bucket": bucket})
    stagnant.sort(key=lambda r: r["days_on_lot"] or 0, reverse=True)
    realised = round(sum((s["profit"] or 0) for s in sold), 2)
    days_list = [s["days_on_lot"] for s in sold if s["days_on_lot"] is not None]
    return {
        "summary": {"on_lot": len(on_lot), "capital": capital, "expected_profit": expected,
                    "ledger_inventory": _ledger_balance(db, "1300"),
                    "sold_count": len(sold), "realised_profit": realised,
                    "avg_days_to_sell": round(sum(days_list) / len(days_list), 1) if days_list else None},
        "sold": sold, "stagnant": stagnant,
        "stagnant_counts": {"30": sum(1 for s in stagnant if s["bucket"] == 30),
                            "60": sum(1 for s in stagnant if s["bucket"] == 60),
                            "90": sum(1 for s in stagnant if s["bucket"] == 90)},
    }


# --------------------------------------------------------------------------- العملاء والمتابعة
class FollowupIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    customer_name: str
    phone: str | None = None
    customer_id: int | None = None
    product_id: int | None = None
    kind: str = "call"
    due_on: date | None = None
    note: str | None = None


def _name_key(name: str | None) -> str:
    return " ".join((name or "").split()).lower()


def _invoice_money(db: Session, inv_ids: list[int]) -> dict:
    """فلوس كل فاتورة بيع في مكان واحد: المدفوع، النقدي اللي اترد، والمرتجع المقفول على الحساب، والاستبدال.

    كل الشاشات اللي بتعرض «دفع كام وعليه كام» بتقرا من هنا، عشان الرقم يبقى واحد.
    المدفوع المعروض = المدفوعات − النقدي اللي رجع للعميل.
    الاستبدال (قيمة عربية العميل) سداد زي الكاش — من غير ما يتخصم، الفاتورة كانت بتفضل تقول
    إن العميل مديون بعربية دفعها بعربيته (ده اللي التستر لقاه).
    """
    from app.models import SalesPayment, SalesReturn
    from app.services.tradein import settled_map
    if not inv_ids:
        return {"paid": {}, "cash_back": {}, "credited": {}, "settled": {}}
    paid = {i: float(a) for i, a in db.execute(
        select(SalesPayment.invoice_id, func.coalesce(func.sum(SalesPayment.amount), 0))
        .where(SalesPayment.invoice_id.in_(inv_ids)).group_by(SalesPayment.invoice_id)).all()}
    cash_back = {i: float(a) for i, a in db.execute(
        select(SalesReturn.invoice_id, func.coalesce(func.sum(func.coalesce(SalesReturn.cash_refunded, 0)), 0))
        .where(SalesReturn.invoice_id.in_(inv_ids)).group_by(SalesReturn.invoice_id)).all()}
    credited = {i: float(a) for i, a in db.execute(
        select(SalesReturn.invoice_id, func.coalesce(func.sum(SalesReturn.refund_total - func.coalesce(SalesReturn.cash_refunded, 0)), 0))
        .where(SalesReturn.invoice_id.in_(inv_ids)).group_by(SalesReturn.invoice_id)).all()}
    return {"paid": paid, "cash_back": cash_back, "credited": credited,
            "settled": {i: float(v) for i, v in settled_map(db, inv_ids).items()}}


def _customer_credit_balance(db: Session, customer_ids: list[int]) -> dict[int, float]:
    """رصيد العميل الدائن من دفتر ١٢٠٠: (دائن − مدين).

    موجب = فلوس عنده عندنا (فرق استبدال لسه ما اتصرفش له) — ده رصيد ليه مش مديونية عليه.
    """
    from app.models import Account, JournalLine
    ids = [i for i in (customer_ids or []) if i]
    if not ids:
        return {}
    rows = db.execute(
        select(JournalLine.customer_id, func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == "1200", JournalLine.customer_id.in_(ids))
        .group_by(JournalLine.customer_id)).all()
    return {int(cid): round(float(val or 0), 2) for cid, val in rows}


def _car_sales(db: Session) -> list[dict]:
    """كل بيع عربية: الفاتورة والعميل والثمن والتاريخ — من نفس فواتير البيع مش من جدول جديد."""
    from app.models import SalesInvoice
    rows = db.execute(select(SalesInvoice, SalesInvoiceLine, ProductVariant)
                      .join(SalesInvoiceLine, SalesInvoiceLine.invoice_id == SalesInvoice.id)
                      .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                      .join(CarDetail, CarDetail.product_id == ProductVariant.product_id)
                      .where(SalesInvoice.status == "posted")).all()
    out = []
    for inv, line, variant in rows:
        from app.models import JournalEntry
        sold_on = db.scalar(select(JournalEntry.entry_date).where(
            JournalEntry.source_type == "sales_invoice", JournalEntry.source_id == inv.id).limit(1))
        out.append({"invoice_id": inv.id, "number": inv.number, "product_id": variant.product_id,
                    "customer_name": inv.customer_name, "customer_id": inv.customer_id,
                    "date": (sold_on or (inv.created_at.date() if inv.created_at else None)).isoformat()
                            if (sold_on or inv.created_at) else None,
                    "price": round(float(line.unit_price * line.qty), 2)})
    return out


@router.get("/customers/search")
def customers_search(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """بحث في جدول العملاء نفسه — قايمة /customers بتتبني من البيوع، فعميل جديد
    لسه ما اشتراش عربية مكانش بيظهر في البحث."""
    from app.models import Customer
    stmt = select(Customer).order_by(Customer.id.desc()).limit(8)
    text = (q or "").strip()
    if len(text) < 2:
        return {"customers": []}
    like = f"%{text}%"
    stmt = (select(Customer)
            .where(or_(Customer.name.ilike(like), Customer.phone.ilike(like)))
            .order_by(Customer.id.desc()).limit(8))
    return {"customers": [{"id": c.id, "name": c.name, "phone": c.phone} for c in db.scalars(stmt)]}


@router.get("/customers")
def customers(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """عملاء المعرض: كل اسم ظهر في بيع أو خطة تقسيط أو متابعة، ومعه عربياته والباقي عليه."""
    sales = _car_sales(db)
    plans = db.scalars(select(CarInstallmentPlan)).all()
    parts = db.scalars(select(CarInstallmentPart)).all()
    follows = db.scalars(select(CarFollowup)).all()
    today_ = date.today()
    people: dict[str, dict] = {}

    def person(name, phone=None, cid=None):
        k = _name_key(name)
        if not k:
            return None
        p = people.setdefault(k, {"name": " ".join((name or "").split()), "phone": phone,
                                  "customer_id": cid, "cars": 0, "bought": 0.0, "paid": 0.0,
                                  "outstanding": 0.0, "plan_out": 0.0, "credit": 0.0,
                                  "overdue": 0, "open_followups": 0,
                                  "next_followup": None, "last_buy": None})
        if phone and not p["phone"]:
            p["phone"] = phone
        if cid and not p["customer_id"]:
            p["customer_id"] = cid
        return p

    plan_of: dict[int, CarInstallmentPlan] = {}
    for pl in plans:
        plan_of.setdefault(pl.product_id, pl)
    money = _invoice_money(db, [s["invoice_id"] for s in sales])
    paid_by_inv, cash_back_by_inv, credited_by_inv = money["paid"], money["cash_back"], money["credited"]
    settled_by_inv = money["settled"]
    for s in sales:
        p = person(s["customer_name"], cid=s["customer_id"])
        if p:
            p["cars"] += 1
            p["bought"] += s["price"]
            pl = plan_of.get(s["product_id"])
            if pl is not None:
                # العربية على تقسيط: المقدم هو المدفوع، والأقساط بتتحسب تحت
                p["paid"] += float(pl.down_payment or 0)
            else:
                # بيع عادي: المدفوع هو اللي اتدفع فعلًا، والباقي عليه (مش الثمن كله مدفوع)
                _paid = paid_by_inv.get(s["invoice_id"], 0.0)
                _back = cash_back_by_inv.get(s["invoice_id"], 0.0)
                _credited = credited_by_inv.get(s["invoice_id"], 0.0)
                _settled = settled_by_inv.get(s["invoice_id"], 0.0)
                # الاستبدال سداد: عربية العميل اللي دخلت بدل الفلوس بتتحسب مع المدفوع
                p["paid"] += _paid - _back + _settled
                p["outstanding"] += max(0.0, round(s["price"] - _paid - _credited - _settled, 2))
            if s["date"] and (p["last_buy"] is None or s["date"] > p["last_buy"]):
                p["last_buy"] = s["date"]
    for pl in plans:
        p = person(pl.customer_name, phone=pl.customer_phone)
        if not p:
            continue
        # عقد تقسيط عربية = بيعة كاملة: القايمة كانت بتقرا الفواتير بس، فعميل عنده عقد
        # كان بيطلع «عربيات 0 وقيمة شراء 0» وكشفه يقول 650,000.
        if (getattr(pl, "source", "car") or "car") == "car":
            p["cars"] += 1
            p["bought"] += float(pl.total or 0)
            # المدفوع وقت العقد = المقدم + العربون + الاستبدال = إجمالي العقد − المقسط
            p["paid"] += round(float(pl.total or 0) - float(getattr(pl, "financed_total", 0) or 0), 2)
            _d = pl.starts_on.isoformat() if getattr(pl, "starts_on", None) else None
            if _d and (p["last_buy"] is None or _d > p["last_buy"]):
                p["last_buy"] = _d
        for pt in parts:
            if pt.plan_id != pl.id:
                continue
            if pt.paid_on is not None:
                p["paid"] += float(pt.amount)
            else:
                p["plan_out"] += float(pt.amount)
                if pt.due_on and pt.due_on < today_:
                    p["overdue"] += 1
    for f in follows:
        p = person(f.customer_name, phone=f.phone, cid=f.customer_id)
        if p and f.done_on is None:
            p["open_followups"] += 1
            d = f.due_on.isoformat() if f.due_on else None
            if d and (p["next_followup"] is None or d < p["next_followup"]):
                p["next_followup"] = d
    # عميل الحجز: داخل القايمة زي ملفه بالظبط — من غيره كان بيختفي من القايمة
    # ويفضل ظاهر في الكشف، والرقمين ما يتطابقوش.
    for rsv in db.scalars(select(CarReservation)).all():
        p = person(rsv.customer_name, phone=rsv.customer_phone, cid=getattr(rsv, "customer_id", None))
        if not p or Decimal(str(rsv.amount or 0)) <= 0:
            continue
        if (rsv.status or "") in ("active", "released"):
            p["bought"] += float(rsv.amount or 0)
            p["paid"] += float(rsv.amount or 0)
    rows = list(people.values())
    # الرصيد من الدفاتر مش من الفواتير: ١٢٠٠ (مدين − دائن) هو الحقيقة الواحدة اللي الكشف
    # والميزان بيقروا منها. الفاتورة بتقول المستند، والحساب بيقول الرصيد — ولو اختلفوا،
    # العميل بيتطارد على فلوس مش عليه (زي صفقة استبدال عربية العميل دفعته).
    ledger = _customer_credit_balance(db, [r["customer_id"] for r in rows if r.get("customer_id")])
    for r in rows:
        r["bought"] = round(r["bought"], 2)
        r["paid"] = round(r["paid"], 2)
        _bal = ledger.get(r["customer_id"]) if r.get("customer_id") else None
        if _bal is None:
            # عميل بالاسم بس (من غير ملف في الحسابات): مفيش دفتر ليه، فالفواتير هي المصدر
            _out, _credit = r["outstanding"], 0.0
        else:
            _out, _credit = max(0.0, -_bal), max(0.0, _bal)
        r["outstanding"] = round(_out + r["plan_out"], 2)
        r["due_total"] = round(r["paid"] + r["outstanding"], 2)
        # رصيد ليه (فرق استبدال ما اتصرفش، أو دفعة زيادة) — مش دين عليه
        r["credit"] = round(_credit, 2)
        r.pop("plan_out", None)
    if q:
        needle = _name_key(q)
        rows = [r for r in rows if needle in _name_key(r["name"]) or needle in (r["phone"] or "")]
    rows.sort(key=lambda r: (-r["outstanding"], -(r["cars"]), r["name"]))
    return {"count": len(rows), "customers": rows,
            "totals": {"customers": len(rows), "outstanding": round(sum(r["outstanding"] for r in rows), 2),
                       "credit": round(sum(r["credit"] for r in rows), 2),
                       "overdue_parts": sum(r["overdue"] for r in rows),
                       "open_followups": sum(r["open_followups"] for r in rows)}}


@router.get("/customer")
def customer_file(name: str, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """ملف عميل واحد: عربياته، خطط التقسيط والباقي، ومتابعاته."""
    key = _name_key(name)
    sales = [s for s in _car_sales(db) if _name_key(s["customer_name"]) == key]
    plans = [p for p in db.scalars(select(CarInstallmentPlan)).all() if _name_key(p.customer_name) == key]
    parts = db.scalars(select(CarInstallmentPart)).all()
    plan_rows = []
    today_ = date.today()
    for pl in plans:
        mine = [pt for pt in parts if pt.plan_id == pl.id]
        collected = round(sum(float(pt.amount) for pt in mine if pt.paid_on is not None), 2)
        plan_rows.append({"plan_id": pl.id, "product_id": pl.product_id, "total": float(pl.total or 0),
                          "down_payment": float(pl.down_payment or 0), "months": pl.months,
                          "payable": float(pl.total_payable or 0),
                          "collected": collected,
                          "paid": round(float(pl.down_payment or 0) + collected, 2),
                          "outstanding": round(sum(float(pt.amount) for pt in mine if pt.paid_on is None), 2),
                          "overdue": sum(1 for pt in mine if pt.paid_on is None and pt.due_on and pt.due_on < today_),
                          "parts": [{"id": pt.id, "due_on": pt.due_on.isoformat() if pt.due_on else None,
                                     "amount": float(pt.amount), "paid_on": pt.paid_on.isoformat() if pt.paid_on else None}
                                    for pt in sorted(mine, key=lambda x: x.due_on)]})
    follows = db.scalars(select(CarFollowup).where(func.lower(CarFollowup.customer_name) == key)
                         .order_by(CarFollowup.due_on.desc())).all()
    names = [s["customer_name"] for s in sales] + [p.customer_name for p in plans]
    display = next((n for n in names if n), name)
    phone = next((p.customer_phone for p in plans if p.customer_phone), None)
    planned = {p["product_id"]: p for p in plan_rows}
    money = _invoice_money(db, [s["invoice_id"] for s in sales])
    cash_paid = 0.0
    cash_out = 0.0
    outstanding = 0.0
    for s in sales:
        row = planned.get(s["product_id"])
        if row is not None:
            cash_paid += row["paid"]
            continue
        _paid = money["paid"].get(s["invoice_id"], 0.0)
        _settled = money["settled"].get(s["invoice_id"], 0.0)
        cash_paid += _paid + _settled
        cash_out += money["cash_back"].get(s["invoice_id"], 0.0)
        outstanding += max(0.0, round(s["price"] - _paid - money["credited"].get(s["invoice_id"], 0.0) - _settled, 2))
    cash_paid = round(cash_paid - cash_out, 2)
    bought = round(sum(s["price"] for s in sales), 2)
    # عقود التقسيط: الملف كان بيقرا الفواتير بس، فعميل عنده عقد 650,000 كان بيطلع
    # «عربيات 0 · مشتريات 0 · مدفوع 0» في نظرة عامة ملفه، بينما القايمة والكشف صح.
    _plan_cars = 0
    for _pl in db.scalars(select(CarInstallmentPlan)).all():
        if (_pl.customer_name or "").strip().lower() != key:
            continue
        if (getattr(_pl, "source", "car") or "car") != "car":
            continue
        _plan_cars += 1
        _total = float(_pl.total or 0)
        bought = round(bought + _total, 2)
        # المدفوع = إجمالي العقد − المتبقي على العميل، بالحرف زي القايمة والكشف. قبل كده كان
        # بيحسب المقدم بس (الإجمالي − المقسط)، فأي قسط اتحصّل كان بيختفي من ملف العميل
        # والفرق بيطلع بالظبط قيمة الأقساط المحصّلة.
        _row = next((r for r in plan_rows if r["plan_id"] == _pl.id), None)
        _paid_plan = round(_total - float(_row["outstanding"]), 2) if _row else 0.0
        cash_paid = round(cash_paid + _paid_plan, 2)   # مقدم + عربون + الأقساط المحصّلة
    # حجز بعربون = العميل ليه فلوس عندنا، فلازم يبقى ملفه مفتوح وكشفه شغال حتى لو لسه
    # ما اشتراش عربية. من غير كده كان بيطلع «مش مسجل» والعربون يختفي من ملفه.
    _resv = db.scalars(select(CarReservation).where(
        func.lower(CarReservation.customer_name) == key)).all()
    if not sales and not plan_rows and not follows and not _resv:
        raise HTTPException(404, "العميل ده مش مسجل — مفيش مبيعات ولا تقسيط ولا متابعة بالاسم ده")
    # كل فاتورة بفلوسها: المدفوع الصافي، المتبقي، والحالة — نفس أرقام القايمة والكشف
    for _s in sales:
        _paid = money["paid"].get(_s["invoice_id"], 0.0)
        _back = money["cash_back"].get(_s["invoice_id"], 0.0)
        _credited = money["credited"].get(_s["invoice_id"], 0.0)
        _settled = money["settled"].get(_s["invoice_id"], 0.0)
        _net_paid = round(_paid - _back, 2)
        _remaining = max(0.0, round(_s["price"] - _paid - _credited - _settled, 2))
        _s["paid"] = round(_net_paid + _settled, 2)
        _s["settled"] = _settled
        _s["remaining"] = _remaining
        # الاستبدال ليه حالة لوحده: «مسددة باستبدال» أوضح من «مدفوعة» لما العميل دفع بعربيته
        _s["status"] = ("returned" if _credited or _back else
                        ("tradein" if _settled > 0 and _remaining <= 0.005 else
                         ("paid" if _remaining <= 0.005 else ("partial" if _net_paid > 0.005 else "unpaid"))))
    # ملف العميل بيقرا رصيده من الدفاتر (١٢٠٠) — نفس مصدر الكشف والميزان — مش من مجموع
    # «متبقي» الفواتير. الأقساط في ١٢١٠ بتتضاف لوحدها لأنها مش مديونية على ١٢٠٠.
    _cust_ids = sorted({s["customer_id"] for s in sales if s.get("customer_id")})
    if not _cust_ids and key:
        from app.models import Customer as _Cust
        _named = db.scalar(select(_Cust).where(func.lower(_Cust.name) == key).limit(1))
        if _named is not None:
            _cust_ids = [_named.id]
    _plans_out = round(sum(p["outstanding"] for p in plan_rows), 2)
    _credit_bal = 0.0
    if _cust_ids:
        _ledger_bal = round(sum(_customer_credit_balance(db, _cust_ids).values()), 2)  # credit − debit
        outstanding = round(max(0.0, -_ledger_bal) + _plans_out, 2)
        _credit_bal = round(max(0.0, _ledger_bal), 2)
    else:
        outstanding = round(outstanding + _plans_out, 2)
    # آخر شراء: من آخر فاتورة للعميل نفسها — الشاشة كانت بتقراه من صف القايمة اللي مش بيرجّعه،
    # فكان فاضل «—» حتى لو العميل اشترى النهاردة.
    _dates = [s["date"] for s in sales if s.get("date")]
    _dates += [pl.starts_on.isoformat() for pl in db.scalars(select(CarInstallmentPlan)).all()
               if (pl.customer_name or "").strip().lower() == key and getattr(pl, "starts_on", None)]
    last_buy = max(_dates) if _dates else None
    return {"name": display, "phone": phone, "customer_id": (_cust_ids[0] if _cust_ids else None),
            "last_buy": last_buy,
            "sales": sales, "plans": plan_rows,
            "followups": [_followup_view(f) for f in follows],
            "totals": {"cars": len(sales) + _plan_cars, "bought": bought, "paid": round(cash_paid, 2),
                       "outstanding": outstanding, "due_total": round(cash_paid + outstanding, 2),
                       "credit": _credit_bal,
                       "overdue": sum(p["overdue"] for p in plan_rows),
                       "open_followups": sum(1 for f in follows if f.done_on is None)}}


def _followup_view(f: CarFollowup) -> dict:
    today_ = date.today()
    state = "done" if f.done_on else ("late" if f.due_on and f.due_on < today_ else "open")
    return {"id": f.id, "customer_name": f.customer_name, "phone": f.phone, "kind": f.kind,
            "due_on": f.due_on.isoformat() if f.due_on else None, "note": f.note,
            "done_on": f.done_on.isoformat() if f.done_on else None, "done_note": f.done_note,
            "product_id": f.product_id, "state": state}


@router.get("/followups")
def followups(status: str = "open", db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """لوحة المتابعة: المتأخر والنهاردة والجاي، وكل اللي خلص."""
    rows = [_followup_view(f) for f in db.scalars(
        select(CarFollowup).order_by(CarFollowup.due_on.asc(), CarFollowup.id.desc())).all()]
    today_ = date.today()
    if status == "open":
        rows = [r for r in rows if r["state"] in ("open", "late")]
    elif status == "done":
        rows = [r for r in rows if r["state"] == "done"]
    elif status == "late":
        rows = [r for r in rows if r["state"] == "late"]
    counts = {"late": sum(1 for r in rows if r["state"] == "late"),
              "today": sum(1 for r in rows if r["due_on"] == today_.isoformat() and r["state"] != "done"),
              "open": sum(1 for r in rows if r["state"] != "done")}
    return {"count": len(rows), "followups": rows, "counts": counts}


@router.post("/followups")
def add_followup(body: FollowupIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    name = " ".join((body.customer_name or "").split())
    if not name:
        raise HTTPException(400, "اسم العميل مطلوب")
    row = CarFollowup(customer_name=name, phone=body.phone, customer_id=body.customer_id,
                      product_id=body.product_id, kind=(body.kind or "call").strip() or "call",
                      due_on=body.due_on, note=body.note)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _followup_view(row)


class DoneIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    done_on: date | None = None
    done_note: str | None = None


@router.post("/followups/{followup_id}/done")
def followup_done(followup_id: int, body: DoneIn | None = None, db: Session = Depends(get_db),
                  user: User = Depends(UPDATE)):
    row = db.get(CarFollowup, followup_id)
    if row is None:
        raise HTTPException(404, "المتابعة غير موجودة")
    body = body or DoneIn()
    row.done_on = body.done_on or date.today()
    if body.done_note:
        row.done_note = body.done_note
    db.commit()
    db.refresh(row)
    return _followup_view(row)


# --------------------------------------------------------------------------- استيراد وتصدير
CAR_IMPORT_HEADER = ["الماركة", "الموديل", "الفئة", "السنة", "الشاسيه", "اللوحة", "العداد (كم)",
                     "الوقود", "الفتيس", "سعة المحرك", "اللون", "الفرع", "تاريخ الشراء",
                     "سعر الشراء", "سعر البيع", "الحالة", "ملاحظات"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _export_rows(db: Session) -> list[list]:
    rows = []
    for prod in db.scalars(select(Product).join(CarDetail, CarDetail.product_id == Product.id)
                           .order_by(Product.id)).all():
        d = _row(db, prod.id)
        rows.append([d.brand_text or prod.name, d.model or "", d.trim or "", d.model_year or "",
                     d.chassis_no or "", d.plate_no or "", float(d.odometer_km) if d.odometer_km is not None else "",
                     d.fuel or "", d.gearbox or "", d.engine_cc or "", d.color_text or "", d.branch or "",
                     d.purchase_date.isoformat() if d.purchase_date else "",
                     float(d.purchase_price) if d.purchase_price is not None else "",
                     float(d.asking_price) if d.asking_price is not None else "",
                     _status_label(d.status), d.notes or ""])
    return rows


@router.get("/export.xlsx")
def export_cars(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """تصدير قايمة العربيات بملف Excel بنفس أعمدة الاستيراد — ملف واحد بيطلع ويدخل."""
    from app.services.xlsx import build_xlsx
    return Response(build_xlsx("cars", CAR_IMPORT_HEADER, _export_rows(db), rtl=True), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="cars.xlsx"'})


@router.get("/import-template.xlsx")
def import_template(user: User = Depends(VIEW)):
    from app.services.xlsx import build_xlsx
    sample = [["تويوتا", "كورولا", "هاي لاين", 2021, "JTDBR32E730123456", "أ ب ج 123", 45000,
               "بنزين", "أوتوماتيك", 1600, "فضي", "المعرض", "2026-12-01", 300000, 360000, "جاهزة للبيع", ""]]
    return Response(build_xlsx("cars-template", CAR_IMPORT_HEADER, sample, rtl=True), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="cars-template.xlsx"'})


class CarImportIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    filename: str
    content_b64: str
    confirm: bool = False


def _num(v: str) -> float | None:
    t = (v or "").replace(",", "").replace("٫", ".").strip()
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    if not t:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _date(v: str) -> date | None:
    """تاريخ الشراء: نص dd/mm/yyyy أو yyyy-mm-dd، أو رقم إكسل التسلسلي (46388)
    لأن إكسل بيحوّل الخلية لتاريخ حقيقي وبيجي في الملف كرقم."""
    t = (v or "").strip()
    if not t:
        return None
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    if t.replace(".", "", 1).isdigit():
        serial = float(t)
        if 20000 <= serial <= 80000:          # نطاق معقول لتواريخ إكسل (1954 – 2119)
            return date(1899, 12, 30) + __import__("datetime").timedelta(days=int(serial))
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y"):
        try:
            return date(*__import__("time").strptime(t, fmt)[:3])
        except ValueError:
            continue
    return None


def _status_from_label(label: str) -> str:
    """الحالة بتترجع للكود المعروف لو الاسم مطابق لاقتراح، وإلا بتتسجل زي ما هي (نص حر)."""
    t = (label or "").strip()
    for code in STATUSES:
        if t and t == _status_label(code):
            return code
    return t or "available"


def _import_rows(db: Session, raw_rows: list[list[str]]) -> list[dict]:
    """معاينة الاستيراد: كل صف بيتقرأ ويتحكم عليه — جديد / موجود بالفعل / فيه خطأ وسببه."""
    out: list[dict] = []
    seen: dict[str, int] = {}
    for i, row in enumerate(raw_rows, start=2):     # 1 = سطر العناوين
        cells = list(row) + [""] * (len(CAR_IMPORT_HEADER) - len(row))
        brand, model, trim, year, vin, plate, odo, fuel, gearbox, cc, color, branch, pdate, \
            buy, sell, status, notes = [str(c or "").strip() for c in cells[:17]]
        if not any([brand, model, vin]):
            continue                                  # سطر فاضي
        item = {"row": i, "brand": brand, "model": model, "year": _num(year), "vin": vin,
                "plate_no": plate, "purchase_price": _num(buy), "asking_price": _num(sell),
                "purchase_date": _date(pdate), "status": status, "action": "new", "reason": ""}
        if not brand or not model:
            item["action"] = "error"
            item["reason"] = "الماركة والموديل مطلوبين"
        elif vin and vin.lower() in seen:
            item["action"] = "error"
            item["reason"] = f"نفس الشاسيه مكرر في الملف (سطر {seen[vin.lower()]})"
        elif vin and _vin_taken(db, vin):
            item["action"] = "exists"
            item["reason"] = "العربية مسجلة بالفعل بنفس الشاسيه"
        if vin:
            seen.setdefault(vin.lower(), i)
        out.append(item)
    return out


@router.post("/import/preview")
def import_preview(data: CarImportIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """معاينة قبل الحفظ: مفيش أي حاجة بتتسجل هنا — بس قراءة الملف وتحكم على كل صف."""
    import base64, binascii
    from app.services.xlsx_read import read_rows
    try:
        rows = read_rows(data.filename, base64.b64decode(data.content_b64, validate=True))
    except (binascii.Error, ValueError) as e:
        raise HTTPException(400, f"الملف مش مقروء: {e}")
    if not rows:
        raise HTTPException(400, "الملف فاضي")
    header = [str(c).strip() for c in rows[0]]
    if header and "الشاسيه" not in header and "الماركة" not in header:
        raise HTTPException(400, "الملف مش بملف العربيات — نزّل القالب واملا الأعمدة")
    items = _import_rows(db, rows[1:])
    return {"count": len(items),
            "new": sum(1 for i in items if i["action"] == "new"),
            "exists": sum(1 for i in items if i["action"] == "exists"),
            "errors": sum(1 for i in items if i["action"] == "error"),
            "rows": items}


@router.post("/import")
def import_cars(data: CarImportIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """الحفظ بعد المعاينة: الصفوف الجديدة بس، وكل صف بيمشي على نفس مسار التسجيل (_register_car)
    — يعني نفس التحقق ونفس قيد الشراء والمخزون. مفيش صف بيتعدل ولا بيتحذف هنا."""
    import base64, binascii
    from app.services.xlsx_read import read_rows
    if not data.confirm:
        raise HTTPException(400, "لازم تعرض الملف الأول وتأكد الحفظ")
    try:
        rows = read_rows(data.filename, base64.b64decode(data.content_b64, validate=True))
    except (binascii.Error, ValueError) as e:
        raise HTTPException(400, f"الملف مش مقروء: {e}")
    items = _import_rows(db, rows[1:] if rows else [])
    created, skipped = [], []
    for it in items:
        if it["action"] != "new":
            skipped.append({"row": it["row"], "reason": it["reason"] or "مش صف جديد"})
            continue
        payload = CarCreateIn(brand=it["brand"], model=it["model"], vin=it["vin"] or None,
                              plate_no=it["plate_no"] or None, model_year=int(it["year"]) if it["year"] else None,
                              purchase_price=it["purchase_price"], asking_price=it["asking_price"],
                              purchase_date=it.get("purchase_date"),
                              status=_status_from_label(it["status"]))
        try:
            out = _register_car(db, user, payload, post_purchase=True)
            created.append({"row": it["row"], "product_id": out["product_id"], "name": out["name"]})
        except HTTPException as e:
            skipped.append({"row": it["row"], "reason": e.detail})
    db.commit()
    return {"created": len(created), "skipped": len(skipped), "rows": created, "skipped_rows": skipped}

# ---------------------------------------------------------------- تذكير الأقساط
# نفس خطة الأقساط اللي في العقد: مفيش جدول جديد ومفيش نظام تاني للتقسيط.
# اللي بيزيد هنا: شاشة بتقول مين عليه قسط قبل معاده (3 أيام افتراضي، ولكل عقد رقمه).
class ReminderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reminder_days: int | None = None      # فاضي = 3 أيام


@router.get("/installments/due-soon")
def installments_due_soon(days: int | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """الأقساط المستحقة قريب أو المتأخرة: القسط، العميل، العربية، وباقي كام يوم."""
    today = date.today()
    default_days = 3 if days is None else max(0, days)
    rows = db.execute(
        select(CarInstallmentPart, CarInstallmentPlan, Product)
        .join(CarInstallmentPlan, CarInstallmentPlan.id == CarInstallmentPart.plan_id)
        .outerjoin(Product, Product.id == CarInstallmentPlan.product_id)
        .where(CarInstallmentPart.paid_on.is_(None))
        .order_by(CarInstallmentPart.due_on)
    ).all()
    out = []
    for part, plan, prod in rows:
        window = plan.reminder_days if (plan.reminder_days is not None and days is None) else default_days
        left = (part.due_on - today).days
        if left > window:
            continue
        out.append({"part_id": part.id, "plan_id": plan.id, "due_on": part.due_on.isoformat(),
                    "amount": float(part.amount or 0), "interest": float(part.interest or 0),
                    "days_left": left, "late": left < 0,
                    "customer_name": plan.customer_name, "customer_phone": plan.customer_phone,
                    "reminder_days": window,
                    "product_id": plan.product_id, "car": (prod.name if prod is not None else None)})
    late_total = sum(r["amount"] for r in out if r["late"])
    return {"count": len(out), "late_count": sum(1 for r in out if r["late"]),
            "late_total": round(late_total, 2), "rows": out}


@router.post("/installments/plans/{plan_id}/reminder")
def set_plan_reminder(plan_id: int, payload: ReminderIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """تعديل التذكير لكل عقد: كام يوم قبل الاستحقاق."""
    plan = db.get(CarInstallmentPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "خطة الأقساط مش موجودة")
    if payload.reminder_days is not None and not (0 <= payload.reminder_days <= 90):
        raise HTTPException(400, "التذكير من 0 لـ90 يوم")
    plan.reminder_days = payload.reminder_days
    db.commit()
    return {"plan_id": plan.id, "reminder_days": plan.reminder_days}


# ---------------------------------------------------------------- خطة تقسيط لفاتورة مبيعات
class InvoicePlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_id: int
    customer_name: str
    customer_phone: str | None = None
    total: float                      # إجمالي الفاتورة
    down_payment: float = 0           # المقدم المدفوع وقت البيع
    months: int = 1
    starts_on: date | None = None
    interest_mode: str = "none"       # none | percent | amount
    interest_value: float = 0
    interest_basis: str = "total"     # total | year
    note: str | None = None


@router.post("/installments/plans", status_code=201)
def create_invoice_plan(payload: InvoicePlanIn, db: Session = Depends(get_db),
                        user: User = Depends(UPDATE)):
    """خطة تقسيط لفاتورة مبيعات عادية.

    الفاتورة هي اللي بتحمل الإيراد (زي ما هي)، والخطة دي جدول تحصيل للباقي بس:
    مفيش إيراد تاني ومفيش قيد بيع تاني. التحصيل بعد كده بيدخل الخزينة ويقلّل مديونية العميل."""
    from app.models import SalesInvoice
    inv = db.get(SalesInvoice, payload.invoice_id)
    if inv is None:
        raise HTTPException(404, "الفاتورة مش موجودة")
    # الصنف المباع في الفاتورة (أول سطر) — الخطة بتتسجل عليه وبتفضل مربوطة بالفاتورة كمان
    from app.models import SalesInvoiceLine
    sold_variant = db.scalar(select(SalesInvoiceLine.variant_id)
                             .where(SalesInvoiceLine.invoice_id == inv.id).order_by(SalesInvoiceLine.id))
    if sold_variant is None:
        raise HTTPException(400, "الفاتورة مفيهاش أصناف — مينفعش يتعمل عليها جدول أقساط")
    sold_product = db.scalar(select(ProductVariant.product_id).where(ProductVariant.id == sold_variant))
    if sold_product is None:
        raise HTTPException(400, "الصنف اللي في الفاتورة مش موجود")
    total = round(float(payload.total or 0), 2)
    down = round(float(payload.down_payment or 0), 2)
    if total <= 0:
        raise HTTPException(400, "إجمالي الخطة لازم يكون أكبر من صفر")
    if down < 0 or down > total:
        raise HTTPException(400, "المقدم لازم يكون بين صفر وإجمالي الفاتورة")
    rest = round(total - down, 2)
    months = max(0, int(payload.months or 0))
    mode = (payload.interest_mode or "none").strip().lower()
    value = float(payload.interest_value or 0)
    if mode == "percent" and value > 0:
        interest = round(rest * value / 100, 2) if (payload.interest_basis or "total") == "total" \
            else round(rest * value / 100 * (months / 12), 2)
    elif mode == "amount":
        interest = round(value, 2)
    else:
        interest = 0.0
        mode = "none"
    if interest < 0:
        raise HTTPException(400, "الفايدة مش بالسالب")
    plan = CarInstallmentPlan(created_by_id=user.id, product_id=sold_product, source="invoice",
                              invoice_id=inv.id, customer_name=payload.customer_name.strip(),
                              customer_phone=(payload.customer_phone or "").strip() or None,
                              total=total, down_payment=down, months=months,
                              starts_on=payload.starts_on or date.today(), note=payload.note,
                              interest_mode=mode, interest_value=value,
                              interest_basis=payload.interest_basis or "total",
                              interest_amount=interest, financed_total=rest,
                              total_payable=round(rest + interest, 2))
    db.add(plan)
    db.flush()
    # الأقساط: الباقي مقسوم على الشهور، وآخر قسط بياخد فرق التقريب عشان المجموع يطابق بالظبط
    if rest > 0:
        if months <= 0:
            db.add(CarInstallmentPart(plan_id=plan.id, due_on=plan.starts_on, amount=rest, kind="installment"))
        else:
            each = round(rest / months, 2)
            start = plan.starts_on
            for i in range(months):
                amount = each if i < months - 1 else round(rest - each * (months - 1), 2)
                y = start.year + (start.month - 1 + i + 1) // 12
                m = (start.month - 1 + i + 1) % 12 + 1
                db.add(CarInstallmentPart(plan_id=plan.id, due_on=date(y, m, min(start.day, 28)),
                                          amount=amount, kind="installment"))
    db.flush()
    # الفايدة (لو فيه) بتتوزع على الأجزاء — ومجموعها بيطابق الفايدة بالظبط
    parts = db.scalars(select(CarInstallmentPart).where(CarInstallmentPart.plan_id == plan.id)).all()
    if interest and parts:
        base = sum(float(p.amount) for p in parts) or 1.0
        acc = 0.0
        for i, p in enumerate(parts):
            share = round(interest - acc, 2) if i == len(parts) - 1 else round(interest * float(p.amount) / base, 2)
            acc = round(acc + share, 2)
            p.principal = float(p.amount)
            p.interest = share
            p.amount = round(float(p.amount) + share, 2)
    _audit_car(db, user, "installment_plan", None, after={"plan": plan.id, "invoice": inv.id,
                                                          "total": total, "months": months})
    db.commit()
    return {"id": plan.id, "invoice_id": inv.id, "total": total, "down_payment": down,
            "months": months, "interest": interest, "total_payable": plan.total_payable,
            "parts": len(parts)}
