"""Fixed-asset ledger postings: explicit, previewed, deliberate. Nothing here runs on its own.

- Acquisition / opening entry: Dr 1500 Fixed assets (cost); Cr the funding account the operator chose;
  optionally Cr 1590 for an opening accumulated depreciation the operator states. There is NO default
  funding account, start date or opening depreciation: the caller supplies each, sees a preview, then posts.
- Monthly depreciation: Dr 6200 / Cr 1590 for ONE month, only for assets whose acquisition is posted, only for
  months after the acquisition entry's month, and only when every earlier month already has an entry.
- Posting requires the hash of a matching preview, recomputed on the server at commit, and an explicit
  posting date (the depreciation date must fall inside its month).
- Both are idempotent (source key) and corrected only by a reversing entry. No migration posts anything."""
import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.assets import book_value
from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Account, Asset, Company, JournalEntry, JournalLine, Supplier, User
from app.services.audit import log_audit
from app.services.ledger import Line, account_id, post_entry, reverse_entry, money, seed_ledger

router = APIRouter(tags=["assets"])
POST = require_permission("accounting.post", unrestricted=True)
VIEW = require_permission("accounting.view", unrestricted=True)

ACQ, DEP, DISP = "asset_acquisition", "asset_depreciation", "asset_disposal"


class AcquisitionIn(BaseModel):
    entry_date: date
    funding_account: str = Field(min_length=1, max_length=10)   # account code: a cash-like account, 3000 or 2000
    supplier_id: int | None = None                              # required when funding_account is 2000
    opening_accumulated_depreciation: Decimal = Field(ge=0, le=999999999.99)   # explicit, even when it is 0
    preview_hash: str | None = None                             # from the preview; required to post


class PeriodIn(BaseModel):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    entry_date: date                                            # explicit posting date, inside the period's month
    preview_hash: str | None = None


def _check_date(d: PeriodIn):
    if d.entry_date.strftime("%Y-%m") != d.period:
        raise HTTPException(422, "تاريخ الترحيل لازم يبقى جوه شهر الفترة")


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:24]


def _asset(db: Session, asset_id: int) -> Asset:
    a = db.scalar(select(Asset).where(Asset.id == asset_id).with_for_update())
    if a is None:
        raise HTTPException(404, "الأصل مش موجود")
    return a


def _entry(db, cid, kind, asset_id, key=""):
    return db.scalar(select(JournalEntry).where(
        JournalEntry.company_id == cid, JournalEntry.source_type == kind,
        JournalEntry.source_id == asset_id, JournalEntry.source_key == key))


def _dep_entries(db, cid, asset_id: int, period: str) -> list[JournalEntry]:
    """Every depreciation entry ever posted for this asset and period: key 'YYYY-MM' then 'YYYY-MM#2', '#3'... (history is append-only)."""
    return [e for e in db.scalars(select(JournalEntry).where(
        JournalEntry.company_id == cid, JournalEntry.source_type == DEP, JournalEntry.source_id == asset_id).order_by(JournalEntry.id))
        if e.source_key.split("#")[0] == period]


def _live_dep(db, cid, asset_id: int, period: str):
    """The one non-reversed entry for the period, or None."""
    return next((e for e in _dep_entries(db, cid, asset_id, period) if not _reversed(db, e)), None)


def _dep_key(db, cid, asset_id: int, period: str) -> str:
    n = len(_dep_entries(db, cid, asset_id, period))
    return period if n == 0 else f"{period}#{n + 1}"


def _reversed(db, e) -> bool:
    return e is not None and db.scalar(select(JournalEntry.id).where(JournalEntry.reversal_of_id == e.id)) is not None


