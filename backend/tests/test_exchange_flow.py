"""الاستبدال قطعة بقطعة: مرتجع + فاتورة جديدة في عملية واحدة، بفرق سعر صح ومخزون صح."""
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
from app.models import (Account, Base, Brand, Company, PaymentMethod, Product, ProductVariant,
                        SalesInvoice, SalesInvoiceLine, StockBalance, User, Warehouse)
from app.services.ledger import seed_ledger
from app.services.stock import apply_move


@pytest.fixture()
def shop():
    path = os.path.join(tempfile.mkdtemp(prefix="exchange-"), "t.db")
    engine = create_engine("sqlite+pysqlite:///" + path)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    c = Company(code="EX", name="شركة اختبار", currency_code="EGP")
    db.add(c); db.flush()
    seed_ledger(db, c)
    b = Brand(company_id=c.id, code="B1", name="Brand"); db.add(b); db.flush()
    w = Warehouse(company_id=c.id, code="WH", name="المخزن الرئيسي", warehouse_type="main"); db.add(w); db.flush()
    u = User(username="admin", email="a@x.y", full_name="Admin", hashed_password="x", is_superuser=True)
    db.add(u); db.flush()
    # seed_ledger بيعمل طرق الدفع (منها cash) بنفسه
    old = Product(company_id=c.id, brand_id=b.id, name="صنف قديم", code="P1"); db.add(old); db.flush()
    new = Product(company_id=c.id, brand_id=b.id, name="صنف جديد", code="P2"); db.add(new); db.flush()
    v_old = ProductVariant(product_id=old.id, sku="SKU-OLD", retail_price=Decimal("100"), min_price=Decimal("0"))
    v_new = ProductVariant(product_id=new.id, sku="SKU-NEW", retail_price=Decimal("130"), min_price=Decimal("0"))
    db.add_all([v_old, v_new]); db.flush()
    apply_move(db, w, v_old, "receive", Decimal(5), u, "opening")
    apply_move(db, w, v_new, "receive", Decimal(5), u, "opening")
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: u
    yield db, w, u, v_old, v_new
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _on_hand(db, variant):
    return db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                     .where(StockBalance.variant_id == variant.id))


def test_exchange_returns_old_and_sells_new(shop):
    db, w, u, v_old, v_new = shop
    client = TestClient(app)

    sold = client.post("/api/v1/sales/invoices", json={
        "warehouse_id": w.id,
        "lines": [{"variant_id": v_old.id, "qty": 1, "unit_price": "100.00"}],
        "payments": [{"method_code": "cash", "amount": "100.00"}],
    })
    assert sold.status_code == 201, sold.text
    inv = sold.json()
    line_id = db.scalar(select(SalesInvoiceLine.id).where(SalesInvoiceLine.invoice_id == inv["id"]))

    r = client.post("/api/v1/sales/exchange", json={
        "invoice_id": inv["id"],
        "returned": {"lines": [{"invoice_line_id": line_id, "qty": 1}], "method_code": "cash"},
        "new_sale": {"warehouse_id": w.id,
                     "lines": [{"variant_id": v_new.id, "qty": 1, "unit_price": "130.00"}],
                     "payments": [{"method_code": "cash", "amount": "130.00"}]},
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert Decimal(str(body["return"]["total"])) == Decimal("100.00")
    assert Decimal(str(body["invoice"]["total"])) == Decimal("130.00")
    assert _on_hand(db, v_old) == Decimal(5)
    assert _on_hand(db, v_new) == Decimal(4)
    assert db.scalar(select(func.count(SalesInvoice.id))) == 2
