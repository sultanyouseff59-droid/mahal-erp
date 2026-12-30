from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import assistant, desktop, labels, lists, accounting_core, accounting_ext, mobile, scan_bridge, treasury, accounting, asset_posting, assets, audit, auth, hr, hr_masters, inventory, reports, statements, organization, products, purchases, sales, users, ledger, returns, documents, admin_reset, branding, product_import, shift, exchange, purchase_orders, corrections, credit, manual_accounting, wallets, ui, modules, industry, features, clothing, cars, car_deals, electronics, restaurants, furniture
from app.core.config import settings
from app.core.database import engine, get_db
from app.core.errors import ARABIC, to_arabic
from app.core.schema_guard import ensure_schema
from app.services import autobackup, phone_door, tailscale, tunnel

settings.validate_for_production()

# Bring an older database up to the models before the first request: the app must open, not fail,
# on an install whose data file predates a column (this is what made «إضافة عميل» crash).
ensure_schema(engine)

app = FastAPI(
    title=settings.app_name, version="0.1.0",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _fix_account_sides():
    """One-time data fix for installs that predate the normal-side column: the side follows the
    account type, except the two contra accounts (accumulated depreciation, sales returns)."""
    from sqlalchemy import text as _t
    from app.core.database import SessionLocal
    db = SessionLocal()
    try:
        db.execute(_t("UPDATE accounts SET normal_side = CASE "
                      "WHEN code IN ('1590','4100') THEN 'debit' "
                      "WHEN type IN ('asset','expense') THEN 'debit' ELSE 'credit' END "
                      "WHERE normal_side IS NULL OR normal_side = '' "
                      "OR (code NOT IN ('1590','4100') AND normal_side = 'debit' AND type IN ('liability','equity','revenue'))"))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


@app.on_event("startup")
def _migrate_car_fields_to_attributes():
    """نسخة واحدة من حقول العربية من car_details لجدول السمات، عشان الفورم يقرا من مصدر واحد.

    نسخ مش نقل: صف العربية في car_details بيفضل زي ما هو. ولو السمة موجودة مش بنكتبها تاني،
    فالشغلانة دي آمنة تتشغل كل مرة يشتغل فيها البرنامج."""
    from sqlalchemy import select as _s
    from app.core.database import SessionLocal
    from app.models import CarDetail, Company, CustomFieldValue
    db = SessionLocal()
    try:
        cid = db.scalar(_s(Company.id).limit(1))
        if cid is None:
            return
        for d in db.scalars(_s(CarDetail)).all():
            pairs = (("chassis_no", "text", d.chassis_no), ("engine_no", "text", d.engine_no),
                     ("model_year", "number", d.model_year), ("odometer_km", "number", d.odometer_km),
                     ("plate_no", "text", d.plate_no), ("inspection_due", "date", d.inspection_due),
                     ("status", "text", d.status), ("notes", "text", d.notes))
            for key, kind, val in pairs:
                if val is None or (isinstance(val, str) and not val.strip()):
                    continue
                exists = db.scalar(_s(CustomFieldValue.id).where(
                    CustomFieldValue.company_id == cid, CustomFieldValue.entity == "item",
                    CustomFieldValue.entity_id == d.product_id, CustomFieldValue.field_key == key))
                if exists:
                    continue
                row = CustomFieldValue(company_id=cid, entity="item", entity_id=d.product_id, field_key=key)
                if kind == "number":
                    row.value_number = val
                elif kind == "date":
                    row.value_date = val
                else:
                    row.value_text = str(val)
                db.add(row)
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


@app.on_event("startup")
def _start_autobackup():
    """A copy of the database on a schedule, so nobody has to remember to press a button."""
    autobackup.start()
    # One fixed door on the shop network for the phone page, then the internet door in front of it.
    phone_door.start()
    tunnel.start()
    # The https name from the private network: the one door that does not depend on the shop's
    # router handing out sane addresses.
    tailscale.start()
    # Discovery: any other showroom PC asks on the local network and this laptop answers with the
    # address its web server is really on, so the join script writes it down with nobody typing an IP.
    try:
        from app.services import discovery as _discovery
        _discovery.start()
    except Exception:
        pass


@app.on_event("startup")
def _warmup_reads():
    """تسخين القراءات الثقيلة قبل أول واحد يفتح البرنامج.

    اللي كان بيحصل: أول ما الـAPI يقوم (بعد أي إعادة تشغيل)، شاشة الأقساط وتقرير النواقص
    كانوا بيرجعوا 500 لثواني، وبعدها يشتغلوا عادي — سباق تهيئة. المستخدم كان بيشوف شريط
    أحمر أول ما يفتح البرنامج الصبح. الحل: نفس الاستعلامات تتشغل مرة في الخلفية عند القيام،
    وبإعادة محاولة، فمفيش أول طلب بيدفع التمن ده. الفشل هنا بيتسجل ومش بيوقف البرنامج."""
    import logging
    import threading
    import time as _time

    def _run():
        log = logging.getLogger("mam.warmup")
        for attempt in range(3):
            db = None
            try:
                from app.core.database import SessionLocal
                from app.api.reports import _low_items
                from app.models import CarInstallmentPart, CarInstallmentPlan, Product
                from sqlalchemy import select as _s
                db = SessionLocal()
                db.execute(_s(1))
                _low_items(db, None, 2, 6)
                db.execute(_s(CarInstallmentPart.id).join(
                    CarInstallmentPlan, CarInstallmentPlan.id == CarInstallmentPart.plan_id)
                    .outerjoin(Product, Product.id == CarInstallmentPlan.product_id).limit(1)).all()
                db.close()
                log.info("warmup done")
                return
            except Exception as exc:  # never block startup
                try:
                    db.close() if db is not None else None
                except Exception:
                    pass
                log.warning("warmup attempt %d failed: %s", attempt + 1, exc)
                _time.sleep(1.5)

    threading.Thread(target=_run, name="mahal-warmup", daemon=True).start()


@app.on_event("shutdown")
def _stop_autobackup():
    autobackup.stop()
    tunnel.stop()
    tailscale.stop()


@app.middleware("http")
async def _scan_cors(request, call_next):
    """The phone page is served through a local door, a tunnel and a private-network name, so its
    origin is never the same twice. The scanner endpoints answer any origin; nothing else does."""
    path = request.url.path or ""
    if not (path.startswith("/api/scan") or path.startswith("/api/v1/scan")):
        return await call_next(request)
    if request.method == "OPTIONS":
        from starlette.responses import Response
        return Response(status_code=204, headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-MAM-Token, Authorization",
            "Access-Control-Max-Age": "600",
        })
    resp = await call_next(request)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.exception_handler(StarletteHTTPException)