def _acq_lines(db, cid, asset: Asset, d: AcquisitionIn) -> list[Line]:
    acc = db.scalar(select(Account).where(Account.company_id == cid, Account.code == d.funding_account))
    if acc is None:
        raise HTTPException(422, "حساب التمويل مش معروف")
    if not (acc.is_cash_like or acc.code in ("3000", "2000")):
        raise HTTPException(422, "التمويل لازم يكون خزينة/بنك، أو 2000 (مستحق للمورد)، أو 3000 (رأس المال)")
    if acc.code == "2000":
        if d.supplier_id is None or db.get(Supplier, d.supplier_id) is None:
            raise HTTPException(422, "الشراء الآجل (2000) محتاج مورد — اختار المورد")
    opening = money(d.opening_accumulated_depreciation)
    if opening > asset.cost - asset.salvage_value:
        raise HTTPException(422, "الاستهلاك المتراكم الافتتاحي أكبر من التكلفة ناقص القيمة التخريدية — قلّل الرقم")
    if d.entry_date < asset.purchase_date:
        raise HTTPException(422, "تاريخ الترحيل قبل تاريخ شراء الأصل — اختار تاريخ بعده")
    cost = money(asset.cost)
    if cost <= 0:
        raise HTTPException(422, "تكلفة الأصل لازم تكون أكبر من صفر")
    lines = [Line("1500", debit=cost, memo=asset.code),
             Line(acc.code, credit=cost - opening, supplier_id=d.supplier_id if acc.code == "2000" else None,
                  memo=asset.code)]
    if opening > 0:
        lines.append(Line("1590", credit=opening, memo=asset.code))
    return [l for l in lines if l.debit > 0 or l.credit > 0]


def _view(db, cid, lines):
    names = {a.code: (a.name_ar, a.name_en) for a in db.scalars(select(Account).where(Account.company_id == cid))}
    sup = {sid: db.get(Supplier, sid).name for sid in {l.supplier_id for l in lines if l.supplier_id} if db.get(Supplier, sid)}
    return [{"account": l.account, "name_ar": names[l.account][0], "name_en": names[l.account][1],
             "debit": str(money(l.debit)), "credit": str(money(l.credit)),
             "party": sup.get(l.supplier_id) if l.supplier_id else None} for l in lines]


def _acq_hash(a: Asset, d: AcquisitionIn, lines) -> str:
    return _hash({"asset": a.id, "cost": a.cost, "salvage": a.salvage_value, "life": a.useful_life_months,
                  "date": d.entry_date, "funding": d.funding_account, "supplier": d.supplier_id,
                  "lines": [[l.account, money(l.debit), money(l.credit)] for l in lines]})


def _computed_acc(asset: Asset, on: date) -> Decimal:
    return book_value(asset, on)[1]


@router.post("/assets/{asset_id}/acquisition/preview")
def acquisition_preview(asset_id: int, data: AcquisitionIn, db: Session = Depends(get_db),
                        user: User = Depends(VIEW)):
    cid = db.scalar(select(Company.id).limit(1))
    a = db.get(Asset, asset_id)
    if a is None:
        raise HTTPException(404, "الأصل مش موجود")
    lines = _acq_lines(db, cid, a, data)
    ex = _entry(db, cid, ACQ, a.id)
    return {"asset": a.code, "already_posted": ex is not None, "lines": _view(db, cid, lines),
            "entry_date": data.entry_date, "preview_hash": _acq_hash(a, data, lines),
            "computed_accumulated_depreciation_at_entry_date": str(_computed_acc(a, data.entry_date)),
            "stated_opening_accumulated_depreciation": str(money(data.opening_accumulated_depreciation)),
            "note": "Depreciation will only be posted for months after the entry date's month."}


@router.post("/assets/{asset_id}/acquisition/post", status_code=201)
def acquisition_post(asset_id: int, data: AcquisitionIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(POST)):
    cid = db.scalar(select(Company.id).limit(1))
    a = _asset(db, asset_id)
    ex = _entry(db, cid, ACQ, a.id)
    if ex is not None:
        raise HTTPException(409, f"استحواذ الأصل ده مترحّل قبل كده بقيد {ex.number}")
    lines = _acq_lines(db, cid, a, data)
    if data.preview_hash != _acq_hash(a, data, lines):
        raise HTTPException(409, "لازم تعمل معاينة الأول (أو الأرقام اتغيرت بعد المعاينة) — اعمل معاينة وبعدين رحّل")
    entry, _ = post_entry(db, company_id=cid, entry_date=data.entry_date, lines=lines,
                          source_type=ACQ, source_id=a.id, memo=f"أصل {a.code} — شراء/قيد افتتاحي",
                          user_id=user.id)
    log_audit(db, user=user, action="post", entity="asset_acquisition", entity_id=a.id,
              after={"entry": entry.number, "funding": data.funding_account}, request=request)
    db.commit()
    return {"entry_id": entry.id, "number": entry.number}


