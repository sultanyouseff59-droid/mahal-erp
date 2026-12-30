"""Phase 2E purchases API: supplier invoices. Posting adds stock through the shared
ledger (kind 'purchase') in the same transaction, capturing unit cost for later COGS.
Invoice numbers are sequential per company under a company row lock."""
import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services.access import has_permission
from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import business_date
from app.models import (Company, Product, ProductVariant, PurchaseInvoice,
                        PurchaseInvoiceLine, PurchasePayment, Supplier, User)
from app.schemas.purchases import PurchaseCreate, PurchaseLineOut, PurchaseOut
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import post_entry
from app.services.posting import ZERO, purchase_lines, resolve_tenders
from app.services.stock import (ensure_variant_active, add_cost_pool, apply_move, brand_scope, check_variant_scope,
                                check_warehouse_scope, get_warehouse, resolve_variant,
                                visible_warehouse_ids)

router = APIRouter(prefix="/purchases", tags=["purchases"])

VIEW = require_permission("purchases.view")
CREATE = require_permission("purchases.create")

TWO_PLACES = Decimal("0.01")


def _money(x: Decimal) -> Decimal:
    return x.quantize(TWO_PLACES)


def _purchase_out(db: Session, invoice: PurchaseInvoice) -> PurchaseOut:
    lines = db.scalars(select(PurchaseInvoiceLine)
                       .where(PurchaseInvoiceLine.invoice_id == invoice.id)
                       .order_by(PurchaseInvoiceLine.id)).all()
    out = PurchaseOut.model_validate(invoice)
    # اسم الصنف مع كل سطر — من غير كده أي شاشة بتعرض variant_id لوحدها («#1»)
    from app.models import ProductVariant as _PV
    _names = {v.id: p.name for v, p in db.execute(
        select(_PV, Product).join(Product, Product.id == _PV.product_id)
        .where(_PV.id.in_([l.variant_id for l in lines] or [0]))).all()}
    for _l in lines:
        _l.product_name = _names.get(_l.variant_id)
    out.lines = lines
    pays = db.scalars(select(PurchasePayment).where(PurchasePayment.invoice_id == invoice.id)
                      .order_by(PurchasePayment.id)).all()
    out.payments = pays
    # المدفوع على المستند = الدفعات المسجلة عند الشراء + دفعات المورد اللي اتحصّلت بعد كده
    # (سند صرف مربوط بالفاتورة). الحالة في الشاشة بتتحسب من الرقم ده، مش من رصيد ٢٠٠٠.
    from app.models import PartyPayment
    later = db.scalar(select(func.coalesce(func.sum(PartyPayment.amount), 0))
                      .where(PartyPayment.purchase_invoice_id == invoice.id)) or Decimal(0)
    out.amount_paid = sum((p.amount for p in pays), Decimal(0)) + Decimal(str(later or 0))
    # المتبقي = الإجمالي − المدفوع − المرتجعات. المرتجع على فاتورة آجلة بيقلّل اللي علينا
    # للمورد، فمن غيره الفاتورة كانت تفضل تقول «متبقي 1,100» بعد ما رجّعنا بضاعة بـ550.
    from app.models import PurchaseReturn
    credited = db.scalar(select(func.coalesce(func.sum(PurchaseReturn.total), 0))
                         .where(PurchaseReturn.invoice_id == invoice.id)) or Decimal(0)
    out.returns_total = credited
    # حالة الدفع المقروءة: الفاتورة اللي اتردّت كلها «مرتجعة» مش «مدفوعة»، والمتبقي صفر في الحالتين.
    # من غير التمييز ده كان المستند بيردّ بالكامل ويقول «مدفوعة» وكأن فلوسه اتدفعت.
    from app.models import PurchaseReturn as _PR
    live_returns = db.scalar(select(func.coalesce(func.sum(_PR.total), 0))
                             .where(_PR.invoice_id == invoice.id, _PR.canceled_at.is_(None))) or Decimal(0)
    out.returns_total = Decimal(str(live_returns or 0))
    out.balance_due = invoice.total - out.amount_paid - out.returns_total
    if invoice.total and Decimal(str(live_returns or 0)) >= Decimal(str(invoice.total)) - Decimal("0.005"):
        out.payment_status = "returned"
    elif Decimal(str(live_returns or 0)) > Decimal("0.005"):
        out.payment_status = "part_return"
    elif out.balance_due <= Decimal("0.005"):
        out.payment_status = "paid"
    elif out.amount_paid > Decimal("0.005"):
        out.payment_status = "part_paid"
    else:
        out.payment_status = "unpaid"
    return out


