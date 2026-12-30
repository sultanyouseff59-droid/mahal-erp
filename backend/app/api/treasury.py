"""Treasury: the shop's money in one place. Every figure comes from the ledger, so it always
matches the accounting: the cash drawer, the bank and the Vodafone wallets are the cash-like
accounts, and every movement is a journal line that hit one of them."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import business_date, shop_today, tz_offset
from app.models import Account, Branch, Company, JournalEntry, JournalLine, TreasuryTransfer, User
from app.services.audit import log_audit, snapshot
from app.services.ledger import Line, post_entry

router = APIRouter(prefix="/treasury", tags=["treasury"])


def company_id_of(db: Session, user: User) -> int:
    return db.scalar(select(Company.id).limit(1))  # single-company system
VIEW = require_permission("accounting.view")
CREATE = require_permission("accounting.create")

ZERO = Decimal("0.00")
CASH, BANK, ELECTRONIC = "1000", ("1100", "1110"), "1010"


def _money(x) -> Decimal:
    return Decimal(x or 0).quantize(Decimal("0.01"))


def _cash_accounts(db: Session, cid: int) -> list[Account]:
    return list(db.scalars(select(Account).where(Account.company_id == cid, Account.is_cash_like.is_(True))))


def _balances(db: Session, cid: int) -> dict[str, Decimal]:
    """Signed balance (debit - credit) per cash-like account code."""
    rows = db.execute(select(Account.code, func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                      .join(JournalLine, JournalLine.account_id == Account.id)
                      .where(Account.company_id == cid, Account.is_cash_like.is_(True))
                      .group_by(Account.code)).all()
    out: dict[str, Decimal] = {}
    for code, bal in rows:
        out[code] = _money(bal)
    return out


@router.get("/summary")
def treasury_summary(tz: int | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = company_id_of(db, user)
    # الرقم الواحد = مجموع كل الخزائن المفتوحة. قبل كده كان بيجمع 1000 و1100/1110 و1010 بس،
    # فأي خزينة جديدة (فرع، درج كاشير، محفظة تانية) كانت بتتشال من الإجمالي وهي ظاهرة في الجدول.
    rows = [r for r in _cash_rows(db, cid) if r["is_active"]]
    by_kind = {"cash": ZERO, "bank": ZERO, "wallet": ZERO}
    for r in rows:
        by_kind[r["kind"]] = by_kind[r["kind"]] + Decimal(r["balance"])
    cash, bank, electronic = by_kind["cash"], by_kind["bank"], by_kind["wallet"]
    total = cash + bank + electronic

    # Journal entries are dated on the shop's own day (business_date), so "today" must be the shop's
    # day too. At 01:00 in Cairo the UTC date is still yesterday, and a cashier closing then would be
    # shown yesterday's takings. `tz` is the viewer's UTC offset in minutes, the same as the dashboard.
    off = tz_offset(tz)
    today = shop_today(off)
    cash_ids = [a.id for a in _cash_accounts(db, cid)]
    opening = ZERO
    receipts = ZERO
    payments = ZERO
    if cash_ids:
        opening = _money(db.scalar(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                                   .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                   .where(JournalLine.account_id.in_(cash_ids), JournalEntry.entry_date < today)))
        receipts = _money(db.scalar(select(func.coalesce(func.sum(JournalLine.debit), 0))
                                    .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                    .where(JournalLine.account_id.in_(cash_ids), JournalEntry.entry_date == today)))
        payments = _money(db.scalar(select(func.coalesce(func.sum(JournalLine.credit), 0))
                                    .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                    .where(JournalLine.account_id.in_(cash_ids), JournalEntry.entry_date == today)))
    in_count = out_count = 0
    if cash_ids:
        in_count = db.scalar(select(func.count()).select_from(JournalLine)
                             .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                             .where(JournalLine.account_id.in_(cash_ids), JournalEntry.entry_date == today,
                                    JournalLine.debit > 0)) or 0
        out_count = db.scalar(select(func.count()).select_from(JournalLine)
                              .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                              .where(JournalLine.account_id.in_(cash_ids), JournalEntry.entry_date == today,
                                     JournalLine.credit > 0)) or 0
    return {"today": today.isoformat(), "total": total, "cash": cash, "bank": bank, "electronic": electronic,
            "receipts_count": int(in_count), "payments_count": int(out_count),
            "opening_today": opening, "receipts_today": receipts, "payments_today": payments,
            "net_today": _money(receipts - payments), "balance_now": _money(opening + receipts - payments)}


@router.get("/movements")
def treasury_movements(limit: int = Query(default=20, ge=1, le=200), kind: str | None = None,
                       date_from: date | None = None, date_to: date | None = None,
                       db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = company_id_of(db, user)
    cash = {a.id: a for a in _cash_accounts(db, cid)}
    if not cash:
        return []
    branches = list(db.scalars(select(Branch).where(Branch.company_id == cid, Branch.is_active.is_(True))))
    one_branch = branches[0].name if len(branches) == 1 else ""  # postings carry no branch, so only a single-branch shop can name one
    stmt = (select(JournalLine, JournalEntry).join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
            .where(JournalLine.account_id.in_(list(cash)))
            .order_by(JournalEntry.entry_date.desc(), JournalLine.id.desc()))
    if date_from:
        stmt = stmt.where(JournalEntry.entry_date >= date_from)
    if date_to:
        stmt = stmt.where(JournalEntry.entry_date <= date_to)
    out = []
    for line, entry in db.execute(stmt).all():
        incoming = line.debit > 0
        if kind == "in" and not incoming:
            continue
        if kind == "out" and incoming:
            continue
        acct = cash[line.account_id]
        out.append({"id": line.id, "entry_id": entry.id, "date": entry.entry_date.isoformat(),
                    "kind": "in" if incoming else "out", "memo": entry.memo or "",
                    "amount": _money(line.debit if incoming else line.credit),
                    "method": acct.name_ar, "account_code": acct.code,
                    "time": entry.created_at.strftime("%H:%M") if entry.created_at else "",
                    "source_type": entry.source_type, "source_id": entry.source_id,
                    "branch": one_branch})
        if len(out) >= limit:
            break
    return out


@router.get("/daily")
def treasury_daily(days: int = Query(default=5, ge=1, le=31), tz: int | None = None,
                   db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = company_id_of(db, user)
    cash_ids = [a.id for a in _cash_accounts(db, cid)]
    end = shop_today(tz_offset(tz))  # the shop's day, not UTC's
    start = end - timedelta(days=days - 1)
    rows: dict[str, dict[str, Decimal]] = {}
    if cash_ids:
        got = db.execute(select(JournalEntry.entry_date, func.coalesce(func.sum(JournalLine.debit), 0),
                                func.coalesce(func.sum(JournalLine.credit), 0))
                         .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
                         .where(JournalLine.account_id.in_(cash_ids), JournalEntry.entry_date >= start,
                                JournalEntry.entry_date <= end)
                         .group_by(JournalEntry.entry_date)).all()
        for d, din, dout in got:
            rows[d.isoformat()] = {"in": _money(din), "out": _money(dout)}
    out = []
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        r = rows.get(d, {"in": ZERO, "out": ZERO})
        out.append({"date": d, "in": r["in"], "out": r["out"]})
    return out



def _flush(db: Session, msg: str) -> None:
    """flush مع رسالة عربية واضحة لو حصل تعارض (كود مكرر مثلًا)."""
    from sqlalchemy.exc import IntegrityError
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, msg)


# ------------------------------------------------------- إدارة الخزائن والتحويل بينها
"""الخزائن هي الحسابات النقدية (is_cash_like): نقدي، كاشير، فودافون، بنك، بطاقات.
الرصيد بيتقرأ من القيود دايمًا، والتحويل بين خزينتين قيد واحد: مدين للخزينة اللي استلمت،
دائن للخزينة اللي دفعت. عشان كده مجموع الخزائن ما بيتغيّرش بالتحويل، والمحاسبة تفضل مظبوطة."""
KIND_AR = {"cash": "نقدية", "bank": "بنك", "wallet": "محفظة إلكترونية"}


class AccountIn(BaseModel):
    name_ar: str = Field(min_length=2, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    kind: str = Field(default="cash")
    opening_balance: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)


class AccountPatch(BaseModel):
    name_ar: str | None = Field(default=None, min_length=2, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None


class TransferIn(BaseModel):
    from_account_id: int
    to_account_id: int
    amount: Decimal = Field(gt=0, le=999999999.99)
    moved_on: date | None = None
    reason: str | None = Field(default=None, max_length=300)


def _kind_of(a: Account) -> str:
    if a.cash_kind in KIND_AR:
        return a.cash_kind
    if a.code == "1000" or a.code == "1005":
        return "cash"
    if a.code in ("1100", "1110"):
        return "bank" if a.code == "1100" else "wallet"
    return "wallet"


def _cash_rows(db: Session, cid: int) -> list[dict]:
    accs = list(db.scalars(select(Account).where(Account.company_id == cid, Account.is_cash_like.is_(True))
                           .order_by(Account.code)))
    bal = _balances(db, cid)
    out = []
    for a in accs:
        out.append({"id": a.id, "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en,
                    "kind": _kind_of(a), "kind_ar": KIND_AR[_kind_of(a)],
                    "balance": str(_money(bal.get(a.code, ZERO))), "is_active": bool(a.is_active),
                    "is_system": bool(a.is_system)})
    return out


@router.get("/accounts")
def treasury_accounts(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = company_id_of(db, user)
    rows = _cash_rows(db, cid)
    return {"accounts": rows, "total": str(_money(sum(Decimal(r["balance"]) for r in rows if r["is_active"])))}


@router.post("/accounts", status_code=201)
def create_treasury_account(data: AccountIn, request: Request, db: Session = Depends(get_db),
                            user: User = Depends(CREATE)):
    if data.kind not in KIND_AR:
        raise HTTPException(422, "نوع الخزينة لازم يكون: نقدية أو بنك أو محفظة")
    cid = company_id_of(db, user)
    # الأكواد 4 خانات زي باقي الشجرة: نقدي 1001+ ، بنك 1101+ ، محافظ 1111+
    base = {"cash": 1000, "bank": 1100, "wallet": 1110}[data.kind]
    used = {a.code for a in db.scalars(select(Account).where(Account.company_id == cid))}
    n = 1
    while f"{base + n:04d}" in used:
        n += 1
    code = f"{base + n:04d}"
    acc = Account(company_id=cid, code=code, name_ar=data.name_ar.strip(),
                  name_en=(data.name_en or data.name_ar).strip(), type="asset",
                  is_system=False, is_cash_like=True, normal_side="debit", source="user", locked="user",
                  cash_kind=data.kind)
    db.add(acc)
    _flush(db, "في خزينة بنفس الاسم أو الكود")
    opening = _money(data.opening_balance)
    if opening > 0:
        post_entry(db, company_id=cid, entry_date=business_date(),
                   lines=[Line(acc.id, debit=opening), Line("3000", credit=opening)],
                   source_type="cash_account", source_id=acc.id, memo=f"رصيد افتتاحي — {acc.name_ar}",
                   user_id=user.id)
    log_audit(db, user=user, action="treasury.account.create", entity="accounts", entity_id=acc.id, after=snapshot(acc), request=request)
    db.commit()
    return {"id": acc.id, "code": acc.code, "name_ar": acc.name_ar, "kind": data.kind,
            "opening_balance": str(opening)}


@router.patch("/accounts/{account_id}")
def patch_treasury_account(account_id: int, data: AccountPatch, request: Request,
                           db: Session = Depends(get_db), user: User = Depends(CREATE)):
    cid = company_id_of(db, user)
    acc = db.get(Account, account_id)
    if acc is None or acc.company_id != cid or not acc.is_cash_like:
        raise HTTPException(404, "الخزينة غير موجودة")
    before = snapshot(acc)
    if data.name_ar:
        acc.name_ar = data.name_ar.strip()
    if data.name_en:
        acc.name_en = data.name_en.strip()
    if data.is_active is not None and data.is_active != acc.is_active:
        if not data.is_active:
            bal = _money(_balances(db, cid).get(acc.code, ZERO))
            if bal != 0:
                raise HTTPException(409, f"مينفعش تعطّل خزينة فيها رصيد {bal}. حوّل الرصيد لخزينة تانية الأول.")
            active = [a for a in db.scalars(select(Account).where(Account.company_id == cid,
                                                                Account.is_cash_like.is_(True),
                                                                Account.is_active.is_(True)))]
            if len(active) <= 1:
                raise HTTPException(409, "لازم تفضل خزينة واحدة مفتوحة على الأقل.")
        acc.is_active = bool(data.is_active)
    acc.locked = "user"
    log_audit(db, user=user, action="treasury.account.update", entity="accounts", entity_id=acc.id, before=before, after=snapshot(acc), request=request)
    db.commit()
    return {"id": acc.id, "name_ar": acc.name_ar, "is_active": bool(acc.is_active)}


def _transfer_out(db: Session, t: TreasuryTransfer, names: dict[int, str]) -> dict:
    return {"id": t.id, "from_account_id": t.from_account_id, "to_account_id": t.to_account_id,
            "from_name": names.get(t.from_account_id, f"#{t.from_account_id}"),
            "to_name": names.get(t.to_account_id, f"#{t.to_account_id}"),
            "amount": str(_money(t.amount)), "moved_on": t.moved_on.isoformat(),
            "reason": t.reason, "status": t.status, "entry_id": t.entry_id}


@router.get("/transfers")
def list_transfers(limit: int = Query(default=50, ge=1, le=300), db: Session = Depends(get_db),
                   user: User = Depends(VIEW)):
    cid = company_id_of(db, user)
    rows = list(db.scalars(select(TreasuryTransfer).where(TreasuryTransfer.company_id == cid)
                           .order_by(TreasuryTransfer.moved_on.desc(), TreasuryTransfer.id.desc())
                           .limit(limit)))
    names = {a.id: a.name_ar for a in db.scalars(select(Account).where(Account.company_id == cid))}
    return {"transfers": [_transfer_out(db, t, names) for t in rows]}


@router.post("/transfers", status_code=201)
def create_transfer(data: TransferIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(CREATE)):
    cid = company_id_of(db, user)
    if data.from_account_id == data.to_account_id:
        raise HTTPException(422, "اختار خزينتين مختلفتين: من خزينة → لخزينة.")
    src = db.get(Account, data.from_account_id)
    dst = db.get(Account, data.to_account_id)
    for a in (src, dst):
        if a is None or a.company_id != cid or not a.is_cash_like:
            raise HTTPException(404, "خزينة غير موجودة")
        if not a.is_active:
            raise HTTPException(409, f"الخزينة «{a.name_ar}» معطّلة. فعّلها أو اختار غيرها.")
    amount = _money(data.amount)
    if amount <= 0:
        raise HTTPException(422, "المبلغ لازم يكون أكبر من صفر")
    bal = _money(_balances(db, cid).get(src.code, ZERO))
    if amount > bal:
        raise HTTPException(409, f"رصيد «{src.name_ar}» {bal} — مينفعش تحوّل {amount}.")
    moved_on = data.moved_on or business_date()
    # السجل الأول عشان ياخد id، وبعدين القيد بنفس الـid: لو حطينا 0 كل التحويلات كانت
    # هتاخد نفس القيد (post_entry بيمنع التكرار بنفس المصدر) والرصيد مكانش هيتغيّر.
    t = TreasuryTransfer(company_id=cid, from_account_id=src.id, to_account_id=dst.id, amount=amount,
                         moved_on=moved_on, reason=(data.reason or "").strip() or None, status="posted",
                         entry_id=None, created_by_id=user.id)
    db.add(t)
    _flush(db, "التحويل اتسجل بالفعل")
    entry, _created = post_entry(db, company_id=cid, entry_date=moved_on,
                                 lines=[Line(dst.id, debit=amount), Line(src.id, credit=amount)],
                                 source_type="transfer", source_id=t.id,
                                 memo=data.reason or f"تحويل من {src.name_ar} إلى {dst.name_ar}",
                                 user_id=user.id)
    t.entry_id = entry.id
    log_audit(db, user=user, action="treasury.transfer", entity="treasury_transfers", entity_id=t.id, after=snapshot(t), request=request)
    db.commit()
    names = {src.id: src.name_ar, dst.id: dst.name_ar}
    return _transfer_out(db, t, names)


@router.post("/transfers/{transfer_id}/void")
def void_transfer(transfer_id: int, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(CREATE)):
    cid = company_id_of(db, user)
    t = db.get(TreasuryTransfer, transfer_id)
    if t is None or t.company_id != cid:
        raise HTTPException(404, "التحويل غير موجود")
    if t.status == "voided":
        return {"id": t.id, "status": "voided"}
    src = db.get(Account, t.from_account_id)
    dst = db.get(Account, t.to_account_id)
    post_entry(db, company_id=cid, entry_date=business_date(),
               lines=[Line(src.id, debit=t.amount), Line(dst.id, credit=t.amount)],
               source_type="transfer_void", source_id=t.id, memo=f"إلغاء تحويل #{t.id}", user_id=user.id)
    t.status = "voided"
    log_audit(db, user=user, action="treasury.transfer.void", entity="treasury_transfers", entity_id=t.id, after=snapshot(t), request=request)
    db.commit()
    return {"id": t.id, "status": "voided"}