async def _arabic_errors(request: Request, exc: StarletteHTTPException):
    """Every refusal reaches the shop in Arabic, whatever raised it."""
    detail = exc.detail
    body = {"detail": to_arabic(detail)}
    # الرسالة الأصلية بتيجي في code للدعم بس لما تكون عربية أصلاً — النص الإنجليزي
    # الداخلي مبيخرجش للشاشة أبدًا.
    if isinstance(detail, str) and ARABIC.search(detail):
        body["code"] = detail
    return JSONResponse(body, status_code=exc.status_code, headers=getattr(exc, "headers", None))


# the field names a shop person sees, so a rejected form says which box is wrong
FIELD_AR = {
    "email": "الإيميل", "name": "الاسم", "full_name": "الاسم", "phone": "التليفون",
    "vin": "رقم الشاسيه", "chassis_no": "رقم الشاسيه", "engine_no": "رقم الموتور",
    "plate_no": "رقم اللوحة",
    "password": "كلمة السر", "username": "اسم المستخدم", "code": "الكود", "sku": "كود الصنف",
    "barcode": "الباركود", "qty": "الكمية", "counted_qty": "الكمية المعدودة", "unit_price": "السعر",
    "price": "السعر", "min_price": "أقل سعر", "retail_price": "سعر البيع", "wholesale_price": "سعر الجملة",
    "amount": "المبلغ", "discount": "الخصم", "discount_pct": "نسبة الخصم", "note": "الملاحظة",
    "customer_name": "اسم العميل", "supplier_name": "اسم المورد", "lines": "بنود المستند",
    "method_code": "طريقة الدفع", "due_date": "تاريخ الاستحقاق", "branch_id": "الفرع",
    "brand_id": "الماركة", "warehouse_id": "المخزن", "role_id": "الدور", "user_id": "المستخدم",
    "remind_every_days": "مدة التذكير", "title": "العنوان", "reason": "السبب", "status": "الحالة",
    "from_warehouse_id": "المخزن المرسل", "to_warehouse_id": "المخزن المستلم", "variant_id": "الصنف",
    "invoice_id": "الفاتورة", "supplier_id": "المورد", "customer_id": "العميل", "date": "التاريخ",
    "unit_cost": "سعر الشراء (التكلفة)", "cost": "التكلفة", "paid_amount": "المبلغ المدفوع",
    "quantity": "الكمية", "opening_balance": "الرصيد الافتتاحي", "tax_rate": "نسبة الضريبة",
    "salary": "الراتب", "base": "الأساسي", "bonus": "الحافز", "deduction": "الخصم",
    "counted": "الكمية المعدودة", "count": "العدد", "days": "عدد الأيام", "limit": "الحد",
    "useful_life_months": "العمر الإنتاجي (بالشهور)", "salvage_value": "قيمة الخردة",
    "note_ar": "الملاحظة", "min_qty": "أقل كمية", "max_discount_pct": "أقصى نسبة خصم",
}


