"""One number for how many pieces we have: the unit tests behind app/services/quantities.py.

Run from the repo root:  python3 -m pytest backend/tests/test_quantities.py -q
It reads a copy of the demo database (MAM_TEST_DB, default /workspace/mahal/demo.db) and never
writes to it: every change happens inside a transaction that is rolled back."""
import os
import shutil
import tempfile
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models import Product, ProductVariant, StockBalance, StockMove
from app.services.quantities import stock_totals, variant_stock

SRC = os.environ.get("MAM_TEST_DB", "/workspace/mahal/demo.db")


@pytest.fixture()
def db():
    if not os.path.exists(SRC):
        pytest.skip(f"no demo database at {SRC}")
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "t.db")
    shutil.copy(SRC, path)
    eng = create_engine(f"sqlite+pysqlite:///{path}")
    Session = sessionmaker(bind=eng)
    s = Session()
    try:
        yield s
    finally:
        s.close()
        eng.dispose()
        shutil.rmtree(tmp, ignore_errors=True)


def raw_pieces(db, warehouse_ids=None):
    q = select(func.coalesce(func.sum(StockBalance.on_hand), 0))
    if warehouse_ids is not None:
        q = q.where(StockBalance.warehouse_id.in_(warehouse_ids))
    return Decimal(db.scalar(q) or 0)


def test_totals_equal_the_rows_they_come_from(db):
    t = stock_totals(db)
    assert Decimal(t["pieces"]) == raw_pieces(db)
    # reserved and available add up the same way the stock screen prints a row
    rows = db.execute(select(StockBalance.on_hand, StockBalance.reserved)).all()
    assert Decimal(t["reserved"]) == sum((Decimal(r or 0) for _, r in rows), Decimal(0))
    assert Decimal(t["available"]) == sum((max(Decimal(0), Decimal(o or 0) - Decimal(r or 0)) for o, r in rows), Decimal(0))


def test_per_variant_adds_up_to_the_total(db):
    vs = variant_stock(db)
    t = stock_totals(db)
    assert sum((v["on_hand"] for v in vs.values()), Decimal(0)) == Decimal(t["pieces"])
    assert sum((v["reserved"] for v in vs.values()), Decimal(0)) == Decimal(t["reserved"])
    assert sum((v["available"] for v in vs.values()), Decimal(0)) == Decimal(t["available"])


def test_one_warehouse_cut_adds_up_to_the_whole_shop(db):
    whs = list(db.scalars(select(StockBalance.warehouse_id).distinct()))
    parts = [stock_totals(db, warehouse_ids=[w]) for w in whs]
    whole = stock_totals(db)
    for key in ("pieces", "reserved", "available"):
        assert sum((Decimal(p[key]) for p in parts), Decimal(0)) == Decimal(whole[key]), key


def test_available_never_goes_below_zero_for_an_item(db):
    """A piece promised twice must not make the shop look like it owes stock."""
    bal = db.scalars(select(StockBalance).where(StockBalance.on_hand >= 1)).first()
    if bal is None:
        pytest.skip("demo database has no stocked row")
    before = stock_totals(db)
    mine = max(Decimal(0), Decimal(bal.on_hand or 0) - Decimal(bal.reserved or 0))
    bal.reserved = Decimal(bal.on_hand or 0) + Decimal(5)   # more promised than is on the shelf
    db.flush()
    after = stock_totals(db)
    assert Decimal(after["pieces"]) == Decimal(before["pieces"])        # the shelf did not move
    assert Decimal(after["available"]) == Decimal(before["available"]) - mine
    assert Decimal(after["available"]) >= 0
    db.rollback()


def test_as_of_today_is_todays_number(db):
    from datetime import date
    today = date.today()
    assert stock_totals(db, as_of=today)["pieces"] == stock_totals(db)["pieces"]


def test_product_and_variant_cuts_are_the_same_calculation(db):
    pid = db.scalar(select(Product.id).join(ProductVariant, ProductVariant.product_id == Product.id)
                    .join(StockBalance, StockBalance.variant_id == ProductVariant.id).limit(1))
    if pid is None:
        pytest.skip("no product with stock in the demo database")
    vs = variant_stock(db, product_ids=[pid])
    t = stock_totals(db, product_ids=[pid])
    assert sum((v["on_hand"] for v in vs.values()), Decimal(0)) == Decimal(t["pieces"])
    assert Decimal(t["pieces"]) <= Decimal(stock_totals(db)["pieces"])