class PurchaseLineRedacted(PurchaseLineOut):
    unit_cost: Decimal | None = None
    line_total: Decimal | None = None


class PurchaseRedacted(PurchaseOut):
    lines: list[PurchaseLineRedacted] = []
    total: Decimal | None = None
    amount_paid: Decimal | None = None
    balance_due: Decimal | None = None


@router.post("/invoices", response_model=PurchaseRedacted | PurchaseOut, status_code=201)
def post_invoice(data: PurchaseCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(CREATE)):
    warehouse = get_warehouse(db, data.warehouse_id)
    check_warehouse_scope(db, user, "purchases.create", warehouse)
    brand_ids = brand_scope(db, user, "purchases.create")
    seen: set[int] = set()
    resolved = []
    for line in data.lines:
        variant = resolve_variant(db, line.variant_id, line.barcode)
        if variant.id in seen:
            raise HTTPException(422, "Duplicate variant in lines")
        seen.add(variant.id)
        check_variant_scope(db, user, variant, brand_ids)
        ensure_variant_active(db, variant)
        resolved.append((variant, line))

    supplier = None
    if data.supplier_id is not None:
        supplier = db.get(Supplier, data.supplier_id)
        if supplier is None or not supplier.is_active or supplier.company_id != warehouse.company_id:
            raise HTTPException(422, "المورد اللي اخترته مش موجود أو موقوف — اختار مورد تاني")
    elif (data.supplier_name or "").strip():
        # المورد لازم يكون مسجل: اسم مكتوب بإيد مش حساب، والآجل عليه بيروح لصاحب مش موجود.
        wanted = (data.supplier_name or "").strip()
        supplier = db.scalar(select(Supplier).where(Supplier.company_id == warehouse.company_id,
                                                    func.lower(Supplier.name) == wanted.lower(),
                                                    Supplier.is_active.is_(True)))
        if supplier is None:
            raise HTTPException(422, f"المورد «{wanted}» مش مسجل — سجّله من زرار «إضافة مورد» واختاره")

    company = db.scalar(select(Company).where(Company.id == warehouse.company_id).with_for_update())
    # الرقم من آخر رقم مستخدم فعلاً (مش من عدّاد)، ولو جهازين حجزوا نفس الرقم في نفس اللحظة
    # بنعيد المحاولة برقم جديد بدل ما نرجع 409 للمستخدم. الترقيم لازم يفضل متسلسل ومفيش تكرار.
    invoice = None
    for _attempt in range(6):
        last = db.scalar(select(func.max(PurchaseInvoice.number))
                         .where(PurchaseInvoice.company_id == company.id))
        try:
            seq = int(str(last).split("-")[-1]) + 1 if last else 1
        except (TypeError, ValueError):
            seq = 1
        candidate = PurchaseInvoice(company_id=company.id, number=f"PO-{seq:06d}", warehouse_id=warehouse.id,
                                    supplier_name=(supplier.name if supplier else None),
                                    supplier_id=supplier.id if supplier else None, total=0, note=data.note,
                                    comment=data.comment, due_date=data.due_date,
                                    remind_every_days=data.remind_every_days, created_by_id=user.id)
        try:
            flush_or_409(db, candidate)
            invoice = candidate
            break
        except HTTPException:
            db.rollback()
            company = db.scalar(select(Company).where(Company.id == warehouse.company_id).with_for_update())
            import time as _t
            _t.sleep(0.05 * (_attempt + 1))
    if invoice is None:
        raise HTTPException(409, "مش قادر أخصص رقم فاتورة — جرّب تاني بعد لحظة")
    number = invoice.number
    db.refresh(invoice)

    total = Decimal(0)
    inventory_by_brand: dict[int, Decimal] = {}
    for variant, line in resolved:
        move, _ = apply_move(db, warehouse, variant, "purchase", line.qty, user,
                             f"invoice {number}")
        add_cost_pool(db, variant.id, line.qty, line.unit_cost)
        variant.wholesale_price = _money(line.unit_cost)
        if line.retail_price is not None:
            variant.retail_price = _money(line.retail_price)
        if line.min_price is not None:
            variant.min_price = _money(line.min_price)
        if variant.min_price is not None and variant.min_price > variant.retail_price:
            raise HTTPException(422, "min_price cannot be above retail_price")
        line_total = _money(line.qty * line.unit_cost)
        total += line_total
        brand_id = db.get(Product, variant.product_id).brand_id
        inventory_by_brand[brand_id] = inventory_by_brand.get(brand_id, ZERO) + line_total
        flush_or_409(db, PurchaseInvoiceLine(invoice_id=invoice.id, variant_id=variant.id,
                                             qty=line.qty, unit_cost=_money(line.unit_cost),
                                             line_total=line_total, move_id=move.id,
                                             type_fields=json.dumps(line.type_fields, ensure_ascii=False)
                                             if line.type_fields else None))
    tax = _money(total * (data.tax_rate or Decimal(0)) / Decimal(100))
    invoice.tax_rate = _money(data.tax_rate or Decimal(0))
    invoice.tax_amount = tax
    invoice.total = _money(total + tax)
    flush_or_409(db, invoice)
    try:
        tenders, unpaid = resolve_tenders(db, company.id, data.payments, invoice.total)
    except HTTPException:
        db.rollback()  # nothing of this document survives a refused payment
        raise
    if unpaid > 0 and supplier is None:
        db.rollback()
        raise HTTPException(422, "الشراء الآجل أو المدفوع جزء منه محتاج مورد — اختار المورد من قايمة الموردين الأول")
    for tender in tenders:
        method, amount = tender
        flush_or_409(db, PurchasePayment(invoice_id=invoice.id, method_id=method.id, amount=amount, wallet_id=tender.wallet_id))
    post_entry(db, company_id=company.id, entry_date=business_date(),
               lines=purchase_lines(inventory_by_brand=inventory_by_brand, tenders=tenders, unpaid=unpaid,
                                    supplier_id=invoice.supplier_id, tax=tax),
               source_type="purchase_invoice", source_id=invoice.id, memo=f"فاتورة شراء {number}", user_id=user.id)
    log_audit(db, user=user, action="create", entity="purchase_invoices", entity_id=invoice.id,
              after=snapshot(invoice), request=request)
    db.commit()
    return _redact(db, user, _purchase_out(db, invoice))


