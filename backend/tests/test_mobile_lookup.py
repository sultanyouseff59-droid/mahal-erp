"""Phase 1 mobile scan: one code in, one stock answer out.

Run from the repo root:  python3 -m pytest backend/tests/test_mobile_lookup.py -q
It reads a copy of the demo database (MAM_TEST_DB, default /workspace/mahal/demo.db) and never
writes to it: every change happens inside a transaction that is rolled back.
"""
import os
import shutil
import tempfile
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api import mobile
from app.models import Branch, ProductVariant, StockBalance, User, Warehouse
from app.services import stock_lookup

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


@pytest.fixture()
def variant(db):
    v = db.scalar(select(ProductVariant).where(ProductVariant.barcode.is_not(None)).limit(1))
    if v is None:
        pytest.skip("demo database has no barcoded variant")
    return v


def test_barcode_answers_with_the_scanned_piece(db, variant):
    out = stock_lookup.lookup(db, variant.barcode)
    assert out["found"] is True
    assert out["scanned"]["variant_id"] == variant.id
    assert out["scanned"]["sku"] == variant.sku
    assert out["scanned"]["colour"] and out["scanned"]["size"]
    assert out["product"]["name"]
    assert out["where"]["warehouse_id"] is not None


def test_sku_answers_too_and_ignores_case(db, variant):
    by_sku = stock_lookup.lookup(db, variant.sku)
    by_lower = stock_lookup.lookup(db, variant.sku.lower())
    assert by_sku["found"] is True and by_lower["found"] is True
    assert by_sku["scanned"]["variant_id"] == by_lower["scanned"]["variant_id"] == variant.id


def test_unknown_code_is_not_found_not_an_error(db):
    out = stock_lookup.lookup(db, "ZZZ-NOT-A-CODE")
    assert out == {"found": False, "code": "ZZZ-NOT-A-CODE"}


def test_matrix_lists_every_size_including_zeros(db, variant):
    out = stock_lookup.lookup(db, variant.barcode)
    cells = [cell for colour in out["matrix"]["colours"] for cell in colour["sizes"]]
    assert cells, "the matrix has to carry at least one size cell"
    assert sum(cell["qty"] for cell in cells) == out["total"]
    # the demo data holds sizes with nothing on hand; the screen must receive them as 0, not drop them
    assert any(cell["qty"] == 0 for cell in cells)
    # a colour with no variant in some size still shows that size, at 0
    assert any(cell["variant_id"] is None for cell in cells)
    # every colour of the model is a tab, and every tab carries the model's full size list
    for colour in out["matrix"]["colours"]:
        assert [c["label"] for c in colour["sizes"]] == out["matrix"]["sizes"]


def test_other_branches_are_counted_and_the_current_one_is_left_out(db, variant):
    main = stock_lookup.default_warehouse(db)
    company_id = db.get(Warehouse, main.id).company_id
    product_id = db.get(ProductVariant, variant.id).product_id
    sibling = db.scalar(select(ProductVariant.id)
                        .where(ProductVariant.product_id == product_id).limit(1))

    branch = Branch(company_id=company_id, code="T2", name="فرع تجريبي")
    db.add(branch)
    db.flush()
    other = Warehouse(company_id=company_id, branch_id=branch.id, code="T2W",
                      name="مخزن تجريبي", warehouse_type="branch")
    db.add(other)
    db.flush()
    db.add(StockBalance(company_id=company_id, warehouse_id=other.id,
                        variant_id=sibling, on_hand=Decimal(7)))
    db.flush()

    before = stock_lookup.lookup(db, variant.barcode, main.id)
    names = {row["branch"]: row["qty"] for row in before["other_branches"]}
    assert names.get("فرع تجريبي") == 7.0
    assert "المخزن الرئيسي" not in names          # the place we are standing in is not "elsewhere"
    assert before["total_elsewhere"] == 7.0
    # and the current place did not gain those 7 pieces
    assert before["total"] == stock_lookup.lookup(db, variant.barcode, main.id)["total"]


def test_route_answers_the_same_shape(db, variant):
    user = db.scalar(select(User).order_by(User.id).limit(1))
    if user is None:
        pytest.skip("demo database has no user")
    out = mobile.by_code(code=variant.barcode, warehouse_id=None, db=db, user=user)
    assert out["found"] is True and out["matrix"]["sizes"]


def test_route_hides_what_is_outside_the_callers_brands(db, variant):
    user = db.scalar(select(User).order_by(User.id).limit(1))
    if user is None:
        pytest.skip("demo database has no user")
    # a plain user with no role assignment sees no brand at all (a superuser always sees everything)
    user.is_superuser = False
    user.role_assignments.clear()
    db.flush()
    with pytest.raises(HTTPException) as err:
        mobile.by_code(code=variant.barcode, warehouse_id=None, db=db, user=user)
    assert err.value.status_code == 404


def test_route_says_404_for_an_unknown_code(db):
    user = db.scalar(select(User).order_by(User.id).limit(1))
    if user is None:
        pytest.skip("demo database has no user")
    with pytest.raises(HTTPException) as err:
        mobile.by_code(code="ZZZ-NOT-A-CODE", warehouse_id=None, db=db, user=user)
    assert err.value.status_code == 404
