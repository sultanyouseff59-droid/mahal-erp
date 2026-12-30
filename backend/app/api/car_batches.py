"""استلام دفعة عربيات: عشرين عربية تدخل المعرض مرة واحدة بدل عشرين تسجيل يدوي.

قرارات سلطان (٢٦ ديسمبر): الدفعة نوع واحد بس (جديدة أو مستعملة) — مفيش خلط. اللوحة
إجبارية للمستعملة ومالهاش وجود خالص في الجديدة. الشاسيه والموتور اختياريين، والمكرر
بيتمنع بس لو مكتوب. سعر الوحدة لو مكتوب بيتحسب، والباقي بيتقسم بالتساوي على اللي
من غير سعر. الدفعة كلها بتتحول كروت عربيات «متاحة» في نفس اللحظة، وبتتسجل في أمر شراء واحد.

الأرقام مش بتتحسب هنا: كل عربية بتمشي على نفس مسار التسجيل العادي (_register_car) اللي
بيكتب المخزون وقيد الشراء ومجمع التكلفة، فالربح بعد كده بيطلع صح من نفس المصدر.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.cars import CarCreateIn, _default_warehouse, _register_car
from app.api.deps import require_permission
from app.core.database import get_db
from app.models import CarBatch, CarBatchLine, Company, PurchaseOrder, PurchaseOrderLine, Supplier, User
from app.services.audit import log_audit
from app.services.crud import flush_or_409

router = APIRouter(prefix="/cars/batches", tags=["cars"])
VIEW = require_permission("cars.view")
CREATE = require_permission("cars.update")

KINDS = {"new", "used"}
MAX_ROWS = 200


class BatchRowIn(BaseModel):
    """صف في الدفعة: اللي بيكتبه في الشاشة، كله نص حر زي باقي البرنامج."""
    model_config = ConfigDict(extra="forbid")
    brand: str
    model: str
    trim: str | None = None
    model_year: int | None = None
    color: str | None = None
    plate_no: str | None = None
    chassis_no: str | None = None
    engine_no: str | None = None
    unit_price: float | None = None
    asking_price: float | None = None        # سعر البيع اللي هيتعرض بيه — اختياري
    asking_price_max: float | None = None    # آخر المدى في سعر البيع — اختياري


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = "used"                      # new / used — نوع واحد للدفعة
    supplier_name: str | None = None
    supplier_id: int | None = None
    # طريقة دفع الدفعة: 1000 خزينة، 1100 بنك، 2000 آجل على المورد. فاضية = آجل لو فيه مورد،
    # وإلا خزينة — لأن دفعة عربيات من مورد بالآجل مش بتتدفع كاش من الدرج.
    paid_from: str | None = None
    received_on: date | None = None
    total_cost: float = Field(default=0, ge=0)
    note: str | None = None
    rows: list[BatchRowIn] = Field(min_length=1, max_length=MAX_ROWS)


def _line_out(l: CarBatchLine) -> dict:
    return {"position": l.position, "brand": l.brand, "model": l.model, "trim": l.trim,
            "model_year": l.model_year, "color": l.color, "plate_no": l.plate_no,
            "chassis_no": l.chassis_no, "engine_no": l.engine_no,
            "unit_price": float(l.unit_price) if l.unit_price is not None else None,
            "asking_price": float(l.asking_price) if l.asking_price is not None else None,
            "asking_price_max": float(l.asking_price_max) if l.asking_price_max is not None else None,
            "cost": float(l.cost or 0), "product_id": l.product_id, "variant_id": l.variant_id}


def _out(db: Session, b: CarBatch) -> dict:
    lines = db.scalars(select(CarBatchLine).where(CarBatchLine.batch_id == b.id)
                       .order_by(CarBatchLine.position)).all()
    po = db.get(PurchaseOrder, b.purchase_order_id) if b.purchase_order_id else None
    from app.models import Product
    prods = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([l.product_id for l in lines])))}
    rows = []
    for l in lines:
        row = _line_out(l)
        p = prods.get(l.product_id)
        row["code"] = p.code if p else None            # رقم الصنف = كود العربية في المعرض
        row["name"] = p.name if p else None
        rows.append(row)
    return {"id": b.id, "number": b.number, "kind": b.kind, "supplier_name": b.supplier_name,
            "supplier_id": b.supplier_id, "received_on": b.received_on.isoformat() if b.received_on else None,
            "total_cost": float(b.total_cost or 0), "cars_count": b.cars_count, "note": b.note,
            "purchase_order": {"id": po.id, "number": po.number, "status": po.status} if po else None,
            "created_at": b.created_at.isoformat() if b.created_at else None, "rows": rows}


def _allocate(rows: list[BatchRowIn], total_cost: float) -> list[float]:
    """سعر الوحدة لو مكتوب، والباقي بالتساوي على اللي من غير سعر — والفرق الأخير على آخر صف.

    القسمة بتقرّب لقرشين، والكسر بيترحّل على آخر عربية من غير سعر عشان مجموع الصفوف
    يساوي إجمالي الدفعة بالقرش من غير ما نلمس أي سعر مكتوب بإيده.
    """
    written = [float(r.unit_price) for r in rows if r.unit_price is not None]
    if written and sum(written) > total_cost + 0.005:
        raise HTTPException(422, "مجموع أسعار الوحدات أكبر من إجمالي تكلفة الدفعة")
    free = [i for i, r in enumerate(rows) if r.unit_price is None]
    costs = [float(r.unit_price) if r.unit_price is not None else 0.0 for r in rows]
    rest = round(total_cost - sum(written), 2)
    if not free:
        if abs(rest) > 0.005:
            raise HTTPException(422, "كل العربيات ليها سعر وحدة — مجموعها لازم يساوي إجمالي الدفعة")
        return costs
    if rest < 0:
        raise HTTPException(422, "إجمالي الدفعة أقل من مجموع أسعار الوحدات المكتوبة")
    share = round(rest / len(free), 2)
    for i in free:
        costs[i] = share
    # الكسر بيترحّل على آخر عربية مقسومة، فيفضل المجموع مساوي للإجمالي بالقرش
    costs[free[-1]] = round(costs[free[-1]] + (rest - share * len(free)), 2)
    return costs


@router.post("", status_code=201)
def create_batch(payload: BatchIn, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    """استلام دفعة: بتعمل كارت لكل عربية + أمر شراء واحد، والكل في نفس المعاملة."""
    kind = (payload.kind or "used").strip().lower()
    if kind not in KINDS:
        raise HTTPException(400, "نوع الدفعة لازم يكون جديدة أو مستعملة")
    rows = payload.rows
    if not rows:
        raise HTTPException(400, "الدفعة فاضية — ضيف عربية واحدة على الأقل")
    for i, r in enumerate(rows, 1):
        if not (r.brand or "").strip() or not (r.model or "").strip():
            raise HTTPException(400, f"الصف {i}: اكتب ماركة وموديل العربية")
        plate = (r.plate_no or "").strip()
        if kind == "used" and not plate:
            raise HTTPException(400, f"الصف {i}: رقم اللوحة مطلوب في الدفعة المستعملة")
        if kind == "new" and plate:
            raise HTTPException(400, f"الصف {i}: العربية الجديدة مالهاش لوحة — امسح خانة اللوحة")
    # الشاسيه والموتور: التكرار بيتمنع لو مكتوب — سواء جوه الدفعة نفسها أو على عربية موجودة
    seen: dict[str, int] = {}
    for i, r in enumerate(rows, 1):
        for field, value in (("شاسيه", r.chassis_no), ("موتور", r.engine_no)):
            key = (value or "").strip().upper()
            if not key:
                continue
            if key in seen:
                raise HTTPException(409, f"الصف {i}: رقم ال{field} مكرر مع الصف {seen[key]} — العربية مش بتتسجل مرتين")
            seen[key] = i
    costs = _allocate(rows, float(payload.total_cost or 0))

    company = db.scalar(select(Company).order_by(Company.id).limit(1))
    if company is None:
        raise HTTPException(400, "مفيش شركة مسجلة")
    wh = _default_warehouse(db, company.id)
    if wh is None:
        raise HTTPException(400, "مفيش مخزن رئيسي — اعمل مخزن الأول من الإعدادات")
    supplier_id = payload.supplier_id
    if supplier_id is not None:
        s = db.get(Supplier, supplier_id)
        if s is None or s.company_id != company.id:
            raise HTTPException(422, "المورد مش موجود")
    elif (payload.supplier_name or "").strip():
        # نفس قاعدة فاتورة الشراء: المورد لازم يكون مسجل — الآجل بيتحسب على حسابه.
        wanted = (payload.supplier_name or "").strip()
        s = db.scalar(select(Supplier).where(Supplier.company_id == company.id,
                                             func.lower(Supplier.name) == wanted.lower(),
                                             Supplier.is_active.is_(True)))
        if s is None:
            raise HTTPException(422, f"المورد «{wanted}» مش مسجل — سجّله من زرار «إضافة مورد» واختاره")
        supplier_id = s.id
    n = db.scalar(select(func.count(CarBatch.id)).where(CarBatch.company_id == company.id)) + 1
    received_on = payload.received_on or date.today()
    batch = CarBatch(company_id=company.id, number=f"BAT-{n:06d}", kind=kind,
                     supplier_name=payload.supplier_name, supplier_id=supplier_id,
                     received_on=received_on, total_cost=float(payload.total_cost or 0),
                     cars_count=len(rows), note=payload.note, created_by_id=user.id)
    flush_or_409(db, batch)

    # مورد الدفعة: تليفونه بيروح لملف العربية (عشان الدين يتربط بنفس المورد)، وطريقة الدفع
    # الافتراضية آجل عليه — دفعة عربيات من مورد مش بتتدفع كاش من الدرج.
    sup_phone = None
    sup_name = (payload.supplier_name or "").strip() or None
    if supplier_id:
        _sup = db.get(Supplier, supplier_id)
        sup_phone = _sup.phone if _sup else None
        # اسم المورد المسجّل بيمشي مع كل عربية، عشان الدين يتربط بالمورد نفسه مش بحساب عام
        sup_name = (_sup.name if _sup else None) or sup_name
    pay_code = payload.paid_from or ("2000" if (supplier_id or (payload.supplier_name or "").strip()) else "1000")

    made: list[dict] = []
    for pos, r in enumerate(rows):
        car = _register_car(db, user, CarCreateIn(
            brand=r.brand.strip(), model=r.model.strip(), trim=r.trim, model_year=r.model_year,
            color=r.color, plate_no=(r.plate_no or "").strip() or None,
            vin=(r.chassis_no or "").strip() or None, engine_no=(r.engine_no or "").strip() or None,
            status="available", car_kind=kind, purchase_date=received_on,
            purchase_price=costs[pos], asking_price=r.asking_price,
            asking_price_max=r.asking_price_max, seller_name=sup_name,
            seller_phone=sup_phone,
            paid_from=pay_code,
            notes=f"دفعة {batch.number}"), post_purchase=True, require_ids=False)
        db.add(CarBatchLine(batch_id=batch.id, position=pos + 1, product_id=car["product_id"],
                            variant_id=car["variant_id"], brand=r.brand.strip(), model=r.model.strip(),
                            trim=r.trim, model_year=r.model_year, color=r.color,
                            plate_no=(r.plate_no or "").strip() or None,
                            chassis_no=(r.chassis_no or "").strip() or None,
                            engine_no=(r.engine_no or "").strip() or None,
                            unit_price=r.unit_price, asking_price=r.asking_price,
                            asking_price_max=r.asking_price_max, cost=costs[pos]))
        made.append(car)

    # أمر شراء واحد للدفعة كلها: مستند بس (ما بيحركش مخزون ولا بيكتب قيد) — الحركة والقيد اتعملوا مع كل عربية
    pn = db.scalar(select(func.count(PurchaseOrder.id)).where(PurchaseOrder.company_id == company.id)) + 1
    po = PurchaseOrder(company_id=company.id, number=f"ORD-{pn:06d}", warehouse_id=wh.id,
                       supplier_id=supplier_id, supplier_name=payload.supplier_name, status="draft",
                       note=f"دفعة عربيات {batch.number} — {len(rows)} عربية", created_by_id=user.id)
    flush_or_409(db, po)
    for car in made:
        flush_or_409(db, PurchaseOrderLine(order_id=po.id, variant_id=car["variant_id"], qty_ordered=1))
    batch.purchase_order_id = po.id
    db.flush()
    log_audit(db, user=user, action="create", entity="car_batches", entity_id=str(batch.id),
              after={"number": batch.number, "kind": kind, "cars": len(rows), "total_cost": float(batch.total_cost or 0)})
    db.commit()
    return _out(db, batch)


@router.get("")
def list_batches(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.scalars(select(CarBatch).order_by(CarBatch.id.desc()).limit(100)).all()
    return {"batches": [{"id": b.id, "number": b.number, "kind": b.kind, "supplier_name": b.supplier_name,
                         "received_on": b.received_on.isoformat() if b.received_on else None,
                         "total_cost": float(b.total_cost or 0), "cars_count": b.cars_count,
                         "purchase_order_id": b.purchase_order_id} for b in rows]}


@router.get("/{batch_id}")
def get_batch(batch_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    b = db.get(CarBatch, batch_id)
    if b is None:
        raise HTTPException(404, "الدفعة مش موجودة")
    return _out(db, b)