def cost_right(db: Session, user: User) -> bool:
    """Purchase cost and totals are financial detail (owner decision): visible with cogs.view or
    financial_statements.view. Quantities and the document itself stay for everyone with purchases.view."""
    return has_permission(db, user, "cogs.view") or has_permission(db, user, "financial_statements.view")


def _redact(db: Session, user: User, out: PurchaseOut):
    if cost_right(db, user):
        return out
    d = out.model_dump()
    d["lines"] = [{**l, "unit_cost": None, "line_total": None} for l in d["lines"]]
    d.update(total=None, amount_paid=None, balance_due=None, payments=[])
    return PurchaseRedacted.model_validate(d)


@router.get("/invoices", response_model=list[PurchaseRedacted | PurchaseOut])
def list_invoices_route(warehouse_id: int | None = None, limit: int = 100,
                        db: Session = Depends(get_db), user: User = Depends(VIEW)):
    return [_redact(db, user, o) for o in list_invoices(warehouse_id, limit, db, user)]


def list_invoices(warehouse_id: int | None = None, limit: int = 100,
                  db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(PurchaseInvoice).order_by(PurchaseInvoice.id.desc()).limit(min(limit, 500))
    if warehouse_id is not None:
        check_warehouse_scope(db, user, "purchases.view", get_warehouse(db, warehouse_id))
        stmt = stmt.where(PurchaseInvoice.warehouse_id == warehouse_id)
    invoices = db.scalars(stmt).all()
    wh_ids = visible_warehouse_ids(db, user, "purchases.view")
    brand_ids = brand_scope(db, user, "purchases.view")
    out = []
    for invoice in invoices:
        result = _purchase_out(db, invoice)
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


# ---------------- attachments (a scanned invoice or a photo) ----------------
import os  # noqa: E402
import uuid  # noqa: E402

from fastapi import File, UploadFile  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

from app.models import PurchaseInvoiceAttachment  # noqa: E402

ALLOWED_ATTACHMENTS = {"image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf"}
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024


def _attachment_root() -> str:
    env = os.environ.get("MAM_ATTACHMENT_DIR")
    if env:
        return env
    try:  # next to the database file, i.e. inside the per-user app-data folder
        from app.core.database import engine
        db = engine.url.database if engine.dialect.name == "sqlite" else None
        if db:
            return os.path.join(os.path.dirname(os.path.abspath(db)), "attachments")
    except Exception:
        pass
    return "attachments"


def attachment_dir(invoice_id: int, legacy: bool = False) -> str:
    root = "attachments" if legacy else _attachment_root()
    return os.path.join(root, "purchases", str(invoice_id))


def _attachment_out(a: PurchaseInvoiceAttachment) -> dict:
    return {"id": a.id, "invoice_id": a.invoice_id, "filename": a.filename, "mime": a.mime,
            "size": a.size, "url": "/api/v1/purchases/invoices/%s/attachments/%s/file" % (a.invoice_id, a.id)}


def _invoice_for(db: Session, user: User, invoice_id: int, perm: str) -> PurchaseInvoice:
    invoice = db.get(PurchaseInvoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found")
    check_warehouse_scope(db, user, perm, get_warehouse(db, invoice.warehouse_id))
    return invoice


@router.get("/invoices/{invoice_id}", response_model=PurchaseRedacted | PurchaseOut)
def get_invoice_route(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """One purchase invoice by id, the same shape the list returns."""
    invoice = db.get(PurchaseInvoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Purchase not found")
    check_warehouse_scope(db, user, "purchases.view", get_warehouse(db, invoice.warehouse_id))
    return _redact(db, user, _purchase_out(db, invoice))


@router.get("/invoices/{invoice_id}/attachments", response_model=list[dict])
def list_attachments(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    _invoice_for(db, user, invoice_id, "purchases.view")
    rows = db.scalars(select(PurchaseInvoiceAttachment)
                      .where(PurchaseInvoiceAttachment.invoice_id == invoice_id)
                      .order_by(PurchaseInvoiceAttachment.id)).all()
    return [_attachment_out(a) for a in rows]


@router.post("/invoices/{invoice_id}/attachments", response_model=dict, status_code=201)
async def upload_attachment(invoice_id: int, file: UploadFile = File(...),
                            db: Session = Depends(get_db), user: User = Depends(CREATE)):
    _invoice_for(db, user, invoice_id, "purchases.create")
    mime = (file.content_type or "").lower()
    if mime not in ALLOWED_ATTACHMENTS:
        raise HTTPException(422, "Only a PDF file or an image can be attached")
    data = await file.read()
    if not data:
        raise HTTPException(422, "The file is empty")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(422, "The file is larger than 10 MB")
    folder = attachment_dir(invoice_id)
    os.makedirs(folder, exist_ok=True)
    name = uuid.uuid4().hex
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(data)
    row = PurchaseInvoiceAttachment(invoice_id=invoice_id, filename=(file.filename or "attachment")[:255],
                                    mime=mime, size=len(data), stored_name=name, uploaded_by_id=user.id)
    flush_or_409(db, row)
    db.commit()
    db.refresh(row)
    log_audit(db, user=user, action="create", entity="purchase_invoice_attachment", entity_id=row.id, after={"invoice_id": invoice_id, "filename": row.filename})
    return _attachment_out(row)


@router.get("/invoices/{invoice_id}/attachments/{attachment_id}/file")
def download_attachment(invoice_id: int, attachment_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    _invoice_for(db, user, invoice_id, "purchases.view")
    row = db.get(PurchaseInvoiceAttachment, attachment_id)
    if row is None or row.invoice_id != invoice_id:
        raise HTTPException(404, "Attachment not found")
    path = os.path.join(attachment_dir(invoice_id), row.stored_name)
    if not os.path.isfile(path):  # files saved by older builds sit in the program folder
        path = os.path.join(attachment_dir(invoice_id, legacy=True), row.stored_name)
    if not os.path.isfile(path):
        raise HTTPException(404, "The attached file is missing from the disk")
    return FileResponse(path, media_type=row.mime, filename=row.filename)


@router.delete("/invoices/{invoice_id}/attachments/{attachment_id}", status_code=204)
def delete_attachment(invoice_id: int, attachment_id: int, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    _invoice_for(db, user, invoice_id, "purchases.create")
    row = db.get(PurchaseInvoiceAttachment, attachment_id)
    if row is None or row.invoice_id != invoice_id:
        raise HTTPException(404, "Attachment not found")
    path = os.path.join(attachment_dir(invoice_id), row.stored_name)
    if not os.path.isfile(path):  # files saved by older builds sit in the program folder
        path = os.path.join(attachment_dir(invoice_id, legacy=True), row.stored_name)
    db.delete(row)
    db.commit()
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass
    log_audit(db, user=user, action="delete", entity="purchase_invoice_attachment", entity_id=attachment_id, before={"invoice_id": invoice_id, "filename": row.filename})
    return None
