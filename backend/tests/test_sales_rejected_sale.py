"""بيع مرفوض ما بيسجّلش فاتورة: لا فاتورة، لا سطر، لا حركة مخزون، لا دفعة، لا قيد.

وبعد ما يتصلح النقص، إعادة المحاولة بتطلّع فاتورة واحدة سليمة — مش اتنين.
"""
import os
import tempfile
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.core.sqlite_compat  # noqa: F401
from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import app
from app.models import (Base, Brand, Company, JournalEntry, Product, ProductVariant,
                        SalesInvoice, SalesInvoiceLine, SalesPayment, StockMove, User, Warehouse)
from app.services.stock import apply_move


@pytest.fixture()
def world():
    path = os.path.join(tempfile.mkdtemp(prefix="sales-reject-"), "t.db")
    engine = create_engine("sqlite+pysqlite:///" + path)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    c = Company(code="SR", name="شركة اختبار", currency_code="EGP")
    db.add(c); db.flush()
    b = Brand(company_id=c.id, code="B1", name="Brand"); db.add(b); db.flush()
    w = Warehouse(company_id=c.id, code="WH", name="المخزن الرئيسي", warehouse_type="main"); db.add(w); db.flush()
    u = User(username="admin", email="a@x.y", full_name="Admin", hashed_password="x", is_superuser=True)
    db.add(u); db.flush()
    p = Product(company_id=c.id, brand_id=b.id, name="صنف", code="P1"); db.add(p); db.flush()
    v = ProductVariant(product_id=p.id, sku="SKU1", retail_price=Decimal("100"),
                       min_price=Decimal("0")); db.add(v); db.flush()
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: u
    yield db, w, u, v
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _counts(db):
    # زي ما الـrequest بيتقفل: أي صف معلّق في الجلسة بيتلغي، فالعدد اللي بنشوفه هو اللي اتحفظ فعلاً.
    db.rollback()
    return {name: db.scalar(select(func.count(model.id)))
            for name, model in (("invoices", SalesInvoice), ("lines", SalesInvoiceLine),
                                ("moves", StockMove), ("payments", SalesPayment),
                                ("journal", JournalEntry))}


def test_rejected_sale_leaves_nothing_behind(world):
    db, w, u, v = world
    client = TestClient(app)
    body = {"warehouse_id": w.id, "lines": [{"variant_id": v.id, "qty": 1, "unit_price": "100.00"}],
            "payments": [{"method_code": "cash", "amount": "100.00"}]}

    r = client.post("/api/v1/sales/invoices", json=body)
    assert r.status_code >= 400, r.text
    assert _counts(db) == {"invoices": 0, "lines": 0, "moves": 0, "payments": 0, "journal": 0}

    apply_move(db, w, v, "receive", Decimal(5), u, "opening")
    db.commit()
    # نجرّب تاني — بيع معلّق (hold) عشان ما يحتاجش طريقة دفع في الاختبار
    r2 = client.post("/api/v1/sales/invoices", json={**body, "payments": [], "hold": True})
    assert r2.status_code == 201, r2.text
    counts = _counts(db)
    assert counts["invoices"] == 1 and counts["lines"] == 1


def test_empty_invoice_is_refused(world):
    db, w, u, v = world
    client = TestClient(app)
    r = client.post("/api/v1/sales/invoices", json={"warehouse_id": w.id, "lines": [], "payments": []})
    assert r.status_code == 422, r.text
    assert _counts(db)["invoices"] == 0


def test_exchange_call_signature_no_attributeerror(world):
    """الاستبدال بينادي post_invoice من الكود مش من HTTP. الـidempotency_key ساعتها بيبقى
    كائن Header مش نص — وكان ده بيرمي AttributeError و500 على كل استبدال."""
    from fastapi import Header
    from app.api import sales as sales_api
    from app.schemas.sales import InvoiceCreate

    db, w, u, v = world
    apply_move(db, w, v, "receive", Decimal(5), u, "opening")
    db.commit()
    data = InvoiceCreate(warehouse_id=w.id, hold=True,
                         lines=[{"variant_id": v.id, "qty": 1, "unit_price": "100.00"}], payments=[])
    out = sales_api.post_invoice(data, None, db, u, idempotency_key=Header(default=None))
    assert out.number
