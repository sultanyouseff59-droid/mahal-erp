"""Admin-only chart-of-accounts additions and manual journal entries.

A manual entry must balance, has at least two lines and is never edited afterwards (a mistake is fixed with a new
entry). Receivable (1200) and payable (2000) control accounts are refused here: they move only through invoices and
payments so customer/supplier balances stay true."""
import re
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.accounting import _company_id
from app.api.admin_reset import _admin_ids
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import Account, JournalEntry, User
from app.services.audit import log_audit
from app.services.ledger import Line, money, post_entry

router = APIRouter(tags=["accounting"])
CONTROL = {"1200", "2000"}


def _admin(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    if not user.is_active or user.id not in _admin_ids(db):
        raise HTTPException(403, "Only an administrator can add accounts or manual journal entries")
    return user


class AccountIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name_ar: str = Field(min_length=1, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    type: str
    parent_code: str | None = None
    is_cash_like: bool = False


@router.post("/accounting/accounts", status_code=201)
def create_account(data: AccountIn, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    if data.type not in ("asset", "liability", "equity", "revenue", "expense"):
        raise HTTPException(422, "Account type must be asset, liability, equity, revenue or expense")
    code = data.code.strip()
    if not re.fullmatch(r"[0-9A-Za-z\-]+", code):
        raise HTTPException(422, "Account code: letters, digits and dashes only")
    cid = _company_id(db)
    if db.scalar(select(Account.id).where(Account.company_id == cid, Account.code == code)):
        raise HTTPException(409, f"Account code {code} already exists")
    parent = None
    if data.parent_code:
        parent = db.scalar(select(Account).where(Account.company_id == cid, Account.code == data.parent_code))
        if parent is None:
            raise HTTPException(422, "Parent account not found")
    a = Account(company_id=cid, code=code, name_ar=data.name_ar.strip(), name_en=(data.name_en or data.name_ar).strip(),
                type=data.type, parent_id=parent.id if parent else None, is_system=False,
                is_cash_like=bool(data.is_cash_like and data.type == "asset"))
    db.add(a); db.flush()
    log_audit(db, user=user, action="create", entity="accounts", entity_id=a.id,
              after={"code": a.code, "name_ar": a.name_ar, "type": a.type}, request=request)
    db.commit()
    return {"id": a.id, "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en, "type": a.type, "is_cash_like": a.is_cash_like}


class ManualLine(BaseModel):
    account_code: str
    debit: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)
    credit: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)


class ManualEntry(BaseModel):
    entry_date: date | None = None
    memo: str = Field(min_length=3, max_length=500)
    lines: list[ManualLine] = Field(min_length=2, max_length=40)


@router.post("/accounting/manual-journal", status_code=201)
def manual_journal(data: ManualEntry, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    cid = _company_id(db)
    lines = []
    for l in data.lines:
        if l.debit > 0 and l.credit > 0:
            raise HTTPException(422, "A line is either debit or credit, not both")
        if l.debit <= 0 and l.credit <= 0:
            raise HTTPException(422, "Every line needs a debit or a credit amount")
        if l.account_code in CONTROL:
            raise HTTPException(422, f"Account {l.account_code} (customers/suppliers control) moves only through invoices and payments")
        acc = db.scalar(select(Account).where(Account.company_id == cid, Account.code == l.account_code, Account.is_active.is_(True)))
        if acc is None:
            raise HTTPException(422, f"Account {l.account_code} not found")
        lines.append(Line(account=acc.id, debit=l.debit, credit=l.credit))
    d, c = sum((money(x.debit) for x in lines), Decimal(0)), sum((money(x.credit) for x in lines), Decimal(0))
    if d != c:
        raise HTTPException(422, f"Entry does not balance: debit {d} credit {c}")
    n = (db.scalar(select(func.count(JournalEntry.id)).where(JournalEntry.source_type == "manual")) or 0) + 1
    e, _ = post_entry(db, company_id=cid, entry_date=data.entry_date or date.today(), lines=lines, source_type="manual",
                      source_id=n, memo=data.memo.strip(), user_id=user.id)
    log_audit(db, user=user, action="create", entity="journal_entries", entity_id=e.id,
              after={"number": e.number, "memo": e.memo, "debit": str(d), "credit": str(c), "lines": len(lines)}, request=request)
    db.commit()
    return {"id": e.id, "number": e.number, "debit": str(d), "credit": str(c)}
