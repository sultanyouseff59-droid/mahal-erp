"""Posting rules: how each business document becomes ONE balanced journal entry.
Called inside the document's own transaction, so a document and its entry commit together
or not at all.

SALE      Dr payment account(s) [per tender] / Dr 1200 receivable [unpaid, customer required]
          Cr 4000 sales revenue [net of discount, per brand]
          Dr 5000 COGS / Cr 1300 inventory [costed units only, per brand]
PURCHASE  Dr 1300 inventory [per brand] / Cr payment account(s) / Cr 2000 payable [unpaid, supplier required]
RECEIPT   Dr payment account / Cr 1200 (customer)       SUPPLIER PAYMENT  Dr 2000 (supplier) / Cr payment account
EXPENSE   Dr 6000 / Cr payment account
ADVANCE   Dr 1400 employee advances / Cr payment account
PAYROLL   Dr 6100 gross wages / Cr 1400 (advance settled) / Cr payment account (net cash)
Rounding: every amount is rounded to the cent where posted; there is no rounding account.
Uncosted units never post COGS or inventory (the two-pool costing policy)."""
from collections import defaultdict
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PaymentMethod
from app.services.ledger import Line, money

ZERO = Decimal(0)


def method_by_code(db: Session, company_id: int, code: str) -> PaymentMethod:
    m = db.scalar(select(PaymentMethod).where(PaymentMethod.company_id == company_id,
                                              PaymentMethod.code == code, PaymentMethod.is_active.is_(True)))
    if m is None:
        raise HTTPException(422, f"Unknown or inactive payment method '{code}'")
    return m


class Tender(tuple):
    """(PaymentMethod, amount) that also carries the Vodafone Cash wallet it belongs to.

    account_id/employee_id let a shift route the cash tender into the cashier's drawer account
    instead of the treasury: the sale itself is unchanged, only the account the money sits in until
    the shift closes.
    """
    wallet_id = None
    account_id = None
    cashier_id = None

    def __new__(cls, m, a, wallet_id=None):
        t = super().__new__(cls, (m, a))
        t.wallet_id = wallet_id
        return t


def resolve_wallet(db: Session, company_id: int, method, wallet_id):
    """Which wallet a Vodafone Cash amount belongs to. Named wallet: must exist and be usable.
    Not named: the default wallet when it is active; if wallets exist but none is usable the
    sale is refused (the cashier must pick or add one). No wallets set up at all: stays unassigned."""
    from app.models.wallets import Wallet
    if method.code != "vodafone_cash":
        if wallet_id is not None:
            raise HTTPException(422, "A wallet can only be set on a Vodafone Cash payment")
        return None
    if wallet_id is not None:
        w = db.get(Wallet, wallet_id)
        if w is None or w.company_id != company_id:
            raise HTTPException(422, "Unknown Vodafone Cash number")
        if w.status != "active":
            raise HTTPException(422, f"Number {w.number} is marked {w.status}; pick another number")
        return w.id
    ws = db.scalars(select(Wallet).where(Wallet.company_id == company_id)).all()
    if not ws:
        return None
    d = next((w for w in ws if w.is_default and w.status == "active"), None)
    if d is None:
        raise HTTPException(422, "No active default Vodafone Cash number; pick a number")
    return d.id


def resolve_tenders(db: Session, company_id: int, tenders, total: Decimal):
    """tenders: list of objects with .method_code and .amount, or None (= paid in full in cash,
    the entry-time default for a POS/receiving screen). Returns [(PaymentMethod, amount)] and unpaid."""
    if tenders is None:
        tenders = []
        paid_in = [(method_by_code(db, company_id, "cash"), money(total), None)] if total > 0 else []
    else:
        paid_in = []
        for t in tenders:
            m = method_by_code(db, company_id, t.method_code)
            paid_in.append((m, money(t.amount), resolve_wallet(db, company_id, m, getattr(t, "wallet_id", None))))
    merged: dict[tuple, list] = {}
    for m, a, w in paid_in:
        if a <= 0:
            raise HTTPException(422, "Payment amounts must be positive")
        merged.setdefault((m.id, w), [m, ZERO, w])[1] += a
    paid = sum((v[1] for v in merged.values()), ZERO)
    if paid > money(total):
        raise HTTPException(422, f"Payments ({paid}) exceed the invoice total ({money(total)})")
    return [Tender(m, a, w) for m, a, w in merged.values()], money(total) - paid


def allocate(total: Decimal, weights: dict) -> dict:
    """Split `total` across keys in proportion to weights, to the cent, remainder to the last key."""
    total = money(total)
    wsum = sum(weights.values(), ZERO)
    if not weights:
        return {}
    keys = list(weights)
    out, used = {}, ZERO
    for k in keys[:-1]:
        share = money(total * weights[k] / wsum) if wsum > 0 else ZERO
        out[k] = share
        used += share
    out[keys[-1]] = total - used
    return out


def sale_lines(*, revenue_by_brand: dict, cogs_by_brand: dict, tenders, unpaid: Decimal, customer_id: int | None,
               tax: Decimal = ZERO, cogs_used_by_brand: dict | None = None) -> list[Line]:
    """قيد البيع. عربية جت استبدال تكلفتها متسجلة في ١٣٢٠ (عربيات مستعملة) مش ١٣٠٠ (المخزون)،
    فلما تتباع التكلفة بتتخصم من نفس الحساب اللي اتحملت فيه — وإلا ١٣٢٠ بيكبر و١٣٠٠ بيبقى سالب."""
    lines = [Line(getattr(t, "account_id", None) or t[0].account_id, debit=t[1],
                  cashier_id=getattr(t, "cashier_id", None)) for t in tenders]
    if unpaid > 0:
        lines.append(Line("1200", debit=unpaid, customer_id=customer_id))
    for brand, amt in revenue_by_brand.items():
        lines.append(Line("4000", credit=amt, brand_id=brand))
    if tax > 0:
        # ضريبة المخرجات بتتسجل على حسابها: الإيراد والربح ما بيتضخموش بفلوس الضريبة.
        lines.append(Line("2150", credit=tax))
    for brand, amt in cogs_by_brand.items():
        if amt > 0:
            lines.append(Line("5000", debit=amt, brand_id=brand))
            lines.append(Line("1300", credit=amt, brand_id=brand))
    for brand, amt in (cogs_used_by_brand or {}).items():
        if amt > 0:
            lines.append(Line("5000", debit=amt, brand_id=brand))
            lines.append(Line("1320", credit=amt, brand_id=brand))
    return lines


def purchase_lines(*, inventory_by_brand: dict, tenders, unpaid: Decimal, supplier_id: int | None,
                   tax: Decimal = ZERO) -> list[Line]:
    lines = [Line("1300", debit=amt, brand_id=b) for b, amt in inventory_by_brand.items()]
    if tax > 0:
        lines.append(Line("1250", debit=tax))  # input VAT is an asset: it is reclaimable
    lines += [Line(m.account_id, credit=a) for m, a in tenders]
    if unpaid > 0:
        lines.append(Line("2000", credit=unpaid, supplier_id=supplier_id))
    return lines
