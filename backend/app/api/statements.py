"""Ledger-based financial statements. These read POSTED journal entries only; documents that
predate the ledger are listed by /accounting/unposted and are NOT in these numbers.
The older /accounting/pnl is operational (it reads every invoice) and can differ until
the unposted history is dealt with, so each response says what it covers."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import Account, Brand, Company, Customer, JournalEntry, JournalLine, Supplier, User
from app.services.ledger import money, trial_balance

router = APIRouter(tags=["statements"])
FS_VIEW = require_permission("financial_statements.view", unrestricted=True)
ZERO = Decimal(0)
BASIS = "posted_ledger_entries_only"


def _cid(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))


def _period_rows(db, cid, start, end, brand_id=None):
    q = (select(Account.code, Account.name_ar, Account.name_en, Account.type, JournalLine.brand_id,
                func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
         .join(JournalLine, JournalLine.account_id == Account.id)
         .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
         .where(Account.company_id == cid, Account.type.in_(("revenue", "expense"))))
    if start:
        q = q.where(JournalEntry.entry_date >= start)
    if end:
        q = q.where(JournalEntry.entry_date <= end)
    if brand_id is not None:
        q = q.where(JournalLine.brand_id == brand_id)
    return db.execute(q.group_by(Account.code, Account.name_ar, Account.name_en, Account.type,
                                 JournalLine.brand_id).order_by(Account.code)).all()


@router.get("/accounting/income-statement")
def income_statement(date_from: date | None = None, date_to: date | None = None, brand_id: int | None = None,
                     db: Session = Depends(get_db), user: User = Depends(FS_VIEW)):
    cid = _cid(db)
    rows = _period_rows(db, cid, date_from, date_to, brand_id)
    brands = {b.id: b.name for b in db.scalars(select(Brand).where(Brand.company_id == cid))}
    lines: dict[str, dict] = {}
    by_brand: dict[int | None, dict] = {}
    for code, ar, en, typ, bid, d, c in rows:
        amt = money(c - d) if typ == "revenue" else money(d - c)
        L = lines.setdefault(code, {"code": code, "name_ar": ar, "name_en": en, "type": typ, "amount": ZERO})
        L["amount"] += amt
        B = by_brand.setdefault(bid, {"brand_id": bid, "brand": brands.get(bid), "revenue": ZERO, "cogs": ZERO,
                                      "other_expenses": ZERO})
        if typ == "revenue":
            B["revenue"] += amt
        elif code == "5000":
            B["cogs"] += amt
        else:
            B["other_expenses"] += amt
    # المبيعات = إيراد البيع والخدمات (4000 وما شابه) ناقص المرتجعات (4100).
    # 4400 (زيادة نقدية) و4950 (إيراد استرجاع عربيات) إيرادات أخرى — مش مبيعات، وبتتعرض في سطر
    # لوحدها عشان سطر المبيعات يطابق لوحة التحكم بالجنيه.
    OTHER_INCOME = {"4400", "4950"}
    OTHER_EXPENSE = {"6900"}     # عجز نقدية = مصاريف أخرى، مش مخصوم من المبيعات
    revenue = sum((l["amount"] for l in lines.values()
                   if l["type"] == "revenue" and l["code"] not in OTHER_INCOME), ZERO)
    other_income = sum((l["amount"] for l in lines.values()
                        if l["type"] == "revenue" and l["code"] in OTHER_INCOME), ZERO)
    cogs = lines.get("5000", {"amount": ZERO})["amount"]
    expenses = sum((l["amount"] for l in lines.values()
                    if l["type"] == "expense" and l["code"] not in ({"5000"} | OTHER_EXPENSE)), ZERO)
    other_expenses = sum((l["amount"] for l in lines.values()
                          if l["code"] in OTHER_EXPENSE), ZERO)
    for B in by_brand.values():
        B["gross_profit"] = B["revenue"] - B["cogs"]
        B["margin_pct"] = (B["gross_profit"] / B["revenue"] * 100).quantize(Decimal("0.1")) if B["revenue"] else None
    return {"basis": BASIS, "date_from": date_from, "date_to": date_to, "brand_id": brand_id,
            "lines": list(lines.values()), "revenue": revenue, "sales": revenue, "cogs": cogs,
            "gross_profit": revenue - cogs, "operating_expenses": expenses,
            "other_income": other_income, "other_expenses": other_expenses,
            "net_profit": revenue - cogs - expenses + other_income - other_expenses,
            # expenses that carry no brand are listed under brand_id null, never spread by guess
            "by_brand": sorted(by_brand.values(), key=lambda b: (b["brand_id"] is None, b["brand_id"] or 0))}


@router.get("/accounting/balance-sheet")
def balance_sheet(as_of: date | None = None, db: Session = Depends(get_db), user: User = Depends(FS_VIEW)):
    cid = _cid(db)
    rows = trial_balance(db, cid, as_of)
    section = {"asset": [], "liability": [], "equity": []}
    earnings = ZERO
    for r in rows:
        if r["type"] in section:
            section[r["type"]].append({k: r[k] for k in ("code", "name_ar", "name_en", "balance")})
        elif r["type"] == "revenue":
            earnings += r["balance"]
        else:
            earnings -= r["balance"]
    tot = {k: sum((x["balance"] for x in v), ZERO) for k, v in section.items()}
    equity_total = tot["equity"] + earnings
    return {"basis": BASIS, "as_of": as_of, "assets": section["asset"], "liabilities": section["liability"],
            "equity": section["equity"], "current_period_earnings": earnings,
            "total_assets": tot["asset"], "total_liabilities": tot["liability"], "total_equity": equity_total,
            "balanced": tot["asset"] == tot["liability"] + equity_total}


BUCKETS = (("0-30", 30), ("31-60", 60), ("61-90", 90), ("90+", None))


def _bucket(days: int) -> str:
    for name, hi in BUCKETS:
        if hi is None or days <= hi:
            return name


def _aging(db, cid, account_code: str, party_col, Party, side: str, as_of: date):
    """Open balance per party by age. Settlements consume the OLDEST open items first."""
    opening, settle = (JournalLine.debit, JournalLine.credit) if side == "debit" else (JournalLine.credit, JournalLine.debit)
    acct = db.scalar(select(Account.id).where(Account.company_id == cid, Account.code == account_code))
    rows = db.execute(select(party_col, JournalEntry.entry_date, opening, settle, JournalEntry.id)
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .where(JournalLine.account_id == acct, party_col.is_not(None), JournalEntry.entry_date <= as_of)
                      .order_by(JournalEntry.entry_date, JournalEntry.id, JournalLine.id)).all()
    per: dict[int, dict] = {}
    for pid, d, o, s, _ in rows:
        P = per.setdefault(pid, {"items": [], "credit": ZERO})
        if o:
            P["items"].append([d, o])
        P["credit"] += s
    names = {p.id: p.name for p in db.scalars(select(Party).where(Party.company_id == cid))}
    out = []
    for pid, P in per.items():
        rest = P["credit"]
        buckets = {n: ZERO for n, _ in BUCKETS}
        for d, amt in P["items"]:
            used = min(rest, amt)
            rest -= used
            if amt - used:
                buckets[_bucket((as_of - d).days)] += amt - used
        total = sum(buckets.values(), ZERO)
        if total or rest:
            out.append({"party_id": pid, "name": names.get(pid), **buckets, "total": total - rest,
                        "unapplied_credit": rest})
    return sorted(out, key=lambda r: r["name"] or "")


@router.get("/accounting/receivables-aging")
def receivables_aging(as_of: date | None = None, db: Session = Depends(get_db), user: User = Depends(FS_VIEW)):
    as_of = as_of or date.today()
    rows = _aging(db, _cid(db), "1200", JournalLine.customer_id, Customer, "debit", as_of)
    return {"basis": BASIS, "as_of": as_of, "rows": rows, "total": sum((r["total"] for r in rows), ZERO)}


@router.get("/accounting/payables-aging")
def payables_aging(as_of: date | None = None, db: Session = Depends(get_db), user: User = Depends(FS_VIEW)):
    as_of = as_of or date.today()
    rows = _aging(db, _cid(db), "2000", JournalLine.supplier_id, Supplier, "credit", as_of)
    return {"basis": BASIS, "as_of": as_of, "rows": rows, "total": sum((r["total"] for r in rows), ZERO)}


@router.get("/accounting/profit-by-month")
def profit_by_month(db: Session = Depends(get_db), user: User = Depends(FS_VIEW)):
    """Revenue, cost of sales, other expenses and net by calendar month, from posted entries only."""
    cid = _cid(db)
    month = (func.strftime("%Y-%m", JournalEntry.entry_date) if db.bind.dialect.name == "sqlite"
             else func.to_char(JournalEntry.entry_date, "YYYY-MM"))
    rows = db.execute(select(month, Account.code, Account.type,
                             func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                      .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
                      .join(Account, Account.id == JournalLine.account_id)
                      .where(Account.company_id == cid, Account.type.in_(("revenue", "expense")))
                      .group_by(month, Account.code, Account.type).order_by(month)).all()
    out: dict[str, dict] = {}
    for m, code, typ, d, c in rows:
        r = out.setdefault(m, {"month": m, "revenue": ZERO, "cogs": ZERO, "other_expenses": ZERO})
        if typ == "revenue":
            r["revenue"] += money(c - d)
        elif code == "5000":
            r["cogs"] += money(d - c)
        else:
            r["other_expenses"] += money(d - c)
    for r in out.values():
        r["net"] = r["revenue"] - r["cogs"] - r["other_expenses"]
    return {"basis": BASIS, "rows": list(out.values())}

# ------------------------------------------------------------------ كشف حساب تفصيلي للعميل والمورد
PARTY_TYPES = {
    "sales_invoice": "فاتورة بيع", "purchase_invoice": "فاتورة شراء", "customer_receipt": "سند قبض",
    "supplier_payment": "سند صرف", "sales_return": "مرتجع بيع", "purchase_return": "مرتجع شراء",
    "manual": "قيد يدوي", "reversal": "قيد عكسي", "cheque": "شيك", "expense": "مصروف",
    "payroll_entry": "مرتبات", "advance": "سلفة", "car_sale": "بيع عربية", "car_purchase": "شراء عربية",
    "car_installment_interest": "فوايد تقسيط", "car_expense": "مصروف عربية", "trade_in": "استبدال",
    "opening_balance": "رصيد افتتاحي", "asset": "أصل ثابت",
}


@router.get("/statements/party/{kind}/{pid}")
def party_statement(kind: str, pid: int, date_from: date | None = None, date_to: date | None = None,
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """كشف حساب تفصيلي للعميل أو المورد: كل عملية في سطر بقيمتها الكاملة، والرصيد بعد كل حركة.

    الكشف بيتقرا من المستندات نفسها (فواتير + مدفوعات + سندات + قيود يدوية)، مش من حساب الأستاذ
    لوحده: الكاش اللي بيتدفع مع الفاتورة مابينزلش على حساب العميل، فحساب الأستاذ لوحده بيوري
    الباقي بس — والكشف لازم يوري الفاتورة بقيمتها والدفعة بقيمتها.
    """
    from app.models import (Account, Customer, JournalEntry, JournalLine, PartyPayment, PaymentMethod, PurchaseInvoice,
                            PurchasePayment, SalesInvoice, SalesPayment, Supplier)
    from app.services.ledger import money
    if kind not in ("customer", "supplier"):
        raise HTTPException(422, "نوع الكشف لازم عميل أو مورد")
    party = db.get(Customer if kind == "customer" else Supplier, pid)
    if party is None:
        raise HTTPException(404, "الطرف مش موجود")
    events = []   # (date, sort_key, type_ar, memo, charge, pay)

    def _ts(dt, day):
        """مفتاح ترتيب زمني: وقت المستند لو موجود، وإلا بداية اليوم.

        الكشف كان بيرتّب بنوع الحركة (فاتورة قبل دفعة) فسند الصرف كان بيطلع قبل شراء العربية
        اللي قبله، وعمود الرصيد يبدأ بسالب. الترتيب بقى زمني حقيقي.
        """
        import datetime as _dt
        if isinstance(dt, _dt.datetime):
            return dt.timestamp()
        if isinstance(dt, _dt.date):
            return _dt.datetime.combine(dt, _dt.time.min).timestamp()
        if isinstance(day, _dt.date):
            return _dt.datetime.combine(day, _dt.time.min).timestamp()
        return 0.0

    if kind == "customer":
        inv_stmt = select(SalesInvoice).where(SalesInvoice.customer_id == pid, SalesInvoice.status == "posted")
        if date_from: inv_stmt = inv_stmt.where(SalesInvoice.created_at >= date_from)
        if date_to: inv_stmt = inv_stmt.where(SalesInvoice.created_at <= date_to)
        invoices = list(db.scalars(inv_stmt).all())
        _inv_pay_ts = {}
        for inv in invoices:
            day = inv.created_at.date() if inv.created_at else None
            events.append((day, (_ts(getattr(inv, "created_at", None), day), 0, inv.id), "فاتورة بيع", f"فاتورة بيع {inv.number}", money(inv.total), Decimal(0)))
            for pay in db.scalars(select(SalesPayment).where(SalesPayment.invoice_id == inv.id)).all():
                _pay_ts = _ts(getattr(pay, "created_at", None), day)
                _inv_pay_ts[inv.id] = max(_inv_pay_ts.get(inv.id, 0.0), _pay_ts)
                # العربون بيتسجل دفعة على 2200 — في الكشف بيتقال «عربون حجز» زي الفاتورة المطبوعة
                _m = db.get(PaymentMethod, pay.method_id) if getattr(pay, "method_id", None) else None
                _is_dep = (_m is not None and (getattr(_m, "code", "") or "") == "deposit")
                events.append((day, (_pay_ts, 1, pay.id),
                               "عربون حجز" if _is_dep else "دفعة على الفاتورة",
                               (f"عربون حجز {inv.number}" if _is_dep else f"دفعة على الفاتورة {inv.number}"),
                               Decimal(0), money(pay.amount)))
        # مرتجع البيع: بيقلّل اللي على العميل بقيمته، والنقدي اللي رجع له بيتسجل كدفعة سالبة
        from app.models import SalesReturn as _SR
        _inv_when = {i.id: i.created_at for i in invoices}
        for ret in db.scalars(select(_SR).where(_SR.invoice_id.in_([i.id for i in invoices]))).all():
            # مرتجع من غير created_at كان بياخد مفتاح ترتيب صفر فيطلع أول الكشف قبل الفواتير
            ret_when = getattr(ret, "created_at", None) or _inv_when.get(ret.invoice_id)
            day = ret_when.date() if hasattr(ret_when, "date") else ret_when
            # وقت المرتجع متسجل بالثانية (مقطوع الميكروثانية)، فممكن يطلع قبل الفاتورة اللي اتعمل
            # عليها في نفس الثانية — بناخد الأكبر عشان السطر ييجي بعد فاتورته ودفعتها.
            ret_ts = max(_ts(ret_when, day), _ts(_inv_when.get(ret.invoice_id), day),
                         _inv_pay_ts.get(ret.invoice_id, 0.0))
            cash_back = Decimal(str(getattr(ret, "cash_refunded", 0) or 0))
            events.append((day, (ret_ts, 3, ret.id), "مرتجع بيع", f"مرتجع {ret.number}",
                           -money(ret.refund_total), -money(cash_back)))
        # عربون الحجز بيتحصّل على ٢٢٠٠ (مش على حساب العميل)، فمن غير سطر هنا العميل اللي دفع
        # عربون وألغى ما كانش بيبان في ملفه خالص.
        from app.models import CarReservation as _CRSV0
        for rsv in db.scalars(select(_CRSV0).where(_CRSV0.customer_id == pid)).all():
            amt = Decimal(str(rsv.amount or 0))
            if amt <= 0:
                continue
            # حجز اتحوّل لبيع: العربون بقى دفعة على الفاتورة، فالسطر هنا بيبقى مكرر
            if (rsv.status or "") == "done":
                continue
            _when = getattr(rsv, "created_at", None)
            _day = _when.date() if hasattr(_when, "date") else None
            events.append((_day, (_ts(_when, _day), 2, 1000000 + rsv.id), "عربون حجز",
                           f"عربون حجز — {rsv.customer_name}", Decimal(0), money(amt)))

        # ردود الأموال اللي اتنفذت. من غيرها الكشف كان أنضف من الحقيقة:
        #   • رد على فاتورة مدفوعة = تخفيض قيمة الفاتورة (خصم) ورد الفلوس (دفعة سالبة) — الرصيد يفضل زي ما هو.
        #   • إلغاء حجز = العربون اتحصّل على ٢٢٠٠ مش على حساب العميل، فالسطر بيوري التلات أرقام من غير ما يغيّر الرصيد.
        from app.models import CarRefund as _CR, CarReservation as _CRSV
        _refunds = {}
        _inv_ids = [i.id for i in invoices]
        if _inv_ids:
            for rf in db.scalars(select(_CR).where(_CR.status == "paid", _CR.invoice_id.in_(_inv_ids))).all():
                _refunds[rf.id] = rf
        for rf in db.scalars(select(_CR).where(_CR.status == "paid", _CR.customer_id == pid)).all():
            _refunds[rf.id] = rf
        _res = {r.id: r for r in db.scalars(select(_CRSV).where(
            _CRSV.id.in_([x.reservation_id for x in _refunds.values() if x.reservation_id] or [0]))).all()}
        # حجز اتلغى من غير طلب رد أموال (زرار «إلغاء الحجز»): الفلوس رجعت كاش، فلازم سطر
        # يقفل العربون — من غيره الكشف كان بيفضل يقول «مدفوع» بعد ما الفلوس رجعت.
        _covered = {rf.reservation_id for rf in _refunds.values() if rf.reservation_id}
        for rsv in db.scalars(select(_CRSV0).where(_CRSV0.customer_id == pid,
                                                   _CRSV0.status == "released")).all():
            if rsv.id in _covered or Decimal(str(rsv.amount or 0)) <= 0:
                continue
            amt = Decimal(str(rsv.amount or 0))
            _when = getattr(rsv, "updated_at", None) or getattr(rsv, "created_at", None)
            _day = _when.date() if hasattr(_when, "date") else None
            events.append((_day, (_ts(_when, _day), 4, 2000000 + rsv.id), "إلغاء حجز",
                           f"إلغاء حجز — العربون {money(amt)} · المردود {money(amt)} · محتجز كرسوم إلغاء {money(Decimal(0))}",
                           money(amt), Decimal(0)))

        for rf in _refunds.values():
            day = (rf.paid_at.date() if rf.paid_at else (rf.created_at.date() if rf.created_at else None))
            if (rf.kind or "") == "reservation":
                rsv = _res.get(rf.reservation_id)
                dep = Decimal(str(rf.paid_on_invoice or (rsv.amount if rsv else 0) or 0))
                back = Decimal(str(rf.cash_amount or 0))
                fee = Decimal(str(getattr(rf, "forfeited_amount", 0) or 0))
                why = f" — السبب: {rf.reason}" if rf.reason else ""
                events.append((day, (_ts(getattr(rf, "paid_at", None) or getattr(rf, "created_at", None), day), 4, rf.id),
                               "إلغاء حجز", f"إلغاء حجز {rf.number}: العربون {money(dep)} · المردود {money(back)} · "
                               f"محتجز كرسوم إلغاء {money(fee)}{why}", money(dep), Decimal(0)))
            elif rf.invoice_id and (rf.kind or "") == "other" and not rf.return_number:
                amt = Decimal(str(rf.cash_amount or rf.amount or 0))
                why = f" — السبب: {rf.reason}" if rf.reason else ""
                events.append((day, (_ts(getattr(rf, "paid_at", None) or getattr(rf, "created_at", None), day), 4, rf.id),
                               "رد مبلغ", f"رد مبلغ {rf.number} على الفاتورة — تخفيض قيمة البيع{why}",
                               -money(amt), -money(amt)))
        # عقد التقسيط: كان مش بيظهر في كشف العميل خالص (الكشف بيقرا ١٢٠٠ والعقد بيفتح ١٢١٠).
        # بنعرضه بمستحقاته وأقساطه المدفوعة، والرصيد بيطلع = الباقي على العميل فعلاً.
        from app.models import CarInstallmentPlan as _CP, CarInstallmentPart as _CPT, Product as _Pr
        _key = (party.name or "").strip().lower()
        _plans = [pl for pl in db.scalars(select(_CP)).all()
                  if (pl.customer_name or "").strip().lower() == _key and (pl.total or 0) > 0]
        for pl in _plans:
            interest = Decimal(str(getattr(pl, "interest_amount", 0) or 0))
            total = Decimal(str(pl.total or 0))
            financed = Decimal(str(getattr(pl, "financed_total", 0) or 0))
            down = Decimal(str(pl.down_payment or 0))
            at_contract = money(total - financed)     # مقدم + عربون + استبدال
            _when = getattr(pl, "starts_on", None) or getattr(pl, "created_at", None)
            _day = _when.date() if hasattr(_when, "date") else _when
            _car = db.get(_Pr, pl.product_id)
            events.append((_day, (_ts(getattr(pl, "created_at", None), _day), 0, 900000 + pl.id), "عقد تقسيط",
                           f"عقد تقسيط — {(_car.name if _car is not None else pl.customer_name)}"
                           + (f" · {pl.months} قسط" if pl.months else ""),
                           money(total + interest), at_contract))
            for pt in db.scalars(select(_CPT).where(_CPT.plan_id == pl.id)).all():
                if pt.paid_on is None:
                    continue
                _pd = pt.paid_on
                events.append((_pd, (_ts(None, _pd), 1, 950000 + pt.id), "قسط مدفوع",
                               f"قسط مستحق {pt.due_on.isoformat() if pt.due_on else ''}".strip(),
                               Decimal(0), money(pt.amount)))

        rec_stmt = select(PartyPayment).where(PartyPayment.kind == "customer_receipt", PartyPayment.customer_id == pid)
        if date_from: rec_stmt = rec_stmt.where(PartyPayment.paid_on >= date_from)
        if date_to: rec_stmt = rec_stmt.where(PartyPayment.paid_on <= date_to)
        for rec in db.scalars(rec_stmt).all():
            events.append((rec.paid_on, (_ts(getattr(rec, "created_at", None), rec.paid_on), 2, rec.id), "سند قبض", rec.note or "سند قبض",
                           Decimal(0), money(rec.amount)))
        ctrl_code = "1200"
    else:
        inv_stmt = select(PurchaseInvoice).where(PurchaseInvoice.supplier_id == pid, PurchaseInvoice.status == "posted")
        if date_from: inv_stmt = inv_stmt.where(PurchaseInvoice.created_at >= date_from)
        if date_to: inv_stmt = inv_stmt.where(PurchaseInvoice.created_at <= date_to)
        invoices = list(db.scalars(inv_stmt).all())
        # مستند شراء العربية بقى موجود كفاتورة شراء، لكن فلوسه مترحّلة على قيد «شراء عربية» تحت.
        # لو عدّيناه هنا كمان يبقى الكشف بيحسب الشراء مرتين (600,000 بدل 300,000).
        from app.models import CarDetail, ProductVariant as _PV, PurchaseInvoiceLine as _PIL
        _car_inv = set(db.scalars(select(_PIL.invoice_id)
                                  .join(_PV, _PV.id == _PIL.variant_id)
                                  .join(CarDetail, CarDetail.product_id == _PV.product_id)
                                  .where(_PIL.invoice_id.in_([i.id for i in invoices] or [0]))))
        invoices = [i for i in invoices if i.id not in _car_inv]
        for inv in invoices:
            day = inv.created_at.date() if inv.created_at else None
            events.append((day, (_ts(getattr(inv, "created_at", None), day), 0, inv.id), "فاتورة شراء", f"فاتورة شراء {inv.number}", money(inv.total), Decimal(0)))
            for pay in db.scalars(select(PurchasePayment).where(PurchasePayment.invoice_id == inv.id)).all():
                events.append((day, (_ts(getattr(pay, "created_at", None), day), 1, pay.id), "دفعة على الفاتورة",
                               f"دفعة على الفاتورة {inv.number}", Decimal(0), money(pay.amount)))
        pay_stmt = select(PartyPayment).where(PartyPayment.kind == "supplier_payment", PartyPayment.supplier_id == pid)
        if date_from: pay_stmt = pay_stmt.where(PartyPayment.paid_on >= date_from)
        if date_to: pay_stmt = pay_stmt.where(PartyPayment.paid_on <= date_to)
        for pay in db.scalars(pay_stmt).all():
            events.append((pay.paid_on, (_ts(getattr(pay, "created_at", None), pay.paid_on), 2, pay.id), "سند صرف", pay.note or "سند صرف", Decimal(0), money(pay.amount)))
        ctrl_code = "2000"

    # القيود اليدوية على حساب الطرف (تسويات مالهاش مستند) — عشان مفيش حركة تختفي من الكشف
    man = db.execute(
        select(JournalEntry.entry_date, JournalEntry.id, JournalEntry.number, JournalEntry.memo,
               JournalLine.debit, JournalLine.credit, JournalEntry.created_at)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == ctrl_code, JournalEntry.source_type == "manual",
               (JournalLine.customer_id == pid) if kind == "customer" else (JournalLine.supplier_id == pid))).all()
    for d, eid, num, memo, debit, credit, ts_man in man:
        events.append((d, (_ts(ts_man, d), 3, eid), "قيد يدوي", memo or f"قيد {num}", money(debit), money(credit)))

    # قيود آلية على حساب الطرف مش ليها مستند في الكشف: استبدال عربية العميل (دائن 1200)،
    # فرق استبدال مستحق له، صرف الفرق، رصيد افتتاحي، تصحيحات. من غيرها الكشف كان بيقول
    # إن العميل مديون بعربية دفعها، والرقم يختلف عن ملفه وقايمة العملاء.
    # مصادر ليها مستند في الكشف بتتحسب من المستند نفسه — وشراء العربية ليه بلوكه تحت
    # (car_purchase): لو دخل هنا كمان بيتحسب مرتين ويطلع كشف المورد صفر وهو مديون.
    _DOC_SOURCES = ("sales_invoice", "sales_return", "customer_receipt",
                    "purchase_invoice", "purchase_return", "supplier_payment", "manual",
                    "car_purchase", "car_purchase_adjust")
    _LABELS = {"cars_tradein": "استبدال — قيمة عربية العميل",
               "cars_exchange_excess": "فرق استبدال — رصيد للعميل",
               "cars_exchange_payout": "صرف فرق استبدال للعميل",
               "party_opening": "رصيد افتتاحي", "correction": "تصحيح قيد", "reversal": "قيد عكسي"}
    auto = db.execute(
        select(JournalEntry.entry_date, JournalEntry.id, JournalEntry.number, JournalEntry.memo,
               JournalEntry.source_type, JournalLine.debit, JournalLine.credit, JournalEntry.created_at)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == ctrl_code, JournalEntry.source_type.notin_(_DOC_SOURCES),
               (JournalLine.customer_id == pid) if kind == "customer" else (JournalLine.supplier_id == pid))).all()
    for d, eid, num, memo, stype, debit, credit, ts_auto in auto:
        events.append((d, (_ts(ts_auto, d), 5, eid), _LABELS.get(stype, memo or f"قيد {num}"), memo or f"قيد {num}",
                       money(debit), money(credit)))

    # شراء العربية بيعمل قيد على حساب المورد من غير فاتورة شراء، فالكشف (اللي بيتبني من المستندات)
    # كان بيعدّيه والرقم يختلف عن قايمة الموردين. بنقرا قيود شراء العربيات هنا عشان الرقم يبقى واحد.
    if kind == "supplier":
        cars = db.execute(
            select(JournalEntry.entry_date, JournalEntry.id, JournalEntry.number, JournalEntry.memo,
                   JournalLine.debit, JournalLine.credit, JournalEntry.created_at)
            .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
            .join(Account, Account.id == JournalLine.account_id)
            .where(Account.code == ctrl_code,
                   JournalEntry.source_type.in_(("car_purchase", "car_purchase_adjust")),
                   JournalLine.supplier_id == pid)).all()
        for d, eid, num, memo, debit, credit, ts_car in cars:
            # شراء العربية بيدين المخزون ويدائن المورد: اللي له علينا = credit
            events.append((d, (_ts(ts_car, d), 0, eid), "شراء عربية", memo or f"قيد {num}", money(credit), money(debit)))

    events.sort(key=lambda e: ((e[0] or date.min), e[1]))
    out, run = [], Decimal(0)
    charged, paid = Decimal(0), Decimal(0)
    for day, _k, type_ar, memo, charge, pay in events:
        # للعميل: الفاتورة بتزوّد اللي عليه والدفعة بتقلله. للمورد بالعكس (الفاتورة بتزوّد اللي له).
        if kind == "customer":
            run = money(run + charge - pay)
        else:
            run = money(run + charge - pay)
        charged = money(charged + charge)
        paid = money(paid + pay)
        # عمود المدين/الدائن بيتقلب حسب الطرف: للعميل الفاتورة عليه (مدين)، للمورد الفاتورة له (دائن)
        debit, credit = (charge, pay) if kind == "customer" else (pay, charge)
        out.append({"date": day.isoformat() if day else None, "type_ar": type_ar, "memo": memo,
                    "debit": str(debit), "credit": str(credit), "balance": str(run)})
    return {"kind": kind, "id": party.id, "name": party.name, "phone": getattr(party, "phone", None),
            "rows": out,
            "totals": {"charged": str(charged), "paid": str(paid), "balance": str(run), "rows": len(out)},
            "labels": ({"charged": "إجمالي المبيعات", "paid": "إجمالي المدفوع", "balance": "الباقي عليه"}
                       if kind == "customer" else
                       {"charged": "إجمالي المشتريات", "paid": "إجمالي المدفوع", "balance": "الباقي له"})}