def _field_ar(loc) -> str:
    for part in reversed(list(loc or ())):
        key = str(part)
        if key.isdigit() or key in ("body", "query", "path"):
            continue
        # Never leave a message without its field: an unknown box still gets named, in its own words,
        # instead of the message falling back to «فيه قيمة خارج الحد المسموح» with no field at all.
        return FIELD_AR.get(key) or f"«{key}»"
    return ""


@app.exception_handler(RequestValidationError)
async def _arabic_validation(request: Request, exc: RequestValidationError):
    """A form mistake says which box is wrong: «الإيميل مش صحيح» / «الاسم مطلوب»."""
    msgs: list[str] = []
    for e in exc.errors():
        field = _field_ar(e.get("loc"))
        typ = str(e.get("type", ""))
        ctx = e.get("ctx") or {}
        inner = str(ctx["error"]) if ctx.get("error") is not None else str(e.get("msg", ""))
        low = inner.lower()
        if "email" in low or "email" in typ:
            msgs.append("الإيميل مش صحيح")
        elif typ == "missing":
            msgs.append(f"{field} مطلوب" if field else "فيه حقل مطلوب ناقص")
        elif typ in ("int_parsing", "float_parsing", "decimal_parsing", "int_type", "float_type", "decimal_type"):
            msgs.append(f"{field} لازم يكون رقم" if field else "فيه قيمة لازم تكون رقم")
        elif typ in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
            msgs.append(f"{field} خارج الحد المسموح" if field else "فيه قيمة خارج الحد المسموح")
        elif ARABIC.search(inner):
            msgs.append(inner)
        else:
            mapped = to_arabic(inner)
            if mapped.startswith("حصل خطأ غير متوقع") and field:
                msgs.append(f"{field} غير صحيح")
            else:
                msgs.append(mapped)
    detail = "؛ ".join(dict.fromkeys(m for m in msgs if m)) or "البيانات ناقصة أو غير صحيحة"
    return JSONResponse({"detail": detail}, status_code=422)


@app.middleware("http")
async def module_guard(request: Request, call_next):
    """A module that is switched off is refused here, not only hidden in the screen."""
    from app.core.module_registry import route_owner
    from app.core.database import SessionLocal
    from app.services.modules import is_enabled

    path = request.url.path
    if path.startswith(API):
        owner = route_owner(path[len(API):] or "/")
        if owner:
            db = SessionLocal()
            try:
                if not is_enabled(db, owner):
                    return JSONResponse(
                        {"detail": "الوحدة دي مقفولة — فعّلها من إدارة الوحدات والأنشطة التجارية"},
                        status_code=403)
            finally:
                db.close()
    return await call_next(request)


API = "/api/v1"
from app.api.commissions import router as commissions_router
from app.api.public_cars import router as public_cars_router
from app.api.car_exchange import router as car_exchange_router
from app.api.car_refunds import router as car_refunds_router
from app.api.journal_drafts import router as journal_drafts_router
from app.api.car_batches import router as car_batches_router
for r in (assistant.router, desktop.router, auth.router, treasury.router, commissions_router, organization.router, product_import.router, products.router, mobile.router, scan_bridge.router, shift.router, shift.legacy, features.router, exchange.router, purchase_orders.router, corrections.router, credit.router, accounting_core.router, accounting_ext.router, manual_accounting.router, wallets.router, ui.router, modules.router, industry.router, clothing.router, car_batches_router, cars.router, car_deals.router, electronics.router, restaurants.router, furniture.router, users.router, audit.router, inventory.router, sales.router, purchases.router, accounting.router, hr.router, hr_masters.router, assets.router, asset_posting.router, reports.router, ledger.router, statements.router, returns.router, documents.router, admin_reset.router, branding.router, product_import.router, labels.router, lists.router):
    app.include_router(r, prefix=API)
app.include_router(public_cars_router, prefix=API)
app.include_router(car_exchange_router, prefix=API)
app.include_router(car_refunds_router, prefix=API)
app.include_router(journal_drafts_router, prefix=API)


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
