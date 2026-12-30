"""مسودات القيود اليدوية.

المسودة بتتحفظ في جدول مستقل ومابتلمسش اليومية ولا أي رصيد — اليومية والأرصدة بتقرا القيود
المرحّلة بس. الاعتماد هو اللي بينقل المسودة لقيد حقيقي، والاعتماد صلاحية تانية غير الإنشاء.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Company, FiscalPeriod, JournalDraft, JournalEntry, User
from app.services.audit import log_audit
from app.services.ledger import Line, money, post_entry

router = APIRouter(prefix="/accounting/drafts", tags=["journal-drafts"])
CREATE = require_permission("accounting.create", unrestricted=True)
APPROVE = require_permission("accounting.post", unrestricted=True)
VIEW = require_permission("accounting.view", unrestricted=True)

STATUS_AR = {"pending": "بانتظار الاعتماد", "approved": "معتمد", "rejected": "مرفوض"}


def _cid(db: Session) -> int:
    cid = db.scalar(select(Company.id).limit(1))
    if cid is None:
        raise HTTPException(400, "مفيش شركة مسجلة")
    return cid


class DraftLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: str
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    memo: str | None = Field(default=None, max_length=300)


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry_date: date
    memo: str = Field(min_length=2, max_length=500)
    lines: list[DraftLine] = Field(min_length=2, max_length=200)


def _check_balance(lines: list[DraftLine]) -> None:
    d = sum((Decimal(str(l.debit or 0)) for l in lines), Decimal(0))
    c = sum((Decimal(str(l.credit or 0)) for l in lines), Decimal(0))
    if d != c:
        raise HTTPException(422, f"القيد غير متوازن: مدين {d} ودائن {c}")
    if d <= 0:
        raise HTTPException(422, "القيد لازم يكون فيه مبلغ")


def _closed_period(db: Session, cid: int, day: date) -> bool:
    """الفترة المحاسبية المقفولة بترفض أي مسودة أو ترحيل جوّاها."""
    from app.services.periods import period_for
    p = period_for(db, cid, day)
    return bool(p is not None and p.status == "closed")


def _view(d: JournalDraft) -> dict:
    try:
        lines = json.loads(d.lines or "[]")
    except Exception:
        lines = []
    return {"id": d.id, "date": d.entry_date.isoformat(), "memo": d.memo, "lines": lines,
            "status": d.status, "status_ar": STATUS_AR.get(d.status, d.status),
            "total": float(sum(Decimal(str(l.get("debit") or 0)) for l in lines)),
            "created_by": d.created_by_name, "created_at": d.created_at.isoformat() if d.created_at else None,
            "approved_by": d.approved_by_name, "approved_at": d.approved_at.isoformat() if d.approved_at else None,
            "entry_id": d.entry_id, "entry_number": d.entry_number, "note": d.note}


@router.get("")
def list_drafts(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = select(JournalDraft).order_by(JournalDraft.id.desc()).limit(200)
    if status:
        stmt = stmt.where(JournalDraft.status == status)
    rows = db.scalars(stmt).all()
    return {"drafts": [_view(d) for d in rows],
            "counts": {k: db.scalar(select(func.count(JournalDraft.id)).where(JournalDraft.status == k)) or 0
                       for k in STATUS_AR}}


@router.post("", status_code=201)
def create_draft(data: DraftIn, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    cid = _cid(db)
    _check_balance(data.lines)
    if _closed_period(db, cid, data.entry_date):
        raise HTTPException(400, "الفترة دي مقفولة — مفيش مسودة قيد فيها")
    row = JournalDraft(company_id=cid, entry_date=data.entry_date, memo=data.memo,
                       lines=json.dumps([{"account": l.account, "debit": str(l.debit or 0),
                                          "credit": str(l.credit or 0), "memo": l.memo} for l in data.lines],
                                        ensure_ascii=False),
                       status="pending", created_by_id=user.id, created_by_name=user.username)
    db.add(row)
    db.flush()
    log_audit(db, user=user, action="journal.draft", entity="journal_drafts", entity_id=str(row.id),
              after={"memo": data.memo, "date": data.entry_date.isoformat()})
    db.commit()
    return _view(row)


@router.post("/{draft_id}/approve")
def approve_draft(draft_id: int, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(APPROVE)):
    """الاعتماد هو اللي بيعمل القيد الحقيقي — والصلاحية دي مختلفة عن صلاحية الإنشاء."""
    d = db.get(JournalDraft, draft_id)
    if d is None:
        raise HTTPException(404, "المسودة مش موجودة")
    if d.status != "pending":
        raise HTTPException(409, "المسودة دي اتقرر فيها قبل كده")
    if d.created_by_id == user.id and not user.is_superuser:
        raise HTTPException(403, "مينفعش تعتمد مسودة أنت اللي كتبتها — الاعتماد لشخص تاني")
    if _closed_period(db, d.company_id, d.entry_date):
        raise HTTPException(400, "الفترة دي مقفولة — مينفعش ترحّل فيها")
    lines = [Line(account=l["account"], debit=money(Decimal(str(l.get("debit") or 0))),
                  credit=money(Decimal(str(l.get("credit") or 0))), memo=l.get("memo"))
             for l in json.loads(d.lines or "[]")]
    entry, created = post_entry(db, company_id=d.company_id, entry_date=d.entry_date, lines=lines,
                                source_type="manual", source_id=0, source_key=f"draft-{d.id}",
                                memo=d.memo, user_id=user.id)
    if not created:
        raise HTTPException(409, "القيد ده اترحّل قبل كده")
    d.status = "approved"
    d.approved_by_name, d.approved_at = user.username, datetime.utcnow()
    d.entry_id, d.entry_number = entry.id, entry.number
    # سوبر يوزر بيعتمد مسودته (محل بيوزر واحد): مسموح، لكن لازم يبان في التدقيق
    self_approved = d.created_by_id == user.id
    if self_approved:
        d.note = "اعتمد بواسطة نفس المنشئ"
    log_audit(db, user=user, action="journal.approve", entity="journal_drafts", entity_id=str(d.id),
              after={"entry": entry.number, "self_approved": self_approved,
                     **({"note": "اعتمد بواسطة نفس المنشئ"} if self_approved else {})}, request=request)
    db.commit()
    return {**_view(d), "entry": {"id": entry.id, "number": entry.number}}


@router.post("/{draft_id}/reject")
def reject_draft(draft_id: int, db: Session = Depends(get_db), user: User = Depends(APPROVE)):
    d = db.get(JournalDraft, draft_id)
    if d is None:
        raise HTTPException(404, "المسودة مش موجودة")
    if d.status != "pending":
        raise HTTPException(409, "المسودة دي اتقرر فيها قبل كده")
    d.status = "rejected"
    d.approved_by_name, d.approved_at = user.username, datetime.utcnow()
    log_audit(db, user=user, action="journal.reject", entity="journal_drafts", entity_id=str(d.id))
    db.commit()
    return _view(d)
