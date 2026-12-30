"""إقفال الوردية: العشرة سيناريوهات المتفق عليها، كلها على قاعدة مؤقتة مستقلة.

الاختبارات بتبني قاعدتها بنفسها (SQLite مؤقت) وبتستخدم نفس محرك الترحيل الحقيقي، فبتثبت إن
القيد بيتعمل مرة واحدة بس، وإن العجز والزيادة بيروحوا لحسابهم، وإن الوردية المقفولة ما بتتقفلش تاني.
"""
import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models import (Account, AuditLog, Base, Branch, Company, JournalEntry, JournalLine, PaymentMethod,
                        SalesInvoice, SalesPayment, SalesReturn, User)
from app.models.profiles import TenantSetting
from app.models.shift import Shift, ShiftMovement
from app.services import shift as svc
from app.core.timeutil import business_date
from app.services.ledger import Line, post_entry, seed_ledger
from app.services.posting import Tender, sale_lines


@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite+pysqlite:///{path}")
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    s = S()
    company = Company(code="S1", name="Shop", currency_code="EGP")
    s.add(company)
    s.flush()
    s.add(Branch(company_id=company.id, code="HQ", name="HQ", is_headquarters=True))
    cashier = User(username="cashier", email="c@x.y", full_name="Cashier", hashed_password="x")
    manager = User(username="manager", email="m@x.y", full_name="Manager", hashed_password="x",
                   is_superuser=True)
    other = User(username="other", email="o@x.y", full_name="Other", hashed_password="x")
    s.add_all([cashier, manager, other])
    s.flush()
    seed_ledger(s, company)
    s.add(TenantSetting(company_id=company.id, scope="feature", key="shift_close", value="1"))
    s.flush()
    s.commit()
    yield s, company, cashier, manager, other
    s.close()
    engine.dispose()
    os.unlink(path)


def _method(db, company, code="cash"):
    return db.scalar(select(PaymentMethod).where(PaymentMethod.company_id == company.id,
                                                 PaymentMethod.code == code))


def _sale(db, company, cashier, shift, method, amount, number="INV-1"):
    inv = SalesInvoice(company_id=company.id, number=number, warehouse_id=1, total=Decimal(amount),
                       created_by_id=cashier.id, status="posted", shift_id=shift.id if shift else None)
    db.add(inv)
    db.flush()
    db.add(SalesPayment(invoice_id=inv.id, method_id=method.id, amount=Decimal(amount),
                        created_at=datetime.now(timezone.utc)))
    db.flush()
    # نفس اللي بيحصل في البيع الحقيقي: النقدي بيتحط في الدرج
    if shift is not None:
        drawer = svc.drawer_account(db, company_id=company.id, cashier_id=cashier.id)
        acct = drawer or method.account_id
        post_entry(db, company_id=company.id, entry_date=business_date(),
                   lines=[Line(acct, debit=Decimal(amount), cashier_id=cashier.id if drawer else None),
                          Line("4000", credit=Decimal(amount))],
                   source_type="sales_invoice", source_id=inv.id, memo="test sale")
    return inv


def _drawer_balance(db, company, cashier):
    acc = db.scalar(select(Account).where(Account.company_id == company.id, Account.code == "1005"))
    d = db.scalar(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                  .where(JournalLine.account_id == acc.id, JournalLine.cashier_id == cashier.id))
    return Decimal(d or 0)


def _account_balance(db, company, code):
    acc = db.scalar(select(Account).where(Account.company_id == company.id, Account.code == code))
    d = db.scalar(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                  .where(JournalLine.account_id == acc.id))
    return Decimal(d or 0)


def test_normal_close_transfers_cash_and_empties_the_drawer(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id, opening_cash=Decimal(100))
    s.commit()
    _sale(s, company, cashier, sh, cash, 250)
    s.commit()
    out = svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(350)}],
                          user=cashier, float_next=Decimal(0))
    s.commit()
    assert Decimal(out["handed"]) == Decimal(350)
    assert sh.status == "closed"
    # الدرج فضل صفر بعد التوريد، والخزينة زادت 350 ناقص العهدة اللي خرجت منها في الأول
    assert _drawer_balance(s, company, cashier) == Decimal(0)
    assert _account_balance(s, company, "1000") == Decimal(250)


def test_shortage_goes_to_its_own_account(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    _sale(s, company, cashier, sh, cash, 100)
    s.commit()
    out = svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(90)}],
                          user=cashier, note="نقص 10")
    s.commit()
    assert Decimal(out["lines"][0]["variance"]) == Decimal(-10)
    assert _account_balance(s, company, "6900") == Decimal(10)     # عجز مصروف
    assert _account_balance(s, company, "4000") == Decimal(-100)   # الإيراد 100 بس — العجز مش مدفون فيه
    assert _drawer_balance(s, company, cashier) == Decimal(0)


def test_overage_goes_to_its_own_account(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    _sale(s, company, cashier, sh, cash, 100)
    s.commit()
    out = svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(110)}],
                          user=cashier, note="زيادة 10")
    s.commit()
    assert Decimal(out["lines"][0]["variance"]) == Decimal(10)
    assert _account_balance(s, company, "4400") == Decimal(-10)    # زيادة إيراد (دائن)
    assert _drawer_balance(s, company, cashier) == Decimal(0)


