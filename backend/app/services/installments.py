# -*- coding: utf-8 -*-
"""خدمة التقسيط: إنشاء عقد من بيع عربية، توليد جدول الأقساط، تحصيل قسط، وتنبيه قبل الاستحقاق.

قواعد ثابتة:
- الفايدة بتتحدد لكل عقد (نسبة أو مبلغ) — مفيش قايمة ثابتة ومفيش رقم في الكود.
- الأصل (سعر البيع) والفايدة منفصلين: ربح العربية بيتحسب من التكلفة الحقيقية زي ما هو، والفايدة
  بتتسجل لوحدها عشان تبان في التقارير من غير ما تخلط بربح العربية.
- مفيش أي حذف: العقد والأقساط بيفضلوا، والتحصيل بيسجل مدفوع.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InstallmentContract, InstallmentLine

D = Decimal
CENT = D("0.01")


def _money(v) -> Decimal:
    return D(str(v or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def schedule(total: Decimal, months: int, start: date) -> list[tuple[int, date, Decimal]]:
    """جدول الأقساط: مبلغ متساوي، والقرش الزايد بيتحط في آخر قسط عشان المجموع يطابق بالظبط."""
    if months <= 0:
        raise HTTPException(400, "عدد الشهور لازم يكون أكبر من صفر")
    if months > 120:
        raise HTTPException(400, "عدد الشهور كبير أوي — أقصى حاجة 120 شهر")
    each = (total / months).quantize(CENT, rounding=ROUND_HALF_UP)
    rows = []
    acc = D("0")
    for i in range(1, months + 1):
        amount = each if i < months else (total - acc)
        acc += amount
        rows.append((i, _add_months(start, i), amount))
    return rows


def create_contract(db: Session, *, cash_price, down_payment, months, interest_kind, interest_value,
                    start_date: date | None = None, reminder_days: int = 3, invoice_no: str | None = None,
                    product_id: int | None = None, customer_id: int | None = None,
                    customer_name: str | None = None, car_name: str | None = None,
                    notes: str | None = None, user=None) -> InstallmentContract:
    cash = _money(cash_price)
    down = _money(down_payment)
    if cash <= 0:
        raise HTTPException(400, "سعر البيع لازم يكون أكبر من صفر")
    if down < 0 or down > cash:
        raise HTTPException(400, "المقدم لازم يكون بين صفر وسعر البيع")
    months = int(months or 0)
    kind = (interest_kind or "percent").strip()
    if kind not in ("percent", "amount"):
        raise HTTPException(400, "الفايدة تكون نسبة مئوية أو مبلغ ثابت")
    value = _money(interest_value)
    if value < 0:
        raise HTTPException(400, "الفايدة مش بالسالب")
    financed = cash - down
    interest = (financed * value / D("100")).quantize(CENT, rounding=ROUND_HALF_UP) if kind == "percent" else value
    total = financed + interest
    start = start_date or date.today()
    rows = schedule(total, months, start)

    company_id = db.scalar(select(InstallmentContract.company_id).limit(1))  # مش مستخدم، بس للتوثيق
    contract = InstallmentContract(
        company_id=None, invoice_no=invoice_no, product_id=product_id, customer_id=customer_id,
        customer_name=customer_name, car_name=car_name, cash_price=cash, down_payment=down, months=months,
        interest_kind=kind, interest_value=value, interest_amount=interest, financed=financed, total=total,
        start_date=start, reminder_days=max(0, min(30, int(reminder_days or 0))), status="open",
        notes=notes, created_by=getattr(user, "id", None))
    db.add(contract)
    db.flush()
    for seq, due, amount in rows:
        db.add(InstallmentLine(contract_id=contract.id, seq=seq, due_date=due, amount=amount,
                               paid_amount=D("0"), status="due"))
    db.flush()
    return contract


def refresh_status(db: Session, contract: InstallmentContract) -> InstallmentContract:
    """حالة العقد والأقساط: متأخر لو فات تاريخ الاستحقاق ولسه مش مدفوع."""
    today = date.today()
    all_paid = True
    for line in contract.lines:
        if line.paid_amount >= line.amount:
            line.status = "paid"
            if line.paid_at is None:
                line.paid_at = datetime.utcnow()
        else:
            all_paid = False
            line.status = "late" if line.due_date < today else "due"
    contract.status = "closed" if all_paid and contract.lines else "open"
    db.flush()
    return contract


def pay_line(db: Session, line: InstallmentLine, amount=None) -> InstallmentLine:
    pay = _money(amount if amount is not None else (line.amount - line.paid_amount))
    if pay <= 0:
        raise HTTPException(400, "المبلغ لازم يكون أكبر من صفر")
    line.paid_amount = _money(line.paid_amount + pay)
    if line.paid_amount > line.amount:
        line.paid_amount = line.amount
    if line.paid_amount >= line.amount:
        line.paid_at = datetime.utcnow()
        line.status = "paid"
    db.flush()
    refresh_status(db, line.contract)
    return line


def contract_out(contract: InstallmentContract) -> dict:
    today = date.today()
    return {
        "id": contract.id, "invoice_no": contract.invoice_no, "car_name": contract.car_name,
        "customer_name": contract.customer_name, "product_id": contract.product_id,
        "cash_price": float(contract.cash_price), "down_payment": float(contract.down_payment),
        "financed": float(contract.financed), "months": contract.months,
        "interest_kind": contract.interest_kind, "interest_value": float(contract.interest_value),
        "interest_amount": float(contract.interest_amount), "total": float(contract.total),
        "start_date": contract.start_date.isoformat(), "reminder_days": contract.reminder_days,
        "status": contract.status, "notes": contract.notes,
        "paid_total": float(sum((l.paid_amount for l in contract.lines), D("0"))),
        "remaining": float(sum((l.amount - l.paid_amount for l in contract.lines), D("0"))),
        "late_count": sum(1 for l in contract.lines if l.status == "late"),
        "lines": [{"id": l.id, "seq": l.seq, "due_date": l.due_date.isoformat(),
                   "amount": float(l.amount), "paid_amount": float(l.paid_amount),
                   "status": l.status, "late": l.due_date < today and l.paid_amount < l.amount,
                   "paid_at": l.paid_at.isoformat() if l.paid_at else None} for l in contract.lines],
    }


def due_soon(db: Session, days: int | None = None) -> list[dict]:
    """الأقساط المستحقة قريب (افتراضيًا 3 أيام قبل الاستحقاق، أو حسب العقد)."""
    today = date.today()
    out = []
    rows = db.scalars(select(InstallmentLine).where(InstallmentLine.paid_amount < InstallmentLine.amount)).all()
    for line in rows:
        c = line.contract
        window = days if days is not None else (c.reminder_days if c else 3)
        if line.due_date <= today + timedelta(days=max(0, int(window))):
            out.append({"line_id": line.id, "contract_id": line.contract_id, "seq": line.seq,
                        "due_date": line.due_date.isoformat(), "amount": float(line.amount),
                        "remaining": float(line.amount - line.paid_amount),
                        "customer_name": c.customer_name if c else None,
                        "car_name": c.car_name if c else None,
                        "late": line.due_date < today})
    return sorted(out, key=lambda r: r["due_date"])
