"""Printable documents (invoice with product names and SKUs) and Excel exports.
Documents reuse the exact scope checks of the list/get endpoints (warehouse and brand scope).
Exports need BOTH the export right and the view right of the data being exported, so a user
who may export cannot read what they could not otherwise see."""
from datetime import date

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import ledger as ledger_api
from app.api import purchases as purchases_api
from app.api import sales as sales_api
from app.api import statements as statements_api
from app.api.deps import require_permission
from app.core.database import get_db
from app.models import (Color, Company, Customer, PaymentMethod, Product, ProductVariant, PurchaseReturn, PurchaseReturnLine,
                        SalesReturn, SalesReturnLine, Size, User)
from app.services.xlsx import build_xlsx

router = APIRouter(tags=["documents"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXPORT = require_permission("reports.export")
FS_EXPORT = require_permission("financial_statements.export")
SALES_VIEW = require_permission("sales.view")
PUR_VIEW = require_permission("purchases.view")
ACC_VIEW = require_permission("accounting.view")


def _names(db: Session, variant_ids: list[int]) -> dict[int, dict]:
    out = {}
    if not variant_ids:
        return out
    rows = db.execute(select(ProductVariant, Product.name, Product.code, Size.name, Color.name)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .outerjoin(Size, Size.id == ProductVariant.size_id)
                      .outerjoin(Color, Color.id == ProductVariant.color_id)
                      .where(ProductVariant.id.in_(variant_ids))).all()
    for v, pname, pcode, sname, cname in rows:
        out[v.id] = {"product": pname, "product_code": pcode, "sku": v.sku, "size": sname, "color": cname}
    return out


def _company(db: Session) -> dict:
    c = db.scalar(select(Company).order_by(Company.id))
    return {"name": c.name if c else "", "currency": c.currency_code if c else ""}


def _doc(db: Session, inv, kind: str) -> dict:
    names = _names(db, [l.variant_id for l in inv.lines])
    lines = []
    for l in inv.lines:
        n = names.get(l.variant_id, {})
        price = l.unit_price if kind == "sales" else l.unit_cost
        total = l.qty * l.unit_price if kind == "sales" else l.line_total
        lines.append({"id": l.id, "variant_id": l.variant_id, "qty": l.qty, "unit_price": price,
                      "line_total": total, **n,
                      **({"list_price": l.list_price, "discount_amount": l.discount_amount, "discount_pct": l.discount_pct} if kind == "sales" else {}),
                      "label": " / ".join(x for x in [n.get("product"), n.get("sku"), n.get("size"), n.get("color")] if x)})
    if kind == "sales":
        rets = db.scalars(select(SalesReturn).where(SalesReturn.invoice_id == inv.id).order_by(SalesReturn.id)).all()
        rl = SalesReturnLine
        amt = lambda r: r.refund_total
        lamt = lambda x: x.refund_amount
    else:
        rets = db.scalars(select(PurchaseReturn).where(PurchaseReturn.invoice_id == inv.id).order_by(PurchaseReturn.id)).all()
        rl = PurchaseReturnLine
        amt = lambda r: r.total
        lamt = lambda x: x.amount
    methods = {m.id: m.name_ar for m in db.scalars(select(PaymentMethod))}
    pm = {m.id: {"code": m.code, "ar": m.name_ar, "en": m.name_en} for m in db.scalars(select(PaymentMethod))}
    returned: dict[int, Decimal] = {}
    ret_out = []
    for r in rets:
        rls = db.scalars(select(rl).where(rl.return_id == r.id)).all()
        for x in rls:
            returned[x.invoice_line_id] = returned.get(x.invoice_line_id, Decimal(0)) + x.qty
        ret_out.append({"number": r.number, "date": r.created_at, "amount": amt(r),
                        "settled_to": methods.get(r.method_id) if r.method_id else None,
                        "to_account": r.method_id is None,
                        "lines": [{"label": next((l["label"] for l in lines if l["id"] == x.invoice_line_id), ""),
                                   "qty": x.qty, "amount": lamt(x)} for x in rls]})
    for l in lines:
        l["returned_qty"] = returned.get(l["id"], Decimal(0))
    returns_total = sum((r["amount"] for r in ret_out), Decimal(0))
    d = {"kind": kind, "returns": ret_out, "returns_total": returns_total,
         "net_total": inv.total - returns_total, "id": inv.id, "number": inv.number, "company": _company(db), "total": inv.total,
         "note": inv.note, "comment": getattr(inv, "comment", None), "created_at": inv.created_at, "lines": lines}
    if kind == "sales":
        _cu = db.get(Customer, inv.customer_id) if inv.customer_id else None
        from app.api.branding import load_vips
        _vips = load_vips(db)
        # الطباعة بتقرا نفس حساب القايمة: المدفوع الصافي بعد النقدي اللي رجع في المرتجع،
        # والمتبقي على (الإجمالي − المرتجع) − المدفوع. قبل كده الورقة كانت بتجمع المدفوعات
        # وتقول «مدفوعة بالكامل» على فاتورة اترجعت كلها.
        _paid_sum = sum((p.amount for p in inv.payments), Decimal(0))
        _cash_back = sum((Decimal(str(getattr(r, "cash_refunded", 0) or 0)) for r in rets), Decimal(0))
        _paid_net = _paid_sum - _cash_back
        # الاستبدال سداد: قيمة عربية العميل بتقفل الفاتورة زي الكاش، والورقة لازم تقول كده
        from app.services.tradein import settled_for
        _tradein = settled_for(db, inv.id)
        _pays = [{"amount": p.amount, "method": pm.get(p.method_id, {}).get("code"), "method_ar": pm.get(p.method_id, {}).get("ar"),
                  "method_en": pm.get(p.method_id, {}).get("en")} for p in inv.payments]
        if _tradein > 0:
            _pays.append({"amount": _tradein, "method": "tradein", "method_ar": "استبدال عربية", "method_en": "Trade-in"})
        from app.services import salesperson as _sp
        d["salesperson"] = _sp.name_for(db, getattr(inv, "salesperson_id", None),
                                        getattr(inv, "salesperson_name", None),
                                        getattr(inv, "created_by_id", None))
        d.update(party_vip=bool(inv.customer_id and str(inv.customer_id) in _vips), party=inv.customer_name, party_phone=(_cu.phone if _cu else None), discount=inv.discount, discount_pct=inv.discount_pct, due_date=inv.due_date, payments=_pays,
            amount_paid=_paid_net, balance_due=max(Decimal(0), (inv.total - returns_total) - _paid_net - _tradein),
            tradein_settled=_tradein,
            cash_refunded=_cash_back,
            original_amount_paid=inv.amount_paid, original_balance_due=inv.balance_due)
    else:
        paid = sum((p.amount for p in inv.payments), Decimal(0))
        d.update(party=inv.supplier_name, status=inv.status, due_date=inv.due_date,
                 tax_rate=inv.tax_rate, tax_amount=inv.tax_amount,
                 amount_paid=paid, balance_due=inv.total - paid,
                 payments=[{"amount": p.amount, "method": pm.get(p.method_id, {}).get("code"),
                            "method_ar": pm.get(p.method_id, {}).get("ar"),
                            "method_en": pm.get(p.method_id, {}).get("en")} for p in inv.payments])
    return d


@router.get("/sales/invoices/{invoice_id}/document")
def sales_document(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(SALES_VIEW)):
    return _doc(db, sales_api.get_invoice(invoice_id, db, user), "sales")  # same 404 scope as the invoice


@router.get("/purchases/invoices/{invoice_id}/document")
def purchase_document(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(PUR_VIEW)):
    if not purchases_api.cost_right(db, user):
        raise HTTPException(403, "Missing permission: cogs.view or financial_statements.view (purchase costs)")
    visible = {i.id: i for i in purchases_api.list_invoices(None, 500, db, user)}
    if invoice_id not in visible:
        raise HTTPException(404, "Invoice not found")
    return _doc(db, visible[invoice_id], "purchases")


def _xlsx(title: str, header, rows) -> Response:
    return Response(build_xlsx(title, header, rows, rtl=True), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{title}.xlsx"'})


@router.get("/exports/sales-invoices.xlsx")
def export_sales(db: Session = Depends(get_db), user: User = Depends(SALES_VIEW), _e: User = Depends(EXPORT)):
    invs = sales_api.list_invoices(warehouse_id=None, status=None, limit=500, db=db, user=user)
    ret = dict(db.execute(select(SalesReturn.invoice_id, func.sum(SalesReturn.refund_total))
                          .group_by(SalesReturn.invoice_id)).all())
    # "paid / balance" are as of the sale; returns are separate columns so a return is never hidden
    return _xlsx("sales-invoices", ["الرقم", "العميل", "الإجمالي الأصلي", "الخصم", "المدفوع وقت البيع",
                                    "المتبقي وقت البيع", "المرتجعات", "الصافي بعد المرتجعات"],
                 [[i.number, i.customer_name or "", i.total, i.discount, i.amount_paid, i.balance_due,
                   ret.get(i.id, 0), i.total - (ret.get(i.id) or 0)] for i in invs])

@router.get("/exports/cars.xlsx")
def export_cars(db: Session = Depends(get_db), user: User = Depends(require_permission("cars.view")),
                _e: User = Depends(EXPORT)):
    """تصدير العربيات: نفس الأرقام اللي على الشاشة، من نفس الدالة."""
    from app.api import cars as cars_api
    rows = []
    for v in cars_api.vehicles(db, user)["vehicles"]:
        rows.append([v.get("name") or "", v.get("code") or "", v.get("chassis_no") or "", v.get("engine_no") or "",
                     v.get("plate_no") or "", v.get("model_year") or "", v.get("odometer_km") or "",
                     v.get("status") or "", v.get("total_cost") or 0, v.get("expenses_total") or 0, v.get("profit") or 0,
                     v.get("licence_due") or "", v.get("reserved_by") or "", v.get("days_in_showroom") or ""])
    return _xlsx("cars", ["العربية", "الكود", "الشاسيه", "الموتور", "اللوحة", "سنة الموديل", "العداد",
                          "الحالة", "التكلفة", "المصاريف", "الربح", "الرخصة تنتهي", "محجوزة لـ", "أيام في المعرض"], rows)


@router.get("/exports/products.xlsx")
def export_products(db: Session = Depends(get_db), user: User = Depends(require_permission("products.view")),
                    _e: User = Depends(EXPORT)):
    from app.api import products as products_api
    rows = []
    for p in products_api.overview(None, 2000, db, user):
        for v in p["variants"]:
            rows.append([p["name"], p["brand_name"] or "", p["category_name"] or "", v["size_name"] or "",
                         v["color_name"] or "", v["barcode"] or "", v["wholesale_price"] if v["wholesale_price"] is not None else "",
                         v["retail_price"], v["min_price"] if v["min_price"] is not None else "", v["on_hand"]])
    return _xlsx("products", ["الصنف", "الماركة", "التصنيف", "المقاس", "اللون", "الباركود", "سعر الجملة",
                              "أعلى سعر بيع", "أقل سعر بيع", "المخزون"], rows)


@router.get("/exports/purchase-invoices.xlsx")
def export_purchases(db: Session = Depends(get_db), user: User = Depends(PUR_VIEW), _e: User = Depends(EXPORT)):
    if not purchases_api.cost_right(db, user):
        raise HTTPException(403, "Missing permission: cogs.view or financial_statements.view (purchase costs)")
    invs = purchases_api.list_invoices(None, 500, db, user)
    ret = dict(db.execute(select(PurchaseReturn.invoice_id, func.sum(PurchaseReturn.total))
                          .group_by(PurchaseReturn.invoice_id)).all())
    return _xlsx("purchase-invoices", ["الرقم", "المورد", "الإجمالي الأصلي", "المرتجعات", "الصافي بعد المرتجعات"],
                 [[i.number, i.supplier_name or "", i.total, ret.get(i.id, 0), i.total - (ret.get(i.id) or 0)] for i in invs])


@router.get("/exports/trial-balance.xlsx")
def export_tb(up_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW),
              _e: User = Depends(EXPORT)):
    tb = ledger_api.get_trial_balance(up_to, db, user)
    return _xlsx("trial-balance", ["الكود", "الحساب", "مدين", "دائن", "الرصيد"],
                 [[r["code"], r["name_ar"], r["debit"], r["credit"], r["balance"]] for r in tb["rows"]]
                 + [["", "الإجمالي", tb["total_debit"], tb["total_credit"], ""]])


@router.get("/exports/journal.xlsx")
def export_journal(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW), _e: User = Depends(EXPORT)):
    rows = []
    for e in ledger_api.list_journal(200, db, user):
        for l in e["lines"]:
            rows.append([e["number"], str(e["date"]), e["memo"] or "", l["account"], l["debit"], l["credit"]])
    return _xlsx("journal", ["القيد", "التاريخ", "البيان", "الحساب", "مدين", "دائن"], rows)


@router.get("/exports/income-statement.xlsx")
def export_income(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db),
                  user: User = Depends(FS_EXPORT), _v: User = Depends(statements_api.FS_VIEW)):
    r = statements_api.income_statement(date_from, date_to, None, db, user)
    rows = [[l["code"], l["name_ar"], l["amount"]] for l in r["lines"]]
    rows += [["", "الإيرادات", r["revenue"]], ["", "تكلفة المبيعات", r["cogs"]], ["", "مصروفات تشغيل", r["operating_expenses"]],
             ["", "صافي الربح", r["net_profit"]]]
    return _xlsx("income-statement", ["الكود", "البند", "المبلغ"], rows)


@router.get("/exports/purchase-order-draft.xlsx")
def export_po_draft(low_stock_at: int = 2, order_up_to: int = 6, warehouse_id: int | None = None,
                    db: Session = Depends(get_db), user: User = Depends(require_permission("reports.view")),
                    _e: User = Depends(EXPORT)):
    """A DRAFT order sheet for the supplier (units only). It is not a saved purchase order and
    changes no stock; the real purchase is still recorded when the goods arrive. The lines are the
    items at or under their own configured minimum; low_stock_at is kept for older callers."""
    from app.api.reports import _low_items
    items = _low_items(db, warehouse_id, max(0, min(low_stock_at, 1000)), max(1, min(order_up_to, 10000)))
    return _xlsx("purchase-order-draft", ["البراند", "المنتج", "SKU", "المقاس", "اللون", "الموجود", "الكمية المقترحة"],
                 [[i["brand"] or "", i["product"], i["sku"], i["size"], i["color"], i["on_hand"], i["suggested_qty"]] for i in items])
