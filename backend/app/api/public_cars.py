"""صفحة العربية العامة: /c/<code> — يفتحها أي موبايل من الـQR على الملصق، من غير حساب.

بترجّع سعر البيع والمواصفات والصور بس. مفيش سعر شراء ولا تكلفة ولا أي رقم داخلي،
ومفيش أي عملية كتابة — قراءة فقط.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import CarDetail, CarPhoto, Product

router = APIRouter(tags=["public"])

STATUS_AR = {
    "ready": "متاحة", "available": "متاحة", "available_for_sale": "متاحة", "under_purchase": "متاحة",
    "in_preparation": "تحت التجهيز", "under_inspection": "تحت الفحص", "service": "في الورشة",
    "reserved": "محجوزة", "sold": "مباعة", "delivered": "تم التسليم", "returned": "مرتجعة",
}


@router.get("/public/cars/{code}")
def public_car(code: str, db: Session = Depends(get_db)):
    """بيانات العربية للعرض العام. مفيش تسجيل دخول، ومفيش أي رقم داخلي."""
    key = (code or "").strip()
    detail = None
    prod = db.scalar(select(Product).where(Product.code == key))
    if prod is not None:
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == prod.id))
    if detail is None:
        # كمان بالرقم: /c/12
        if key.isdigit():
            detail = db.get(CarDetail, int(key))
            prod = db.get(Product, detail.product_id) if detail is not None else None
    if detail is None or prod is None:
        return {"found": False}

    photos = db.scalars(select(CarPhoto).where(CarPhoto.product_id == prod.id)
                        .order_by(CarPhoto.is_primary.desc(), CarPhoto.position, CarPhoto.id)).all()
    asking = None
    variant = None
    try:
        from app.models import ProductVariant
        variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == prod.id,
                                                        ProductVariant.is_active.is_(True)))
        if variant is not None and variant.retail_price:
            asking = float(variant.retail_price)
    except Exception:
        asking = None
    status = (detail.status or "available").strip().lower()
    return {
        "found": True,
        "code": prod.code,
        "brand": detail.brand_text,
        "model": detail.model,
        "trim": detail.trim,
        "year": detail.model_year,
        "color": detail.color_text,
        "odometer_km": float(detail.odometer_km) if detail.odometer_km is not None else None,
        "gearbox": detail.gearbox,
        "fuel": detail.fuel,
        "engine_cc": detail.engine_cc,
        "price": asking,
        "status": status,
        "status_ar": STATUS_AR.get(status, "متاحة"),
        "photos": [p.image for p in photos if p.image],
    }
