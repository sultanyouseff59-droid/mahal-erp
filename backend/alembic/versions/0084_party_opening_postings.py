"""الأرصدة الافتتاحية للعملاء والموردين تترحّل قيد.

الرصيد الافتتاحي كان بيتخزن على العميل/المورد وبس — رقم في الشاشة من غير أصل في الدفتر.
القاعدة: أي رقم فلوس يظهر في أي شاشة لازم يكون له أصل في الدفتر. الترحيل ده بيدور على كل
عميل/مورد عنده رصيد افتتاحي أكبر من صفر ومالوش قيد ترحيل، وبيسجّل له القيد:

    عميل (عليه فلوس):  مدين 1200 / دائن 3000
    مورد (له فلوس):    مدين 3000 / دائن 2000

القيد بيتسجل مرة واحدة لكل طرف: (source_type='party_opening', source_id=<id>, source_key='v1').
الترحيل idempotent: تشغيله تاني مش بيعمل قيد مكرر، ومش بيلمس أي بيانات تانية.

Revision ID: 0084_party_opening_postings
Revises: 0083_shift_close_cars
"""
import sqlalchemy as sa
from alembic import op

revision = "0084_party_opening_postings"
down_revision = "0083_shift_close_cars"
branch_labels = None
depends_on = None

SOURCE_TYPE = "party_opening"


def _account_id(bind, company_id: int, code: str):
    row = bind.execute(sa.text(
        "SELECT id FROM accounts WHERE company_id = :c AND code = :code"
    ), {"c": company_id, "code": code}).fetchone()
    return row[0] if row else None


def _next_number(bind, company_id: int) -> int:
    used = bind.execute(sa.text(
        "SELECT count(*) FROM journal_entries WHERE company_id = :c"
    ), {"c": company_id}).scalar() or 0
    return int(used) + 1


def _already_posted(bind, company_id: int, party_id: int) -> bool:
    row = bind.execute(sa.text(
        "SELECT id FROM journal_entries WHERE company_id = :c AND source_type = :t"
        " AND source_id = :i AND source_key = 'v1'"
    ), {"c": company_id, "t": SOURCE_TYPE, "i": party_id}).fetchone()
    return row is not None


def _post(bind, company_id: int, party_id: int, party_name: str, amount, kind: str,
          acc_debit: int, acc_credit: int, memo: str) -> None:
    number = f"JE-{_next_number(bind, company_id):06d}"
    bind.execute(sa.text(
        "INSERT INTO journal_entries (company_id, number, entry_date, memo, source_type, source_id,"
        " source_key, status, attachment_count)"
        " VALUES (:c, :n, CURRENT_DATE, :memo, :t, :sid, 'v1', 'posted', 0)"
    ), {"c": company_id, "n": number, "memo": memo, "t": SOURCE_TYPE, "sid": party_id})
    entry_id = bind.execute(sa.text(
        "SELECT id FROM journal_entries WHERE company_id = :c AND number = :n"
    ), {"c": company_id, "n": number}).scalar()
    party_col = "customer_id" if kind == "customer" else "supplier_id"
    bind.execute(sa.text(
        f"INSERT INTO journal_lines (entry_id, account_id, debit, credit, {party_col}, memo)"
        " VALUES (:e, :a, :d, 0, :p, :memo)"
    ), {"e": entry_id, "a": acc_debit, "d": amount, "p": party_id, "memo": memo})
    bind.execute(sa.text(
        f"INSERT INTO journal_lines (entry_id, account_id, debit, credit, {party_col}, memo)"
        " VALUES (:e, :a, 0, :cr, :p, :memo)"
    ), {"e": entry_id, "a": acc_credit, "cr": amount, "p": party_id, "memo": memo})


def _run(kind: str) -> None:
    bind = op.get_bind()
    table = "customers" if kind == "customer" else "suppliers"
    rows = bind.execute(sa.text(
        f"SELECT id, company_id, name, opening_balance FROM {table} WHERE opening_balance > 0"
    )).fetchall()
    for pid, company_id, name, opening in rows:
        if _already_posted(bind, company_id, pid):
            continue
        equity = _account_id(bind, company_id, "3000")
        if kind == "customer":
            debit_acc, credit_acc = _account_id(bind, company_id, "1200"), equity
        else:
            debit_acc, credit_acc = equity, _account_id(bind, company_id, "2000")
        if not debit_acc or not credit_acc:
            continue  # الدليل المحاسبي مش متسجل للشركة دي — القيد هيتسجل من الشاشة لما تتفتح
        memo = f"رصيد افتتاحي — {name}"
        _post(bind, company_id, pid, name, opening, kind, debit_acc, credit_acc, memo)


def upgrade() -> None:
    _run("customer")
    _run("supplier")


def downgrade() -> None:
    """الرجوع: قيود الترحيل دي بس بتتشال، والرصيد الافتتاحي بيفضل على العميل/المورد زي ما كان."""
    bind = op.get_bind()
    ids = [r[0] for r in bind.execute(sa.text(
        "SELECT id FROM journal_entries WHERE source_type = :t AND source_key = 'v1'"
    ), {"t": SOURCE_TYPE}).fetchall()]
    for entry_id in ids:
        bind.execute(sa.text("DELETE FROM journal_lines WHERE entry_id = :e"), {"e": entry_id})
        bind.execute(sa.text("DELETE FROM journal_entries WHERE id = :e"), {"e": entry_id})
