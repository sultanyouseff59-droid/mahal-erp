"""Vodafone Cash numbers. Internal tracking only: nothing here touches a real wallet.

Balance of a number = opening balance + received (sales payments, customer receipts, deposits,
transfers in) - paid out (purchase payments, supplier payments, expenses, cash withdrawals, fees,
transfers out). Voided documents are excluded. Money that went through the Vodafone ledger
account without a number (old documents, returns refunded by Vodafone Cash) is shown as
'unassigned' so the sum always ties back to the ledger."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.hr import Advance
from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import (Company, Expense, PurchaseReturn, SalesReturn, JournalEntry, JournalLine, PartyPayment, PurchaseInvoice, PurchasePayment,
                        SalesInvoice, SalesPayment, User)
from app.models.ledger import Account
from app.models.wallets import Wallet, WalletMove
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import Line, money, post_entry

router = APIRouter(prefix="/wallets", tags=["wallets"])
VIEW = require_permission("wallets.view")
CREATE = require_permission("wallets.create")
UPDATE = require_permission("wallets.update")
ZERO = Decimal(0)
STATUSES = ("active", "full", "unavailable")


class WalletIn(BaseModel):
    number: str = Field(min_length=3, max_length=30)
    label: str | None = Field(default=None, max_length=100)
    opening_balance: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)
    opened_on: date | None = None      # تاريخ الرصيد الافتتاحي في القيد
    limit_amount: Decimal | None = Field(default=None, gt=0, le=999999999.99)
    is_default: bool = False
    note: str | None = Field(default=None, max_length=300)


class WalletPatch(BaseModel):
    label: str | None = Field(default=None, max_length=100)
    status: str | None = None
    limit_amount: Decimal | None = Field(default=None, gt=0, le=999999999.99)
    clear_limit: bool = False
    is_default: bool | None = None
    note: str | None = Field(default=None, max_length=300)


class MoveIn(BaseModel):
    kind: str
    amount: Decimal = Field(gt=0, le=999999999.99)
    to_wallet_id: int | None = None
    moved_on: date | None = None
    note: str | None = Field(default=None, max_length=300)


def _cid(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))


def _s(db, stmt):
    return db.scalar(stmt) or ZERO


def _stats(db: Session, w: Wallet) -> dict:
    sp = (SalesPayment.wallet_id == w.id) & (SalesInvoice.status == "posted")
    sales = db.execute(select(func.coalesce(func.sum(SalesPayment.amount), 0), func.count(SalesPayment.id),
                              func.count(func.distinct(SalesPayment.invoice_id)))
                       .join(SalesInvoice, SalesInvoice.id == SalesPayment.invoice_id).where(sp)).one()
    rec = db.execute(select(func.coalesce(func.sum(PartyPayment.amount), 0), func.count(PartyPayment.id))
                     .where(PartyPayment.wallet_id == w.id, PartyPayment.kind == "customer_receipt")).one()
    purch = _s(db, select(func.sum(PurchasePayment.amount)).join(PurchaseInvoice, PurchaseInvoice.id == PurchasePayment.invoice_id)
               .where(PurchasePayment.wallet_id == w.id, PurchaseInvoice.status == "posted"))
    supp = _s(db, select(func.sum(PartyPayment.amount)).where(PartyPayment.wallet_id == w.id, PartyPayment.kind == "supplier_payment"))
    ref_out = _s(db, select(func.sum(SalesReturn.refund_total)).where(SalesReturn.wallet_id == w.id))
    ref_in = _s(db, select(func.sum(PurchaseReturn.total)).where(PurchaseReturn.wallet_id == w.id))
    exp = _s(db, select(func.sum(Expense.amount)).where(Expense.wallet_id == w.id, Expense.status == "posted"))
    adv = _s(db, select(func.sum(Advance.amount)).where(Advance.wallet_id == w.id))
    mv = lambda kind, col=WalletMove.wallet_id: _s(db, select(func.sum(WalletMove.amount)).where(col == w.id, WalletMove.kind == kind, WalletMove.status == "posted"))  # noqa: E731
    withdraw, deposit, fee, t_out = mv("withdraw_cash"), mv("deposit_cash"), mv("fee"), mv("transfer")
    t_in = mv("transfer", WalletMove.to_wallet_id)
    received = sales[0] + rec[0]
    inflow = received + deposit + t_in + ref_in
    outflow = purch + supp + exp + adv + withdraw + fee + t_out + ref_out
    balance = w.opening_balance + inflow - outflow
    moves_n = db.scalar(select(func.count(WalletMove.id)).where(WalletMove.wallet_id == w.id, WalletMove.status == "posted")) or 0
    return {"id": w.id, "number": w.number, "label": w.label, "status": w.status, "is_default": w.is_default,
            "opening_balance": str(w.opening_balance), "limit_amount": str(w.limit_amount) if w.limit_amount is not None else None,
            "note": w.note, "received_total": str(received), "received_from_sales": str(sales[0]), "received_from_receipts": str(rec[0]),
            "transfers_in_count": sales[1] + rec[1], "invoice_count": sales[2],
            "paid_out_total": str(outflow), "withdrawn_cash": str(withdraw), "deposited_cash": str(deposit), "fees": str(fee),
            "refunds_out": str(ref_out), "refunds_in": str(ref_in), "paid_purchases": str(purch), "paid_suppliers": str(supp), "paid_expenses": str(exp), "paid_advances": str(adv),
            "moves_count": moves_n, "balance": str(balance),
            "over_limit": bool(w.limit_amount is not None and balance > w.limit_amount),
            "net_movement": inflow - outflow}


def _ledger_vodafone(db: Session, cid: int) -> Decimal:
    acc = db.scalar(select(Account.id).where(Account.company_id == cid, Account.code == "1010"))
    if acc is None:
        return ZERO
    d, c = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                      .where(JournalLine.account_id == acc)).one()
    return Decimal(d) - Decimal(c)


@router.get("")
def list_wallets(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = _cid(db)
    ws = db.scalars(select(Wallet).where(Wallet.company_id == cid).order_by(Wallet.is_default.desc(), Wallet.id)).all()
    rows = [_stats(db, w) for w in ws]
    attributed = sum((r["net_movement"] for r in rows), ZERO)
    ledger = _ledger_vodafone(db, cid)
    for r in rows:
        r.pop("net_movement")
    return {"wallets": rows, "ledger_vodafone_balance": str(ledger), "unassigned": str(ledger - attributed),
            "total_balance": str(sum((Decimal(r["balance"]) for r in rows), ZERO))}


@router.get("/usable")
def usable(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """What the till needs: numbers it may receive on (active first, default first). Not sensitive balances."""
    ws = db.scalars(select(Wallet).where(Wallet.company_id == _cid(db)).order_by(Wallet.is_default.desc(), Wallet.id)).all()
    return [{"id": w.id, "number": w.number, "label": w.label, "status": w.status, "is_default": w.is_default} for w in ws]


@router.post("", status_code=201)
def create_wallet(data: WalletIn, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    cid = _cid(db)
    number = "".join(ch for ch in data.number if ch.isdigit() or ch == "+")
    if len(number) < 3:
        raise HTTPException(422, "Enter a valid number")
    if db.scalar(select(Wallet.id).where(Wallet.company_id == cid, Wallet.number == number)):
        raise HTTPException(409, "This number is already added")
    first = db.scalar(select(func.count(Wallet.id)).where(Wallet.company_id == cid)) == 0
    opening = money(data.opening_balance)
    w = Wallet(company_id=cid, number=number, label=data.label, opening_balance=opening,
               limit_amount=data.limit_amount, note=data.note, is_default=False)
    flush_or_409(db, w)
    if data.is_default or first:
        _make_default(db, cid, w)
    # الرصيد الافتتاحي فلوس: لازم يترحّل قيد (مدين المحفظة / دائن رأس المال)، مش يتكتب في الشاشة بس.
    # من غير القيد ده كان 1010 في الدفتر = 0 والشاشة تقول 500.
    if opening and opening > 0:
        from app.services.ledger import Line, post_entry, seed_ledger
        from app.models import Company
        seed_ledger(db, db.get(Company, cid))
        post_entry(db, company_id=cid, entry_date=data.opened_on or date.today(),
                   source_type="wallet_opening", source_id=w.id,
                   lines=[Line("1010", debit=opening, memo=f"رصيد افتتاحي محفظة {number}"),
                          Line("3000", credit=opening, memo=f"رصيد افتتاحي محفظة {number}")],
                   memo=f"رصيد افتتاحي — محفظة {number}", user_id=getattr(user, "id", None))
    log_audit(db, user=user, action="create", entity="wallets", entity_id=w.id, after=snapshot(w), request=request)
    db.commit()
    return _stats(db, w)


def _make_default(db: Session, cid: int, w: Wallet) -> None:
    for o in db.scalars(select(Wallet).where(Wallet.company_id == cid, Wallet.is_default.is_(True))).all():
        o.is_default = False
    w.is_default = True


@router.patch("/{wid}")
def patch_wallet(wid: int, data: WalletPatch, request: Request, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    w = db.get(Wallet, wid)
    if w is None:
        raise HTTPException(404, "Number not found")
    before = snapshot(w)
    if data.status is not None:
        if data.status not in STATUSES:
            raise HTTPException(422, "Status must be active, full or unavailable")
        w.status = data.status
    if data.label is not None:
        w.label = data.label
    if data.note is not None:
        w.note = data.note
    if data.clear_limit:
        w.limit_amount = None
    elif data.limit_amount is not None:
        w.limit_amount = data.limit_amount
    if data.is_default:
        if w.status != "active":
            raise HTTPException(422, "Only an active number can be the default")
        _make_default(db, w.company_id, w)
    elif data.is_default is False and w.is_default:
        raise HTTPException(422, "Pick another number as the default instead")
    if w.is_default and w.status != "active":
        # The default went full/unavailable: hand the default to the next active number so sales keep working.
        w.is_default = False
        nxt = db.scalar(select(Wallet).where(Wallet.company_id == w.company_id, Wallet.status == "active", Wallet.id != w.id).order_by(Wallet.id))
        if nxt is not None:
            nxt.is_default = True
    log_audit(db, user=user, action="update", entity="wallets", entity_id=w.id, before=before, after=snapshot(w), request=request)
    db.commit()
    return _stats(db, w)


@router.post("/{wid}/moves", status_code=201)
def add_move(wid: int, data: MoveIn, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    """Record money leaving/entering the wallet outside sales: withdraw to the cash drawer, deposit, fee, move to another number."""
    w = db.scalar(select(Wallet).where(Wallet.id == wid).with_for_update())
    if w is None:
        raise HTTPException(404, "Number not found")
    if data.kind not in ("withdraw_cash", "deposit_cash", "fee", "transfer"):
        raise HTTPException(422, "Unknown movement type")
    amount = money(data.amount)
    to = None
    if data.kind == "transfer":
        to = db.get(Wallet, data.to_wallet_id) if data.to_wallet_id else None
        if to is None or to.id == w.id or to.company_id != w.company_id:
            raise HTTPException(422, "Pick a different number to move the money to")
    elif data.to_wallet_id is not None:
        raise HTTPException(422, "to_wallet_id is only for moving between numbers")
    if data.kind != "deposit_cash":
        bal = Decimal(_stats(db, w)["balance"])
        if amount > bal:
            raise HTTPException(422, f"Amount ({amount}) is more than the recorded balance of this number ({bal})")
    mv = WalletMove(company_id=w.company_id, wallet_id=w.id, kind=data.kind, amount=amount, to_wallet_id=to.id if to else None,
                    moved_on=data.moved_on or date.today(), note=data.note, created_by_id=user.id)
    flush_or_409(db, mv)
    db.refresh(mv)
    _post_move(db, mv, user, reverse=False)
    log_audit(db, user=user, action="create", entity="wallet_moves", entity_id=mv.id, after=snapshot(mv), request=request)
    db.commit()
    return _move_out(mv)


def _post_move(db: Session, mv: WalletMove, user: User, reverse: bool) -> None:
    if mv.kind == "transfer":
        return  # same ledger account (Vodafone Cash): only the per-number split changes
    cash, voda, exp = "1000", "1010", "6000"
    if mv.kind == "withdraw_cash":
        lines = [Line(cash, debit=mv.amount), Line(voda, credit=mv.amount)]
    elif mv.kind == "deposit_cash":
        lines = [Line(voda, debit=mv.amount), Line(cash, credit=mv.amount)]
    else:
        lines = [Line(exp, debit=mv.amount), Line(voda, credit=mv.amount)]
    if reverse:
        lines = [Line(l.account, debit=l.credit, credit=l.debit) for l in lines]
    post_entry(db, company_id=mv.company_id, entry_date=date.today() if reverse else mv.moved_on, lines=lines,
               source_type="wallet_move_void" if reverse else "wallet_move", source_id=mv.id,
               memo=f"فودافون كاش — {mv.kind}", user_id=user.id)


def _move_out(m: WalletMove) -> dict:
    return {"id": m.id, "wallet_id": m.wallet_id, "kind": m.kind, "amount": str(m.amount), "to_wallet_id": m.to_wallet_id,
            "moved_on": m.moved_on.isoformat(), "note": m.note, "status": m.status}


@router.post("/moves/{mid}/void")
def void_move(mid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    """Append-only: a wrong movement is cancelled by a mirror journal entry, never deleted."""
    mv = db.scalar(select(WalletMove).where(WalletMove.id == mid).with_for_update())
    if mv is None:
        raise HTTPException(404, "Movement not found")
    if mv.status == "voided":
        raise HTTPException(409, "Already cancelled")
    mv.status = "voided"
    db.flush()
    _post_move(db, mv, user, reverse=True)
    log_audit(db, user=user, action="void", entity="wallet_moves", entity_id=mv.id, after=snapshot(mv), request=request)
    db.commit()
    return _move_out(mv)


@router.get("/{wid}/statement")
def statement(wid: int, limit: int = 200, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Every recorded line on one number, newest first: what came in (with its invoice) and what went out."""
    w = db.get(Wallet, wid)
    if w is None:
        raise HTTPException(404, "Number not found")
    rows = []
    for p, inv in db.execute(select(SalesPayment, SalesInvoice).join(SalesInvoice, SalesInvoice.id == SalesPayment.invoice_id)
                             .where(SalesPayment.wallet_id == w.id)).all():
        rows.append({"at": p.created_at.isoformat(), "dir": "in", "type": "sale", "amount": str(p.amount), "ref": inv.number,
                     "invoice_id": inv.id, "voided": inv.status == "voided"})
    for p in db.scalars(select(PartyPayment).where(PartyPayment.wallet_id == w.id)).all():
        rows.append({"at": p.created_at.isoformat(), "dir": "in" if p.kind == "customer_receipt" else "out",
                     "type": "receipt" if p.kind == "customer_receipt" else "supplier_payment", "amount": str(p.amount),
                     "ref": p.note or "", "voided": False})
    for p, inv in db.execute(select(PurchasePayment, PurchaseInvoice).join(PurchaseInvoice, PurchaseInvoice.id == PurchasePayment.invoice_id)
                             .where(PurchasePayment.wallet_id == w.id)).all():
        rows.append({"at": p.created_at.isoformat(), "dir": "out", "type": "purchase", "amount": str(p.amount), "ref": inv.number,
                     "voided": inv.status == "voided"})
    for r in db.scalars(select(SalesReturn).where(SalesReturn.wallet_id == w.id)).all():
        rows.append({"at": r.created_at.isoformat(), "dir": "out", "type": "sales_return", "amount": str(r.refund_total), "ref": r.number, "voided": False})
    for r in db.scalars(select(PurchaseReturn).where(PurchaseReturn.wallet_id == w.id)).all():
        rows.append({"at": r.created_at.isoformat(), "dir": "in", "type": "purchase_return", "amount": str(r.total), "ref": r.number, "voided": False})
    for e in db.scalars(select(Expense).where(Expense.wallet_id == w.id)).all():
        rows.append({"at": e.created_at.isoformat(), "dir": "out", "type": "expense", "amount": str(e.amount), "ref": e.title,
                     "voided": e.status == "voided"})
    for a in db.scalars(select(Advance).where(Advance.wallet_id == w.id)).all():
        rows.append({"at": a.created_at.isoformat(), "dir": "out", "type": "advance", "amount": str(a.amount), "ref": a.note or "", "voided": False})
    for m in db.scalars(select(WalletMove).where((WalletMove.wallet_id == w.id) | (WalletMove.to_wallet_id == w.id))).all():
        incoming = m.kind == "deposit_cash" or (m.kind == "transfer" and m.to_wallet_id == w.id)
        rows.append({"at": m.created_at.isoformat(), "dir": "in" if incoming else "out", "type": m.kind, "amount": str(m.amount),
                     "ref": m.note or "", "move_id": m.id, "voided": m.status == "voided"})
    rows.sort(key=lambda r: r["at"], reverse=True)
    return {"wallet": _stats(db, w) | {"net_movement": None}, "rows": rows[:min(limit, 500)]}
