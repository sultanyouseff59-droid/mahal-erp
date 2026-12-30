"""Shift close: the money a cashier is answerable for, from opening float to treasury transfer.

Everything here goes through the existing posting engine (`post_entry`): one entry per payment
method, keyed (shift_close, shift.id, method code), so a double submit or a retry finds the entry it
already made and never posts twice. The shift row, its counts, the journal entries and the audit row
all commit together in the caller's transaction.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import business_date
from app.models import (JournalEntry, PaymentMethod, SalesInvoice, SalesPayment, SalesReturn, User)
from app.models.profiles import TenantSetting
from app.models.shift import Shift, ShiftCount, ShiftMovement, ShiftSetting
from app.services.audit import log_audit, snapshot
from app.services.ledger import Line, money, post_entry

FEATURE = "shift_close"
DRAWER = "1005"      # نقدية الكاشير (عهدة)
TREASURY = "1000"    # الخزينة الرئيسية
SHORTAGE = "6900"    # عجز نقدية
OVERAGE = "4400"     # زيادة نقدية
ZERO = Decimal(0)


# ------------------------------------------------------------------ إعدادات
def feature_on(db: Session, company_id: int) -> bool:
    row = db.scalar(select(TenantSetting).where(TenantSetting.company_id == company_id,
                                                TenantSetting.scope == "feature",
                                                TenantSetting.key == FEATURE))
    return bool(row and str(row.value or "").strip().lower() in ("1", "true", "on", "yes"))


def require_feature(db: Session, company_id: int) -> None:
    if not feature_on(db, company_id):
        raise HTTPException(409, "إقفال الوردية غير مفعّل لنشاط المحل ده — فعّله من الإعدادات الأول")


def settings(db: Session, company_id: int) -> ShiftSetting:
    row = db.scalar(select(ShiftSetting).where(ShiftSetting.company_id == company_id))
    if row is None:
        row = ShiftSetting(company_id=company_id, reason_required_above=Decimal(50),
                           approve_above=Decimal(500), next_float_default=ZERO)
        db.add(row)
        db.flush()
    return row


# ------------------------------------------------------------------ فتح وإغلاق
def open_shift(db: Session, *, user: User, company_id: int, branch_id: int | None = None,
               register_key: str = "", opening_cash: Decimal = ZERO, note: str | None = None,
               request=None) -> Shift:
    require_feature(db, company_id)
    opening_cash = money(opening_cash or ZERO)
    if opening_cash < 0:
        raise HTTPException(422, "عهدة البداية مش ينفع تكون بالسالب")
    already = db.scalar(select(Shift).where(Shift.company_id == company_id, Shift.cashier_id == user.id,
                                            Shift.register_key == (register_key or ""),
                                            Shift.status == "open"))
    if already is not None:
        raise HTTPException(409, f"فيه وردية مفتوحة بالفعل رقم {already.id} — اقفلها الأول")
    shift = Shift(company_id=company_id, branch_id=branch_id, register_key=register_key or "",
                  cashier_id=user.id, status="open", opened_at=datetime.now(timezone.utc),
                  opening_cash=opening_cash, note=note)
    db.add(shift)
    db.flush()
    if opening_cash > 0:
        # العهدة بتخرج من الخزينة للدرج: مش مصروف ومش إيراد
        post_entry(db, company_id=company_id, entry_date=business_date(),
                   lines=[Line(DRAWER, debit=opening_cash, cashier_id=user.id),
                          Line(TREASURY, credit=opening_cash)],
                   source_type="shift_open", source_id=shift.id, source_key="float",
                   memo=f"عهدة بداية وردية {shift.id}", user_id=user.id)
    log_audit(db, user=user, action="open", entity="shifts", entity_id=shift.id,
              after=snapshot(shift), request=request)
    return shift


def current_shift(db: Session, *, company_id: int, cashier_id: int, register_key: str = "") -> Shift | None:
    return db.scalar(select(Shift).where(Shift.company_id == company_id, Shift.cashier_id == cashier_id,
                                         Shift.register_key == (register_key or ""), Shift.status == "open"))


def drawer_account(db: Session, *, company_id: int, cashier_id: int) -> int | None:
    """حساب الدرج لو الوردية مفتوحة والعلم شغّال — غير كده البيع بيمشي على حسابه العادي زي النهاردة."""
    if not feature_on(db, company_id):
        return None
    if current_shift(db, company_id=company_id, cashier_id=cashier_id) is None:
        return None
    from app.services.ledger import account_id
    return account_id(db, company_id, DRAWER)


def expected(db: Session, shift: Shift) -> list[dict]:
    """المتوقع لكل طريقة دفع، محسوب من الحركات نفسها مش مُدخل باليد."""
    methods = db.scalars(select(PaymentMethod).where(PaymentMethod.company_id == shift.company_id,
                                                     PaymentMethod.is_active.is_(True))
                         .order_by(PaymentMethod.id)).all()
    paid = dict(db.execute(
        select(SalesPayment.method_id, func.coalesce(func.sum(SalesPayment.amount), 0))
        .join(SalesInvoice, SalesInvoice.id == SalesPayment.invoice_id)
        .where(SalesInvoice.shift_id == shift.id, SalesInvoice.status == "posted")
        .group_by(SalesPayment.method_id)).all())
    refunds = dict(db.execute(
        select(SalesReturn.method_id, func.coalesce(func.sum(SalesReturn.refund_total), 0))
        .where(SalesReturn.shift_id == shift.id, SalesReturn.method_id.is_not(None))
        .group_by(SalesReturn.method_id)).all())
    moves_in, moves_out = {}, {}
    for mv in db.scalars(select(ShiftMovement).where(ShiftMovement.shift_id == shift.id)).all():
        bucket = moves_in if mv.direction == "in" else moves_out
        bucket[mv.method_id] = bucket.get(mv.method_id, ZERO) + Decimal(mv.amount)
    n_inv = db.scalar(select(func.count()).select_from(SalesInvoice).where(
        SalesInvoice.shift_id == shift.id, SalesInvoice.status == "posted")) or 0
    out = []
    for m in methods:
        s = Decimal(paid.get(m.id, 0))
        r = Decimal(refunds.get(m.id, 0))
        mi, mo = moves_in.get(m.id, ZERO), moves_out.get(m.id, ZERO)
        opening = Decimal(shift.opening_cash) if m.code == "cash" else ZERO
        out.append({"method_id": m.id, "code": m.code, "name_ar": m.name_ar, "name_en": m.name_en,
                    "is_cash": m.code == "cash", "opening": str(opening), "sales": str(s),
                    "refunds": str(r), "in": str(mi), "out": str(mo),
                    "expected": str(opening + s - r + mi - mo)})
    return out, n_inv


def held_invoices(db: Session, shift: Shift) -> int:
    return db.scalar(select(func.count()).select_from(SalesInvoice).where(
        SalesInvoice.company_id == shift.company_id, SalesInvoice.created_by_id == shift.cashier_id,
        SalesInvoice.status == "held")) or 0


def close_shift(db: Session, *, shift: Shift, counts: list[dict], user: User, note: str | None = None,
                float_next: Decimal | None = None, approved_by: User | None = None, request=None) -> dict:
    from app.services.access import has_permission

    if shift.status != "open":
        raise HTTPException(409, "الوردية دي مقفولة بالفعل — التعديل بعد الإقفال بيكون بقيد تسوية جديد")
    held = held_invoices(db, shift)
    if held:
        raise HTTPException(409, f"فيه {held} فاتورة معلّقة لسه — خلّصها أو الغيها قبل الإقفال")

    lines, n_inv = expected(db, shift)
    by_method = {l["method_id"]: l for l in lines}
    seen = set()
    counted: dict[int, Decimal] = {}
    rows: list[ShiftCount] = []
    for c in counts:
        mid = int(c["method_id"])
        if mid in seen:
            raise HTTPException(400, "نفس طريقة الدفع متكررة في العدّ")
        if mid not in by_method:
            raise HTTPException(400, "طريقة دفع غير معروفة")
        seen.add(mid)
        amount = money(c.get("amount", c.get("counted", 0)) or 0)
        if amount < 0:
            raise HTTPException(422, "المبلغ المعدود مش ينفع يكون بالسالب")
        counted[mid] = amount
        for d in c.get("denominations") or []:
            qty = int(d.get("qty") or 0)
            den = money(d.get("denomination") or 0)
            if qty < 0 or den < 0:
                raise HTTPException(422, "فئة أو عدد بالسالب")
            rows.append(ShiftCount(shift_id=shift.id, method_id=mid, kind="cash", denomination=den,
                                   qty=qty, amount=money(den * qty)))
        rows.append(ShiftCount(shift_id=shift.id, method_id=mid, kind="total", amount=amount))
    for l in lines:
        if l["method_id"] not in counted:
            if Decimal(l["expected"]) != 0:
                raise HTTPException(400, f"لازم تعدّ {l['name_ar']} — المتوقع {l['expected']}")
            counted[l["method_id"]] = ZERO

    cfg = settings(db, shift.company_id)
    reason_limit = Decimal(cfg.reason_required_above)
    approve_limit = Decimal(cfg.approve_above)
    result, worst, need_reason, need_approval = [], ZERO, False, False
    for l in lines:
        exp = Decimal(l["expected"])
        got = counted[l["method_id"]]
        diff = money(got - exp)
        result.append({**l, "counted": str(got), "variance": str(diff)})
        if abs(diff) > worst:
            worst = abs(diff)
        if abs(diff) > reason_limit:
            need_reason = True
        if abs(diff) > approve_limit:
            need_approval = True
    if need_reason and not (note or "").strip():
        raise HTTPException(422, f"الفرق {worst} أكبر من {reason_limit} — لازم تكتب سبب")
    if need_approval:
        if approved_by is None:
            raise HTTPException(403, f"الفرق {worst} أكبر من {approve_limit} — محتاج موافقة مدير")
        if not has_permission(db, approved_by, "shift.approve_variance"):
            raise HTTPException(403, "اللي بيوافق لازم تكون عنده صلاحية اعتماد الفروق")

    cash_line = next((l for l in result if l["is_cash"]), None)
    counted_cash = Decimal(cash_line["counted"]) if cash_line else ZERO
    keep = money(float_next if float_next is not None else cfg.next_float_default)
    if keep < 0:
        raise HTTPException(422, "المتبقي كعهدة مش ينفع يكون بالسالب")
    if keep > counted_cash:
        raise HTTPException(422, f"المتبقي كعهدة ({keep}) أكبر من النقدي المعدود ({counted_cash})")
    handed = money(counted_cash - keep)

    # القيود: تحويل للخزينة + فرق لكل طريقة دفع، كله من نفس المحرك
    if handed > 0:
        post_entry(db, company_id=shift.company_id, entry_date=business_date(),
                   lines=[Line(TREASURY, debit=handed), Line(DRAWER, credit=handed, cashier_id=shift.cashier_id)],
                   source_type="shift_close", source_id=shift.id, source_key="transfer",
                   memo=f"توريد وردية {shift.id}", user_id=user.id)
    for l in result:
        diff = Decimal(l["variance"])
        if diff == 0:
            continue
        acct = DRAWER if l["is_cash"] else db.scalar(
            select(PaymentMethod.account_id).where(PaymentMethod.id == l["method_id"]))
        emp = shift.cashier_id if l["is_cash"] else None
        if diff < 0:      # عجز: الناقص مصروف عجز
            entry = [Line(SHORTAGE, debit=-diff), Line(acct, credit=-diff, cashier_id=emp)]
        else:             # زيادة: الزيادة إيراد
            entry = [Line(acct, debit=diff, cashier_id=emp), Line(OVERAGE, credit=diff)]
        post_entry(db, company_id=shift.company_id, entry_date=business_date(), lines=entry,
                   source_type="shift_close", source_id=shift.id, source_key=f"var:{l['code']}",
                   memo=f"فرق وردية {shift.id} — {l['name_ar']}", user_id=user.id)

    for r in rows:
        db.add(r)
    shift.status = "closed"
    shift.closed_at = datetime.now(timezone.utc)
    shift.expected_json = json.dumps(result, ensure_ascii=False)
    shift.counted_json = json.dumps({str(k): str(v) for k, v in counted.items()}, ensure_ascii=False)
    shift.variance_json = json.dumps({str(l["method_id"]): l["variance"] for l in result}, ensure_ascii=False)
    shift.handed_cash = handed
    shift.float_next = keep
    shift.closed_by_id = user.id
    shift.approved_by_id = approved_by.id if approved_by else None
    shift.posted_at = datetime.now(timezone.utc)
    if note:
        shift.note = note
    db.flush()
    log_audit(db, user=user, action="close", entity="shifts", entity_id=shift.id,
              before=None, after={"expected": shift.expected_json, "counted": shift.counted_json,
                                  "variance": shift.variance_json, "handed": str(handed),
                                  "float_next": str(keep), "approved_by": shift.approved_by_id},
              request=request)
    return {"shift_id": shift.id, "invoices": n_inv, "lines": result, "handed": str(handed),
            "float_next": str(keep), "worst_variance": str(worst), "status": shift.status}


def add_movement(db: Session, *, shift: Shift, direction: str, method_id: int, amount: Decimal,
                 reason: str, account_code: str | None = None, user: User, request=None) -> ShiftMovement:
    if shift.status != "open":
        raise HTTPException(409, "الوردية مقفولة — مفيش حركة على الدرج بعد الإقفال")
    if direction not in ("in", "out"):
        raise HTTPException(422, "اتجاه الحركة لازم يكون in أو out")
    amount = money(amount)
    if amount <= 0:
        raise HTTPException(422, "قيمة الحركة لازم تكون أكبر من صفر")
    if not (reason or "").strip():
        raise HTTPException(422, "لازم تكتب سبب الحركة")
    method = db.get(PaymentMethod, method_id)
    if method is None or method.company_id != shift.company_id:
        raise HTTPException(404, "طريقة دفع غير معروفة")
    mv = ShiftMovement(shift_id=shift.id, direction=direction, method_id=method_id, amount=amount,
                       reason=reason.strip()[:200], account_code=account_code, created_by_id=user.id)
    db.add(mv)
    db.flush()
    other = account_code or (DRAWER if method.code == "cash" else str(method.account_id))
    if method.code == "cash":
        lines = ([Line(DRAWER, debit=amount, cashier_id=shift.cashier_id), Line(other, credit=amount)]
                 if direction == "in" else
                 [Line(other, debit=amount), Line(DRAWER, credit=amount, cashier_id=shift.cashier_id)])
        entry, _ = post_entry(db, company_id=shift.company_id, entry_date=business_date(), lines=lines,
                              source_type="shift_movement", source_id=mv.id, source_key="move",
                              memo=f"حركة درج {shift.id}: {reason.strip()[:120]}", user_id=user.id)
        mv.journal_entry_id = entry.id
    db.flush()
    log_audit(db, user=user, action=direction, entity="shift_movements", entity_id=mv.id,
              after=snapshot(mv), request=request)
    return mv