def test_variance_above_the_approval_threshold_needs_a_manager(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    _sale(s, company, cashier, sh, cash, 1000)
    s.commit()
    with pytest.raises(HTTPException) as e:
        svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(400)}],
                        user=cashier, note="عجز كبير")
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e2:
        svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(400)}],
                        user=cashier, note="عجز كبير", approved_by=other)
    assert e2.value.status_code == 403
    out = svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(400)}],
                          user=cashier, note="عجز كبير", approved_by=manager)
    s.commit()
    assert sh.approved_by_id == manager.id
    assert out["status"] == "closed"


def test_a_second_close_never_posts_twice(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    _sale(s, company, cashier, sh, cash, 100)
    s.commit()
    svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(100)}], user=cashier)
    s.commit()
    n_entries = s.scalar(select(func.count(JournalEntry.id)))
    with pytest.raises(HTTPException) as e:
        svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(100)}], user=cashier)
    assert e.value.status_code == 409
    s.commit()
    assert s.scalar(select(func.count(JournalEntry.id))) == n_entries
    # ونفس المصدر لو اترحّل تاني بيرجع القيد الموجود مش قيد جديد
    from app.services.ledger import Line, post_entry
    from app.core.timeutil import business_date
    e1, created1 = post_entry(s, company_id=company.id, entry_date=business_date(),
                              lines=[Line("1000", debit=1), Line("4000", credit=1)],
                              source_type="shift_close", source_id=sh.id, source_key="transfer")
    s.commit()
    assert created1 is False and e1.id is not None


def test_held_invoice_blocks_the_close(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    s.add(SalesInvoice(company_id=company.id, number="HOLD-1", warehouse_id=1, total=Decimal(50),
                       created_by_id=cashier.id, status="held"))
    s.commit()
    with pytest.raises(HTTPException) as e:
        svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(0)}], user=cashier)
    assert e.value.status_code == 409
    assert "معلّقة" in e.value.detail


def test_cash_movement_inside_the_shift_changes_the_expected_cash(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id, opening_cash=Decimal(50))
    s.commit()
    _sale(s, company, cashier, sh, cash, 100)
    s.commit()
    mv = svc.add_movement(s, shift=sh, direction="in", method_id=cash.id, amount=Decimal(20),
                          reason="إيداع من صاحب المحل", account_code="3000", user=manager)
    s.commit()
    assert mv.journal_entry_id is not None
    lines, _n = svc.expected(s, sh)
    cash_line = [l for l in lines if l["is_cash"]][0]
    assert Decimal(cash_line["expected"]) == Decimal(170)   # 50 + 100 + 20


def test_cash_return_comes_out_of_the_shift(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    inv = _sale(s, company, cashier, sh, cash, 200)
    s.add(SalesReturn(company_id=company.id, number="RET-1", invoice_id=inv.id,
                      refund_total=Decimal(60), method_id=cash.id, created_by_id=cashier.id,
                      shift_id=sh.id))
    s.commit()
    lines, _n = svc.expected(s, sh)
    cash_line = [l for l in lines if l["is_cash"]][0]
    assert Decimal(cash_line["expected"]) == Decimal(140)


def test_closing_on_behalf_is_its_own_permission(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    _sale(s, company, cashier, sh, cash, 30)
    s.commit()
    # التاجر (سوبر يوزر) يقفل بالنيابة
    out = svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(30)}], user=manager)
    s.commit()
    assert out["status"] == "closed" and sh.closed_by_id == manager.id


def test_a_closed_shift_cannot_be_touched_again(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    _sale(s, company, cashier, sh, cash, 10)
    s.commit()
    svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(10)}], user=cashier)
    s.commit()
    with pytest.raises(HTTPException) as e:
        svc.add_movement(s, shift=sh, direction="out", method_id=cash.id, amount=Decimal(5),
                         reason="بعد الإقفال", user=cashier)
    assert e.value.status_code == 409


def test_feature_off_refuses_to_open_a_shift(db):
    s, company, cashier, manager, other = db
    row = s.scalar(select(TenantSetting).where(TenantSetting.key == "shift_close"))
    row.value = "0"
    s.commit()
    with pytest.raises(HTTPException) as e:
        svc.open_shift(s, user=cashier, company_id=company.id)
    assert e.value.status_code == 409
    assert svc.drawer_account(s, company_id=company.id, cashier_id=cashier.id) is None


def test_sale_posts_into_the_drawer_while_a_shift_is_open(db):
    s, company, cashier, manager, other = db
    cash = _method(s, company)
    sh = svc.open_shift(s, user=cashier, company_id=company.id)
    s.commit()
    drawer = svc.drawer_account(s, company_id=company.id, cashier_id=cashier.id)
    assert drawer is not None
    tender = Tender(cash, Decimal(75))
    tender.account_id, tender.cashier_id = drawer, cashier.id
    lines = sale_lines(revenue_by_brand={None: Decimal(75)}, cogs_by_brand={}, tenders=[tender],
                       unpaid=Decimal(0), customer_id=None)
    cash_line = [l for l in lines if l.account == drawer][0]
    assert cash_line.debit == Decimal(75) and cash_line.cashier_id == cashier.id
    # من غير وردية مفتوحة البيع بيمشي على حساب النقدية العادي زي النهاردة
    svc.close_shift(s, shift=sh, counts=[{"method_id": cash.id, "amount": Decimal(0)}], user=cashier)
    s.commit()
    assert svc.drawer_account(s, company_id=company.id, cashier_id=cashier.id) is None