def _plan(db, cid, period: str):
    y, m = int(period[:4]), int(period[5:])
    cur = date(y, m, 1)
    prev = date(y - 1, 12, 1) if m == 1 else date(y, m - 1, 1)
    rows, skipped, total = [], [], Decimal(0)
    for a in db.scalars(select(Asset).order_by(Asset.id)).all():
        acq = _entry(db, cid, ACQ, a.id)
        if acq is None or _reversed(db, acq):
            skipped.append({"asset": a.code, "reason": "acquisition not posted", "code": "not_posted"}); continue
        if (cur.year, cur.month) <= (acq.entry_date.year, acq.entry_date.month):
            skipped.append({"asset": a.code, "reason": "period is not after the acquisition entry month", "code": "not_after_acq"}); continue
        if a.status == "disposed" and a.disposed_at and (a.disposed_at.year, a.disposed_at.month) <= (y, m) and _entry(db, cid, DISP, a.id) is not None:
            skipped.append({"asset": a.code, "reason": "disposed before this period", "code": "disposed"}); continue
        # every month between the acquisition month and this one must already have an entry
        k = date(acq.entry_date.year + (acq.entry_date.month // 12), acq.entry_date.month % 12 + 1, 1)
        missing = None
        while k < cur:
            if _live_dep(db, cid, a.id, k.strftime("%Y-%m")) is None:
                missing = k.strftime("%Y-%m"); break
            k = date(k.year + (k.month // 12), k.month % 12 + 1, 1)
        if missing:
            skipped.append({"asset": a.code, "reason": f"earlier period {missing} not posted", "code": "earlier_missing", "period": missing}); continue
        if _live_dep(db, cid, a.id, period) is not None:
            skipped.append({"asset": a.code, "reason": "already posted", "code": "already_posted"}); continue
        amt = _computed_acc(a, cur) - _computed_acc(a, prev)
        if amt <= 0:
            skipped.append({"asset": a.code, "reason": "nothing to depreciate", "code": "nothing"}); continue
        rows.append((a, amt)); total += amt
    return rows, skipped, total


def _dep_hash(d: PeriodIn, rows) -> str:
    return _hash({"period": d.period, "date": d.entry_date, "rows": [[a.id, amt] for a, amt in rows]})


@router.post("/assets/depreciation/preview")
def depreciation_preview(data: PeriodIn, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = db.scalar(select(Company.id).limit(1))
    _check_date(data)
    rows, skipped, total = _plan(db, cid, data.period)
    return {"period": data.period, "entry_date": data.entry_date, "total": str(total),
            "preview_hash": _dep_hash(data, rows),
            "assets": [{"asset": a.code, "amount": str(amt)} for a, amt in rows], "skipped": skipped}


@router.post("/assets/depreciation/post", status_code=201)
def depreciation_post(data: PeriodIn, request: Request, db: Session = Depends(get_db), user: User = Depends(POST)):
    cid = db.scalar(select(Company.id).limit(1))
    for a in db.scalars(select(Asset).order_by(Asset.id).with_for_update()).all():
        pass  # lock all assets in a stable order so two runs cannot interleave
    _check_date(data)
    rows, skipped, total = _plan(db, cid, data.period)
    if not rows:
        raise HTTPException(409, {"message": "مفيش حاجة تترحّل للفترة دي", "skipped": skipped})
    if data.preview_hash != _dep_hash(data, rows):
        raise HTTPException(409, "لازم تعمل معاينة الأول (أو الأرقام اتغيرت بعد المعاينة) — اعمل معاينة وبعدين رحّل")
    last = data.entry_date
    posted = []
    for a, amt in rows:
        e, _ = post_entry(db, company_id=cid, entry_date=last, source_type=DEP, source_id=a.id,
                          source_key=_dep_key(db, cid, a.id, data.period), user_id=user.id, memo=f"إهلاك {a.code} — {data.period}",
                          lines=[Line("6200", debit=amt, memo=a.code), Line("1590", credit=amt, memo=a.code)])
        posted.append({"asset": a.code, "amount": str(amt), "entry": e.number})
    log_audit(db, user=user, action="post", entity="asset_depreciation", entity_id=0,
              after={"period": data.period, "total": str(total)}, request=request)
    db.commit()
    return {"period": data.period, "total": str(total), "posted": posted, "skipped": skipped}


@router.get("/assets/{asset_id}/postings")
def posting_history(asset_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Every ledger entry this asset has produced (acquisition, depreciation, disposal) with its reversal, oldest first."""
    cid = db.scalar(select(Company.id).limit(1))
    if db.get(Asset, asset_id) is None:
        raise HTTPException(404, "الأصل مش موجود")
    kinds = {ACQ: "acquisition", DEP: "depreciation", DISP: "disposal"}
    out = []
    for e in db.scalars(select(JournalEntry).where(JournalEntry.company_id == cid, JournalEntry.source_id == asset_id,
                                                   JournalEntry.source_type.in_(tuple(kinds))).order_by(JournalEntry.id)):
        rev = db.scalar(select(JournalEntry).where(JournalEntry.reversal_of_id == e.id))
        amt = db.scalar(select(func.coalesce(func.sum(JournalLine.debit), 0)).where(JournalLine.entry_id == e.id))
        out.append({"kind": kinds[e.source_type], "period": e.source_key.split("#")[0] or None, "number": e.number,
                    "entry_date": e.entry_date, "amount": str(money(amt)), "reversed": rev is not None,
                    "reversal_number": rev.number if rev else None, "reversal_date": rev.entry_date if rev else None})
    return out


@router.post("/assets/{asset_id}/postings/reverse")
def reverse_posting(asset_id: int, kind: Literal["acquisition", "depreciation", "disposal"], period: str | None = None,
                    request: Request = None, db: Session = Depends(get_db), user: User = Depends(POST)):
    cid = db.scalar(select(Company.id).limit(1))
    a = _asset(db, asset_id)
    if kind == "depreciation":
        if not period or len(period) != 7:
            raise HTTPException(422, "الفترة مطلوبة بصيغة سنة-شهر (مثال 2026-12)")
        e = _live_dep(db, cid, a.id, period)
        if e is None and _dep_entries(db, cid, a.id, period):
            e = _dep_entries(db, cid, a.id, period)[-1]          # already reversed: stays idempotent (created=false)
        d0 = _entry(db, cid, DISP, a.id)
        if d0 is not None and not _reversed(db, d0):
            raise HTTPException(409, "الأصل متباع/مستبعد — ارجع الاستبعاد الأول")
    elif kind == "disposal":
        e = _entry(db, cid, DISP, a.id)
    else:
        e = _entry(db, cid, ACQ, a.id)
        if e is not None and (_entry(db, cid, DISP, a.id) is not None and not _reversed(db, _entry(db, cid, DISP, a.id))):
            raise HTTPException(409, "الأصل متباع/مستبعد — ارجع الاستبعاد الأول")
        if e is not None and any(True for x in db.scalars(select(JournalEntry).where(
                JournalEntry.company_id == cid, JournalEntry.source_type == DEP,
                JournalEntry.source_id == a.id)).all() if not _reversed(db, x)):
            raise HTTPException(409, "الأصل عليه إهلاك مترحّل — اعكس قيود الإهلاك الأول وبعدين استبعد الأصل")
    if e is None:
        raise HTTPException(404, "الترحيل ده مش موجود")
    rev, created = reverse_entry(db, e, entry_date=date.today(), user_id=user.id)
    if kind == "disposal" and created:
        a.status, a.disposed_at, a.disposal_proceeds = "active", None, None
    log_audit(db, user=user, action="reverse", entity=f"asset_{kind}", entity_id=a.id,
              after={"entry": e.number, "reversal": rev.number}, request=request)
    db.commit()
    return {"reversal": rev.number, "created": created}


# ---- disposal with ledger accounting ------------------------------------------------------------
class DisposalIn(BaseModel):
    disposed_at: date
    proceeds: Decimal = Field(ge=0, le=999999999.99)            # explicit, even when it is 0
    proceeds_account: str | None = None                          # cash-like account code, required when proceeds > 0
    preview_hash: str | None = None


def _ledger_accumulated(db, cid, asset_id: int) -> Decimal:
    """Accumulated depreciation actually POSTED for this asset (opening + monthly entries, net of reversals)."""
    base = select(JournalEntry.id).where(JournalEntry.company_id == cid, JournalEntry.source_id == asset_id,
                                         JournalEntry.source_type.in_((ACQ, DEP)))
    ids = list(db.scalars(base))
    if not ids:
        return Decimal(0)
    ids += list(db.scalars(select(JournalEntry.id).where(JournalEntry.reversal_of_id.in_(ids))))
    acc = account_id(db, cid, "1590")
    row = db.execute(select(func.coalesce(func.sum(JournalLine.credit), 0), func.coalesce(func.sum(JournalLine.debit), 0))
                     .where(JournalLine.entry_id.in_(ids), JournalLine.account_id == acc)).one()
    return money(row[0]) - money(row[1])


def _disp_plan(db, cid, a: Asset, d: DisposalIn):
    acq = _entry(db, cid, ACQ, a.id)
    if acq is None or _reversed(db, acq):
        raise HTTPException(409, "الأصل ده ملوش قيد استحواذ — استخدم الاستبعاد العادي")
    if a.status == "disposed":
        raise HTTPException(409, "الأصل ده مستبعد بالفعل")
    if d.disposed_at < a.purchase_date or d.disposed_at < acq.entry_date:
        raise HTTPException(422, "تاريخ الاستبعاد قبل تاريخ الشراء/الاستحواذ — اختار تاريخ بعده")
    key = d.disposed_at.strftime("%Y-%m")
    later = [e for e in db.scalars(select(JournalEntry).where(
        JournalEntry.company_id == cid, JournalEntry.source_type == DEP, JournalEntry.source_id == a.id))
        if (e.source_key > key or e.entry_date > d.disposed_at) and not _reversed(db, e)]
    if later:
        raise HTTPException(409, f"فيه إهلاك مترحّل بتاريخ {later[0].entry_date} (فترة {later[0].source_key.split('#')[0]}) بعد تاريخ الاستبعاد — اعكسه الأول")
    proceeds = money(d.proceeds)
    if proceeds > 0:
        acc = db.scalar(select(Account).where(Account.company_id == cid, Account.code == (d.proceeds_account or "")))
        if acc is None or not acc.is_cash_like:
            raise HTTPException(422, "مبلغ البيع محتاج حساب خزينة/بنك تختاره")
    elif d.proceeds_account:
        raise HTTPException(422, "مفيش مبلغ بيع متسجل — فمفيش حساب تحصيل يتحدد")
    company = db.get(Company, cid)
    seed_ledger(db, company)
    cost, acc_dep = money(a.cost), _ledger_accumulated(db, cid, a.id)
    gain_loss = proceeds - (cost - acc_dep)                      # > 0 gain, < 0 loss
    lines = [Line("1500", credit=cost, memo=a.code), Line("1590", debit=acc_dep, memo=a.code)]
    if proceeds > 0:
        lines.append(Line(d.proceeds_account, debit=proceeds, memo=a.code))
    if gain_loss < 0:
        lines.append(Line("6300", debit=-gain_loss, memo=a.code))
    elif gain_loss > 0:
        lines.append(Line("4200", credit=gain_loss, memo=a.code))
    return [l for l in lines if l.debit > 0 or l.credit > 0], cost, acc_dep, gain_loss


def _disp_hash(a: Asset, d: DisposalIn, lines) -> str:
    return _hash({"asset": a.id, "cost": a.cost, "date": d.disposed_at, "proceeds": d.proceeds,
                  "acct": d.proceeds_account, "lines": [[l.account, money(l.debit), money(l.credit)] for l in lines]})


@router.post("/assets/{asset_id}/disposal/preview")
def disposal_preview(asset_id: int, data: DisposalIn, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = db.scalar(select(Company.id).limit(1))
    a = db.get(Asset, asset_id)
    if a is None:
        raise HTTPException(404, "الأصل مش موجود")
    lines, cost, acc, gl = _disp_plan(db, cid, a, data)
    return {"asset": a.code, "cost": str(cost), "posted_accumulated_depreciation": str(acc),
            "book_value_in_ledger": str(cost - acc), "gain_loss": str(gl),
            "lines": _view(db, cid, lines), "preview_hash": _disp_hash(a, data, lines),
            "note": "Based on depreciation actually posted to the ledger. Unposted months are not depreciated."}


@router.post("/assets/{asset_id}/disposal/post", status_code=201)
def disposal_post(asset_id: int, data: DisposalIn, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(POST)):
    cid = db.scalar(select(Company.id).limit(1))
    a = _asset(db, asset_id)
    lines, cost, acc, gl = _disp_plan(db, cid, a, data)
    if data.preview_hash != _disp_hash(a, data, lines):
        raise HTTPException(409, "لازم تعمل معاينة الأول (أو الأرقام اتغيرت بعد المعاينة) — اعمل معاينة وبعدين رحّل")
    entry, _ = post_entry(db, company_id=cid, entry_date=data.disposed_at, lines=lines, source_type=DISP,
                          source_id=a.id, user_id=user.id, memo=f"استبعاد أصل {a.code}")
    a.status, a.disposed_at, a.disposal_proceeds = "disposed", data.disposed_at, money(data.proceeds)
    log_audit(db, user=user, action="post", entity="asset_disposal", entity_id=a.id,
              after={"entry": entry.number, "gain_loss": str(gl)}, request=request)
    db.commit()
    return {"entry_id": entry.id, "number": entry.number, "gain_loss": str(gl)}
