"""المساعد: محادثة على بيانات البرنامج — بيجاوب بالأرقام، ويدي رأي مبني على أرقامه.

قاعدتين ثابتتين:
1. **مايخمّنش**. كل رقم من الدفتر أو من نفس الخدمة اللي الشاشة بتستخدمها، ومع كل إجابة
   الفترة (من – لـ) والمصدر ووقت الحساب. سؤال مش متغطّى → بيقول إنه مش عارفه.
2. **قراءة فقط**. مفيش أي كتابة: لا بيع ولا تعديل ولا خصم. الرأي نصيحة، مش تنفيذ.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import (Account, CarDetail, CarInstallmentPart, CarInstallmentPlan, CarReservation, Customer,
                        Expense, JournalEntry, JournalLine, PaymentMethod, Product, ProductVariant, PurchaseInvoice,
                        PurchaseInvoiceLine, SalesInvoice, SalesInvoiceLine, SalesPayment, StockBalance, Supplier, User)

router = APIRouter(prefix="/assistant", tags=["assistant"])

ZERO = Decimal("0")
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
             "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
COGS_CODES = ("5000", "5100")
SALES_SOURCES = ("sales_invoice", "cars_contract")
READ_ONLY_REFUSAL = ("مش من صلاحيتي أعدّل أو أبيع أو أخصم — أنا بقرا البيانات وبدي رأي. "
                     "افتح الشاشة اللي محتاجها من القايمة وأنا أحسبلك اللي انت عايزه.")


# ------------------------------------------------------------------ أدوات
def _digits(s: str) -> str:
    """أرقام عربية/فارسية → إنجليزية عشان «١٠٪» تتقرا."""
    return "".join(chr(ord(ch) - 0x0660 + 48) if "٠" <= ch <= "٩"
                   else (chr(ord(ch) - 0x06F0 + 48) if "۰" <= ch <= "۹" else ch) for ch in s)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", _digits(s or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    s = s.replace("\u0640", "")
    s = re.sub(r"[،؛؟!.,:٬%٪]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def _money(v) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def _fmt(v) -> str:
    return f"{_money(v):,.2f}"


def _D(v) -> Decimal:
    try:
        return Decimal(str(v or 0))
    except Exception:
        return ZERO


def _company(db: Session, user: User) -> int:
    from app.api.treasury import company_id_of
    return company_id_of(db, user)


def _lev1(a: str, b: str) -> bool:
    """نفس الكلمة بغلطة حرف واحدة؟ (typos في العربي واردة جدًا)"""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        return sum(1 for x, y in zip(a, b) if x != y) <= 1
    if la > lb:
        a, b, la, lb = b, a, lb, la
    i = j = diff = 0
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
        else:
            diff += 1
            j += 1
            if diff > 1:
                return False
    return True


NUM_WORDS = {"واحد": 1, "اتنين": 2, "تنين": 2, "تلاته": 3, "ثلاثه": 3, "اربعه": 4, "خمسه": 5,
             "سته": 6, "سبعه": 7, "تمانيه": 8, "تسعه": 9, "عشره": 10, "عشرين": 20, "خمسين": 50, "ميه": 100}


def _pick(q: str, *options: str) -> str:
    """صياغة متغيرة بنفس المعنى — الرد مايبقاش قالب واحد مكرر."""
    return options[sum(ord(ch) for ch in (q or "")) % len(options)]


def _row(label: str, value, note: str | None = None, raw: bool = False) -> dict:
    return {"label": label, "value": _money(value), "note": note, "raw": raw}


def _plural(n: int, one: str, many: str, two: str | None = None) -> str:
    n = int(n)
    if n == 1:
        return one
    if n == 2 and two:
        return two
    return many


# ------------------------------------------------------------------ الفترة
def _month_end(y: int, m: int) -> date:
    nxt = date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
    return nxt - timedelta(days=1)


def _period(q: str, today: date) -> dict:
    n = " " + _norm(q) + " "

    def out(key, d0, d1, label, explicit=True):
        return {"key": key, "from": d0.isoformat(), "to": d1.isoformat(), "label": label,
                "explicit": explicit, "days": (d1 - d0).days + 1}

    m = re.search(r"من\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*(?:ل|الي|حتي|to)\s*(\d{4})-(\d{1,2})-(\d{1,2})", n)
    if m:
        d0 = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        d1 = date(int(m.group(4)), int(m.group(5)), int(m.group(6)))
        return out("range", d0, d1, f"من {d0.day} {AR_MONTHS[d0.month - 1]} {d0.year} لـ {d1.day} {AR_MONTHS[d1.month - 1]} {d1.year}")
    m = re.search(r"من\s*(\d{1,2})/(\d{1,2})\s*(?:ل|الي|حتي|to)\s*(\d{1,2})/(\d{1,2})", n)
    if m:
        d0 = date(today.year, int(m.group(2)), int(m.group(1)))
        d1 = date(today.year, int(m.group(4)), int(m.group(3)))
        return out("range", d0, d1, f"من {d0.day} {AR_MONTHS[d0.month - 1]} لـ {d1.day} {AR_MONTHS[d1.month - 1]} {d1.year}")

    if re.search(r"(امبارح|امس|البارحه)", n):
        d = today - timedelta(days=1)
        return out("yesterday", d, d, f"امبارح {d.day} {AR_MONTHS[d.month - 1]} {d.year}")
    if re.search(r"(النهارده|اليوم|دلوقتي|الحالي)", n):
        return out("today", today, today, f"النهاردة {today.day} {AR_MONTHS[today.month - 1]} {today.year}")
    if re.search(r"(الشهر اللي فات|الشهر الماضي|الشهر السابق|شهر فات)", n):
        y, mo = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
        d0, d1 = date(y, mo, 1), _month_end(y, mo)
        return out("last_month", d0, d1, f"الشهر اللي فات ({AR_MONTHS[mo - 1]} {y})")
    if re.search(r"(الاسبوع اللي فات|الاسبوع الماضي|اسبوع فات)", n):
        end = today - timedelta(days=today.weekday() + 1)
        d0 = end - timedelta(days=6)
        return out("last_week", d0, end, f"الأسبوع اللي فات ({d0.day} {AR_MONTHS[d0.month - 1]} – {end.day} {AR_MONTHS[end.month - 1]} {end.year})")
    if re.search(r"(الاسبوع|7 ايام|سبعه ايام|اخر اسبوع)", n):
        d0 = today - timedelta(days=6)
        return out("week", d0, today, f"آخر ٧ أيام ({d0.day} {AR_MONTHS[d0.month - 1]} – {today.day} {AR_MONTHS[today.month - 1]} {today.year})")
    if re.search(r"(30 يوم|اخر 30|تلاتين يوم)", n):
        d0 = today - timedelta(days=29)
        return out("d30", d0, today, f"آخر ٣٠ يوم ({d0.day} {AR_MONTHS[d0.month - 1]} – {today.day} {AR_MONTHS[today.month - 1]} {today.year})")
    if re.search(r"(السنه دي|هذا العام|العام الحالي|من اول السنه)", n):
        return out("ytd", date(today.year, 1, 1), today, f"من ١ يناير {today.year} لحد النهاردة")

    ym = re.search(r"(?:سنه|سنة|عام)\s+(\d{4})", n)
    for i, name in enumerate(AR_MONTHS):
        if _norm(name) in n:
            mo = i + 1
            y = int(ym.group(1)) if ym else today.year
            if not ym and mo > today.month:
                y -= 1
            d0, d1 = date(y, mo, 1), _month_end(y, mo)
            return out("month_named", d0, d1, f"{name} {y}")
    m = re.search(r"شهر\s+(\d{1,2})", n)
    if m and 1 <= int(m.group(1)) <= 12:
        mo = int(m.group(1))
        y = int(ym.group(1)) if ym else (today.year if mo <= today.month else today.year - 1)
        d0, d1 = date(y, mo, 1), _month_end(y, mo)
        return out("month_named", d0, d1, f"{AR_MONTHS[mo - 1]} {y}")
    if ym:
        y = int(ym.group(1))
        return out("year", date(y, 1, 1), date(y, 12, 31), f"سنة {y}")
    # يوم بالاسم أو بالتاريخ: «يوم 12 ديسمبر» / «12/12»
    m = re.search(r"(\d{1,2})\s*/\s*(\d{1,2})", n)
    if m and 1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12:
        d = date(today.year, int(m.group(2)), int(m.group(1)))
        if d > today:
            d = d.replace(year=d.year - 1)
        return out("day", d, d, f"{d.day} {AR_MONTHS[d.month - 1]} {d.year}")
    if re.search(r"(الشهر ده|الشهر الحالي|هذا الشهر|شهرنا|الشهر دا|الشهر)", n):
        d0 = today.replace(day=1)
        return out("month", d0, today, f"الشهر لحد النهاردة ({d0.day}–{today.day} {AR_MONTHS[today.month - 1]} {today.year})")
    if re.search(r"(كل الفتره|من الاول|طول الفتره|من البدايه)", n):
        return out("all", date(2000, 1, 1), today, "من أول ما البرنامج اشتغل لحد النهاردة")
    return {"key": "today", "from": today.isoformat(), "to": today.isoformat(),
            "label": f"النهاردة {today.day} {AR_MONTHS[today.month - 1]} {today.year}",
            "explicit": False, "days": 1}


def _utc_bounds(p: dict, off: timedelta) -> tuple[datetime, datetime]:
    d0, d1 = date.fromisoformat(p["from"]), date.fromisoformat(p["to"])
    return datetime.combine(d0, datetime.min.time()) - off, datetime.combine(d1 + timedelta(days=1), datetime.min.time()) - off


# ------------------------------------------------------------------ الدفتر
def _sums(db: Session, cid: int, d0: date, d1: date) -> dict[str, tuple[Decimal, Decimal]]:
    rows = db.execute(
        select(Account.code, func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.company_id == cid, JournalEntry.entry_date >= d0, JournalEntry.entry_date <= d1)
        .group_by(Account.code)).all()
    return {c: (_D(dr), _D(cr)) for c, dr, cr in rows}


def _metrics(db: Session, cid: int, d0: date, d1: date) -> dict:
    s = _sums(db, cid, d0, d1)

    def cr_dr(code):
        dr, cr = s.get(code, (ZERO, ZERO))
        return cr - dr

    def dr_cr(code):
        dr, cr = s.get(code, (ZERO, ZERO))
        return dr - cr

    gross, returns = cr_dr("4000"), dr_cr("4100")
    sales = gross - returns
    cogs = dr_cr("5000") + dr_cr("5100")
    types = dict(db.execute(select(Account.code, Account.type).where(Account.company_id == cid)).all())
    names = dict(db.execute(select(Account.code, Account.name_ar).where(Account.company_id == cid)).all())
    exp_rows = []
    for code, typ in types.items():
        if typ != "expense" or code in COGS_CODES:
            continue
        v = dr_cr(code)
        if abs(v) >= Decimal("0.005"):
            exp_rows.append({"label": names.get(code) or code, "value": _money(v), "code": code})
    exp_rows.sort(key=lambda r: -abs(r["value"]))
    expenses = sum((_D(r["value"]) for r in exp_rows), ZERO)
    n_inv = db.scalar(select(func.count(func.distinct(JournalEntry.source_id)))
                      .where(JournalEntry.entry_date >= d0, JournalEntry.entry_date <= d1,
                             JournalEntry.source_type.in_(SALES_SOURCES))) or 0
    return {"sales": sales, "gross_sales": gross, "returns": returns, "cogs": cogs, "profit": sales - cogs,
            "expenses": expenses, "expenses_rows": exp_rows[:8], "invoices": int(n_inv),
            "purchases": dr_cr("1300"), "names": names}


def _balance(db: Session, cid: int, codes, upto: date, side: str = "dr") -> Decimal:
    dr, cr = db.execute(
        select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.company_id == cid, Account.code.in_(tuple(codes)), JournalEntry.entry_date <= upto)).one()
    return (_D(dr) - _D(cr)) if side == "dr" else (_D(cr) - _D(dr))


# ------------------------------------------------------------------ البحث بالاسم
def _named(q: str, pairs: list[tuple[int, str]]) -> tuple[int | None, str | None]:
    """أطول اسم موجود جوه السؤال — «تيشيرت أوفرسايز» بيغلب «تيشيرت»."""
    n = _norm(q)
    best, best_len = None, 0
    for pid, name in pairs:
        nn = _norm(name or "")
        if len(nn) >= 3 and nn in n and len(nn) > best_len:
            best, best_len = (pid, name), len(nn)
    return (best[0], best[1]) if best else (None, None)


def _products(db: Session, cid: int) -> list[tuple[int, str]]:
    return [(p.id, p.name) for p in db.scalars(select(Product).where(Product.company_id == cid))]


def _customers(db: Session, cid: int) -> list[tuple[int, str]]:
    return [(c.id, c.name) for c in db.scalars(select(Customer).where(Customer.company_id == cid))]


def _suppliers(db: Session, cid: int) -> list[tuple[int, str]]:
    return [(s.id, s.name) for s in db.scalars(select(Supplier).where(Supplier.company_id == cid))]


def _staff(db: Session) -> list[tuple[int, str]]:
    return [(u.id, u.full_name) for u in db.scalars(select(User))]


def _methods(db: Session, cid: int) -> list[tuple[int, str]]:
    out = []
    for m in db.scalars(select(PaymentMethod).where(PaymentMethod.company_id == cid)):
        out.append((m.id, m.name_ar))
        if m.name_en:
            out.append((m.id, m.name_en))
    return out


# ------------------------------------------------------------------ بيانات المجالات
def _invoices(db: Session, cid: int, p: dict, off: timedelta) -> list[SalesInvoice]:
    lo, hi = _utc_bounds(p, off)
    return list(db.scalars(select(SalesInvoice).where(
        SalesInvoice.company_id == cid, SalesInvoice.status == "posted",
        SalesInvoice.created_at >= lo, SalesInvoice.created_at < hi).order_by(SalesInvoice.id)))


def _purchases(db: Session, cid: int, p: dict, off: timedelta) -> list[PurchaseInvoice]:
    lo, hi = _utc_bounds(p, off)
    return list(db.scalars(select(PurchaseInvoice).where(
        PurchaseInvoice.company_id == cid, PurchaseInvoice.status == "posted",
        PurchaseInvoice.created_at >= lo, PurchaseInvoice.created_at < hi)))


def _expense_rows(db: Session, cid: int, p: dict, off: timedelta) -> list[Expense]:
    lo, hi = _utc_bounds(p, off)
    return list(db.scalars(select(Expense).where(
        Expense.company_id == cid, Expense.status == "posted",
        Expense.created_at >= lo, Expense.created_at < hi)))


def _payments_by_method(db: Session, inv_ids: list[int]) -> list[dict]:
    if not inv_ids:
        return []
    rows = db.execute(select(PaymentMethod.name_ar, func.sum(SalesPayment.amount), func.count(SalesPayment.id))
                      .join(SalesPayment, SalesPayment.method_id == PaymentMethod.id)
                      .where(SalesPayment.invoice_id.in_(inv_ids))
                      .group_by(PaymentMethod.name_ar).order_by(func.sum(SalesPayment.amount).desc())).all()
    return [{"method": r[0], "amount": _money(r[1]), "count": int(r[2])} for r in rows]


def _by_staff(db: Session, invs: list[SalesInvoice]) -> list[dict]:
    per: dict[int, dict] = {}
    for i in invs:
        r = per.setdefault(i.created_by_id, {"amount": 0.0, "count": 0})
        r["amount"] += _money(i.total)
        r["count"] += 1
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    return sorted(({"name": names.get(k, str(k)), **v} for k, v in per.items()), key=lambda r: -r["amount"])


def _sold_items(db: Session, invs: list[SalesInvoice], limit: int = 6) -> list[dict]:
    ids = [i.id for i in invs]
    if not ids:
        return []
    rows = db.execute(select(Product.name, func.sum(SalesInvoiceLine.qty),
                             func.sum(SalesInvoiceLine.qty * SalesInvoiceLine.unit_price))
                      .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .where(SalesInvoiceLine.invoice_id.in_(ids))
                      .group_by(Product.name).order_by(func.sum(SalesInvoiceLine.qty * SalesInvoiceLine.unit_price).desc())
                      .limit(limit)).all()
    return [{"name": r[0], "qty": _money(r[1]), "revenue": _money(r[2])} for r in rows]


def _item_stats(db: Session, cid: int, product_id: int, days: int = 90) -> dict:
    """سرعة البيع والتكلفة والهامش لصنف واحد — أساس أي رأي عن الصنف."""
    since = date.today() - timedelta(days=days)
    qty, rev, last = db.execute(
        select(func.coalesce(func.sum(SalesInvoiceLine.qty), 0),
               func.coalesce(func.sum(SalesInvoiceLine.qty * SalesInvoiceLine.unit_price), 0),
               func.max(SalesInvoice.created_at))
        .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
        .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
        .where(ProductVariant.product_id == product_id, SalesInvoice.status == "posted",
               SalesInvoice.created_at >= datetime.combine(since, datetime.min.time()))).one()
    on_hand = _money(db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                               .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
                               .where(ProductVariant.product_id == product_id)) or 0)
    cost = _money(db.scalar(select(func.coalesce(func.avg(PurchaseInvoiceLine.unit_cost), 0))
                            .join(ProductVariant, ProductVariant.id == PurchaseInvoiceLine.variant_id)
                            .where(ProductVariant.product_id == product_id)) or 0)
    price = _money(db.scalar(select(func.coalesce(func.max(ProductVariant.retail_price), 0))
                             .where(ProductVariant.product_id == product_id)) or 0)
    qty = _money(qty)
    return {"qty": qty, "revenue": _money(rev), "per_month": round(qty / (days / 30), 2),
            "avg_price": round(_money(rev) / qty, 2) if qty else price,
            "last_sale": last.date().isoformat() if last else None,
            "on_hand": on_hand, "cost": cost, "price": price, "days": days}


def _stock_rows(db: Session, cid: int) -> list[dict]:
    car_ids = select(CarDetail.product_id)
    rows = db.execute(select(Product.name, func.sum(StockBalance.on_hand), func.max(ProductVariant.min_stock))
                      .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .where(StockBalance.company_id == cid, Product.id.not_in(car_ids))
                      .group_by(Product.name)).all()
    return [{"name": r[0], "on_hand": _money(r[1]), "min": _money(r[2]) if r[2] is not None else 2.0} for r in rows]


def _cars(db: Session, user: User) -> list[dict]:
    from app.api.cars import vehicles
    return vehicles(db=db, user=user).get("vehicles") or []


def _is_available(r: dict) -> bool:
    return (r.get("status") or "") in ("ready", "available")


def _car_filter(q: str, rows: list[dict], universe: list[dict] | None = None) -> tuple[list[dict], str, bool]:
    n = _norm(q)
    out, bits, applied = rows, [], False
    years = [int(x) for x in re.findall(r"\b(19\d{2}|20\d{2})\b", n)]
    if years:
        out = [r for r in out if r.get("model_year") in years]
        bits.append(str(years[0]))
        applied = True
    for field in ("brand", "model", "car_type"):
        vals = {(r.get(field) or "").strip() for r in (universe or out) if r.get(field)}
        hit = sorted((v for v in vals if len(_norm(v)) >= 3 and _norm(v) in n), key=len, reverse=True)
        if hit:
            out = [r for r in out if _norm(r.get(field) or "") == _norm(hit[0])]
            bits.append(hit[0])
            applied = True
    if not applied:
        # ماركة أو موديل مكتوب في اسم العربية بس (زي «تويوتا كورولا 2021»)
        def words(r):
            return [w for w in _norm(r.get("display_name") or r.get("name") or "").split() if len(w) >= 3]

        hits = []
        for r in (universe or out):
            for w in words(r):
                if re.search(r"(?:^|\s)" + re.escape(w) + r"(?:\s|$)", n):
                    hits.append(w)
        if hits:
            word = max(hits, key=len)
            out = [r for r in out if word in words(r)]
            bits.append(word)
            applied = True
    return out, " ".join(bits), applied


# ------------------------------------------------------------------ إجابات: مبيعات
def a_sales(c: dict) -> dict:
    db, cid, p, f = c["db"], c["cid"], c["p"], c["f"]
    d0, d1 = date.fromisoformat(p["from"]), date.fromisoformat(p["to"])
    m = _metrics(db, cid, d0, d1)
    src = f"الدفتر: 4000−4100 · {p['from']} → {p['to']}"
    invs = _invoices(db, cid, p, c["off"])
    if f.get("method_id"):
        pay = [r for r in _payments_by_method(db, [i.id for i in invs]) if r["method"]]
        methods = {m2.id: m2.name_ar for m2 in db.scalars(select(PaymentMethod).where(PaymentMethod.company_id == cid))}
        want = _norm(methods.get(f["method_id"], ""))
        got = [r for r in pay if _norm(r["method"]) == want]
        if got:
            return {"answer": f"مبيعات {got[0]['method']} {p['label']}: {_fmt(got[0]['amount'])} من {got[0]['count']} {_plural(got[0]['count'], 'عملية دفع', 'عمليات دفع', 'عمليتين دفع')}.",
                    "value": got[0]["amount"], "unit": "جنيه", "source": f"مدفوعات الفواتير · {p['from']} → {p['to']}",
                    "rows": [_row("إجمالي المبيعات في الفترة", m["sales"]), _row(got[0]["method"], got[0]["amount"])]}
    if f.get("staff_id"):
        for r in _by_staff(db, invs):
            if _norm(r["name"]) == _norm(dict(_staff(db)).get(f["staff_id"], "")):
                return {"answer": f"مبيعات {r['name']} {p['label']}: {_fmt(r['amount'])} من {r['count']} فاتورة.",
                        "value": r["amount"], "unit": "جنيه", "source": f"فواتير البيع (البائع) · {p['from']} → {p['to']}",
                        "rows": [_row(x["name"], x["amount"], f"{x['count']} فاتورة") for x in _by_staff(db, invs)]}
    rows = [_row("إيراد المبيعات (4000)", m["gross_sales"])]
    if m["returns"]:
        rows.append(_row("مرتجعات المبيعات (4100)", -m["returns"]))
    rows += [_row("صافي المبيعات", m["sales"]), _row("عدد الفواتير", m["invoices"], raw=True)]
    said = _pick(c["q"],
                 f"مبيعات {p['label']} طلعت {_fmt(m['sales'])} على {m['invoices']} {_plural(m['invoices'], 'فاتورة', 'فواتير', 'فاتورتين')}.",
                 f"مبيعات {p['label']} كانت {_fmt(m['sales'])} على {m['invoices']} {_plural(m['invoices'], 'فاتورة', 'فواتير', 'فاتورتين')}.",
                 f"صافي المبيعات {p['label']}: {_fmt(m['sales'])} ({m['invoices']} {_plural(m['invoices'], 'فاتورة', 'فواتير', 'فاتورتين')}).")
    return {"answer": said + " الرقم من الدفتر بعد المرتجعات.",
            "value": _money(m["sales"]), "unit": "جنيه", "source": src, "rows": rows}


def a_profit(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    m = _metrics(db, cid, date.fromisoformat(p["from"]), date.fromisoformat(p["to"]))
    said = _pick(c["q"],
                 f"ربحك {p['label']} {_fmt(m['profit'])}: مبيعات {_fmt(m['sales'])} ناقص تكلفة بضاعة {_fmt(m['cogs'])}.",
                 f"{p['label']} سجّلت ربح {_fmt(m['profit'])} قبل المصاريف التشغيلية.",
                 f"الربح {p['label']} {_fmt(m['profit'])} — بعد ما شيلنا تكلفة البضاعة ({_fmt(m['cogs'])}) من المبيعات.")
    return {"answer": said,
            "value": _money(m["profit"]), "unit": "جنيه",
            "source": f"الدفتر: 4000−4100−5000 · {p['from']} → {p['to']}",
            "rows": [_row("المبيعات", m["sales"]), _row("تكلفة البضاعة (5000)", m["cogs"]),
                     _row("الربح قبل المصاريف", m["profit"]), _row("المصاريف التشغيلية", m["expenses"]),
                     _row("الربح بعد المصاريف", _D(m["profit"]) - _D(m["expenses"]))]}


def a_sales_items(c: dict) -> dict:
    db, cid, p, f = c["db"], c["cid"], c["p"], c["f"]
    invs = _invoices(db, cid, p, c["off"])
    items = _sold_items(db, invs, limit=6)
    if f.get("product_id"):
        st = _item_stats(db, cid, f["product_id"], days=max(1, p["days"]))
        rows = db.execute(select(func.coalesce(func.sum(SalesInvoiceLine.qty), 0),
                                 func.coalesce(func.sum(SalesInvoiceLine.qty * SalesInvoiceLine.unit_price), 0))
                          .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
                          .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                          .where(ProductVariant.product_id == f["product_id"], SalesInvoice.status == "posted",
                                 SalesInvoice.created_at >= _utc_bounds(p, c["off"])[0],
                                 SalesInvoice.created_at < _utc_bounds(p, c["off"])[1])).one()
        qty, rev = _money(rows[0]), _money(rows[1])
        if not qty:
            return {"answer": f"مفيش مبيعات لـ«{f['product_name']}» {p['label']} — الكمية اللي عندك {_money(st['on_hand']):,.0f}.",
                    "value": 0, "unit": "جنيه", "source": f"بنود فواتير البيع · {p['from']} → {p['to']}", "rows": []}
        return {"answer": f"«{f['product_name']}» {p['label']}: اتباع {qty:,.0f} وحدة بـ {_fmt(rev)} (متوسط الوحدة {_fmt(rev / qty)}).",
                "value": rev, "unit": "جنيه", "source": f"بنود فواتير البيع · {p['from']} → {p['to']}",
                "rows": [_row("الكمية", qty, raw=True), _row("الإيراد", rev), _row("متوسط سعر الوحدة", rev / qty)]}
    if not items:
        return {"answer": f"مفيش أصناف اتباعت {p['label']}.", "value": 0, "unit": "جنيه",
                "source": f"بنود فواتير البيع · {p['from']} → {p['to']}", "rows": []}
    top = items[0]
    return {"answer": f"أكتر اللي اتباع {p['label']}: {top['name']} — {top['qty']:,.0f} وحدة بـ {_fmt(top['revenue'])}.",
            "value": top["revenue"], "unit": "جنيه", "source": f"بنود فواتير البيع · {p['from']} → {p['to']}",
            "rows": [_row(i["name"], i["revenue"], f"{i['qty']:,.0f} وحدة") for i in items]}


def a_sales_method(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    invs = _invoices(db, cid, p, c["off"])
    pay = _payments_by_method(db, [i.id for i in invs])
    if not pay:
        return {"answer": f"مفيش مدفوعات مسجلة {p['label']}.", "value": 0, "unit": "جنيه",
                "source": f"مدفوعات الفواتير · {p['from']} → {p['to']}", "rows": []}
    total = sum(_D(r["amount"]) for r in pay)
    first = pay[0]
    return {"answer": f"الدفع {p['label']}: {first['method']} الأكبر بـ {_fmt(first['amount'])} من إجمالي {_fmt(total)}.",
            "value": _money(first["amount"]), "unit": "جنيه",
            "source": f"مدفوعات الفواتير (طرق الدفع) · {p['from']} → {p['to']}",
            "rows": [_row(r["method"], r["amount"], f"{r['count']} عملية") for r in pay]}


def a_sales_staff(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    per = _by_staff(db, _invoices(db, cid, p, c["off"]))
    if not per:
        return {"answer": f"مفيش فواتير {p['label']}.", "value": 0, "unit": "جنيه",
                "source": f"فواتير البيع (البائع) · {p['from']} → {p['to']}", "rows": []}
    return {"answer": f"مبيعات كل واحد {p['label']}: {per[0]['name']} الأول بـ {_fmt(per[0]['amount'])} من {per[0]['count']} فاتورة.",
            "value": _money(per[0]["amount"]), "unit": "جنيه",
            "source": f"فواتير البيع (البائع) · {p['from']} → {p['to']}",
            "rows": [_row(r["name"], r["amount"], f"{r['count']} فاتورة") for r in per]}


def a_sales_invoices(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    invs = _invoices(db, cid, p, c["off"])
    if not invs:
        return {"answer": f"مفيش فواتير {p['label']}.", "value": 0, "unit": "فاتورة",
                "source": f"فواتير البيع · {p['from']} → {p['to']}", "rows": []}
    total = sum(_D(i.total) for i in invs)
    big = max(invs, key=lambda i: _D(i.total))
    return {"answer": f"{len(invs)} {_plural(len(invs), 'فاتورة', 'فواتير', 'فاتورتين')} {p['label']} بإجمالي {_fmt(total)} — أكبرها {big.number} بـ {_fmt(big.total)}"
                      + (f" ({big.customer_name})" if big.customer_name else "") + ".",
            "value": len(invs), "unit": "فاتورة", "source": f"فواتير البيع · {p['from']} → {p['to']}",
            "rows": [_row(f"{i.number} {i.customer_name or ''}".strip(), i.total) for i in invs[-6:]]}


def a_sales_returns(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    m = _metrics(db, cid, date.fromisoformat(p["from"]), date.fromisoformat(p["to"]))
    return {"answer": f"مرتجعات {p['label']}: {_fmt(m['returns'])}" + ("" if m["returns"] else " (مفيش مرتجعات)."),
            "value": _money(m["returns"]), "unit": "جنيه",
            "source": f"الدفتر: 4100 · {p['from']} → {p['to']}",
            "rows": [_row("المرتجعات", m["returns"]), _row("صافي المبيعات بعدها", m["sales"])]}


# ------------------------------------------------------------------ إجابات: مشتريات
def a_purchases(c: dict) -> dict:
    db, cid, p, f = c["db"], c["cid"], c["p"], c["f"]
    invs = _purchases(db, cid, p, c["off"])
    if f.get("supplier_id"):
        invs = [i for i in invs if i.supplier_id == f["supplier_id"]]
    total = sum(_D(i.total) for i in invs)
    if not invs:
        return {"answer": f"مفيش مشتريات مسجلة {p['label']}.", "value": 0, "unit": "جنيه",
                "source": f"فواتير الشراء · {p['from']} → {p['to']}", "rows": []}
    sup = {}
    for i in invs:
        k = i.supplier_name or "بدون مورد"
        sup[k] = sup.get(k, 0.0) + _money(i.total)
    top = max(sup.items(), key=lambda kv: kv[1])
    return {"answer": f"مشتريات {p['label']}: {_fmt(total)} في {len(invs)} فاتورة — أكترها من {top[0]} بـ {_fmt(top[1])}.",
            "value": _money(total), "unit": "جنيه", "source": f"فواتير الشراء · {p['from']} → {p['to']}",
            "rows": [_row(k, v) for k, v in sorted(sup.items(), key=lambda kv: -kv[1])[:6]]}


def a_purchases_items(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    invs = _purchases(db, cid, p, c["off"])
    ids = [i.id for i in invs]
    if not ids:
        return {"answer": f"مفيش مشتريات {p['label']}.", "value": 0, "unit": "جنيه",
                "source": f"بنود فواتير الشراء · {p['from']} → {p['to']}", "rows": []}
    rows = db.execute(select(Product.name, func.sum(PurchaseInvoiceLine.qty),
                             func.sum(PurchaseInvoiceLine.qty * PurchaseInvoiceLine.unit_cost))
                      .join(ProductVariant, ProductVariant.id == PurchaseInvoiceLine.variant_id)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .where(PurchaseInvoiceLine.invoice_id.in_(ids))
                      .group_by(Product.name).order_by(func.sum(PurchaseInvoiceLine.qty * PurchaseInvoiceLine.unit_cost).desc())
                      .limit(6)).all()
    if not rows:
        return {"answer": f"فواتير الشراء {p['label']} ملهاش بنود أصناف مسجلة.", "value": 0, "unit": "جنيه",
                "source": f"بنود فواتير الشراء · {p['from']} → {p['to']}", "rows": []}
    top = rows[0]
    return {"answer": f"أكتر اللي اشتريته {p['label']}: {top[0]} — {_money(top[1]):,.0f} وحدة بـ {_fmt(top[2])}.",
            "value": _money(top[2]), "unit": "جنيه", "source": f"بنود فواتير الشراء · {p['from']} → {p['to']}",
            "rows": [_row(r[0], r[2], f"{_money(r[1]):,.0f} وحدة") for r in rows]}


# ------------------------------------------------------------------ إجابات: مصاريف
def a_expenses(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    rows = _expense_rows(db, cid, p, c["off"])
    if rows:
        total = sum(_D(e.amount) for e in rows)
        by_cat: dict[str, float] = {}
        for e in rows:
            k = e.category or "بدون تصنيف"
            by_cat[k] = by_cat.get(k, 0.0) + _money(e.amount)
        top = max(by_cat.items(), key=lambda kv: kv[1])
        return {"answer": f"مصاريف {p['label']}: {_fmt(total)} في {len(rows)} مصروف — أكترها {top[0]} بـ {_fmt(top[1])}.",
                "value": _money(total), "unit": "جنيه", "source": f"المصاريف · {p['from']} → {p['to']}",
                "rows": [_row(k, v) for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1])[:6]]}
    m = _metrics(db, cid, date.fromisoformat(p["from"]), date.fromisoformat(p["to"]))
    return {"answer": f"مصاريف {p['label']}: {_fmt(m['expenses'])} (من الدفتر).",
            "value": _money(m["expenses"]), "unit": "جنيه",
            "source": f"الدفتر: حسابات المصاريف (بدون 5000/5100) · {p['from']} → {p['to']}",
            "rows": [_row(r["label"], r["value"]) for r in m["expenses_rows"]]}


def a_expenses_biggest(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    rows = _expense_rows(db, cid, p, c["off"])
    if not rows:
        m = _metrics(db, cid, date.fromisoformat(p["from"]), date.fromisoformat(p["to"]))
        if not m["expenses_rows"]:
            return {"answer": f"مفيش مصاريف مسجلة {p['label']}.", "value": 0, "unit": "جنيه",
                    "source": f"المصاريف · {p['from']} → {p['to']}", "rows": []}
        top = m["expenses_rows"][0]
        return {"answer": f"أكبر بند مصاريف {p['label']}: {top['label']} بـ {_fmt(top['value'])}.",
                "value": top["value"], "unit": "جنيه", "source": f"الدفتر · {p['from']} → {p['to']}",
                "rows": [_row(r["label"], r["value"]) for r in m["expenses_rows"]]}
    big = max(rows, key=lambda e: _D(e.amount))
    return {"answer": f"أكبر مصروف {p['label']}: «{big.title}» بـ {_fmt(big.amount)}"
                      + (f" — {big.category}" if big.category else "") + ".",
            "value": _money(big.amount), "unit": "جنيه", "source": f"المصاريف · {p['from']} → {p['to']}",
            "rows": [_row(e.title, e.amount, e.category) for e in sorted(rows, key=lambda x: -_D(x.amount))[:6]]}


# ------------------------------------------------------------------ إجابات: خزنة ومحافظ
def a_treasury(c: dict) -> dict:
    from app.api.treasury import treasury_summary
    d = treasury_summary(tz=c["tz"], db=c["db"], user=c["user"])
    return {"answer": f"في الخزنة {_fmt(d['cash'])} · البنك {_fmt(d['bank'])} · المحافظ {_fmt(d['electronic'])} — "
                      f"الإجمالي {_fmt(d['total'])} (أرصدة دلوقتي، مش لفترة).",
            "value": _money(d["total"]), "unit": "جنيه", "source": "الخزينة (أرصدة حالية)",
            "rows": [_row("الخزينة النقدية", d["cash"]), _row("البنك", d["bank"]), _row("المحافظ", d["electronic"])]}


def a_treasury_flow(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    from app.api.treasury import _cash_accounts
    ids = [a.id for a in _cash_accounts(db, cid)]
    if not ids:
        return {"answer": "مفيش حسابات خزينة معرّفة.", "value": 0, "unit": "جنيه", "source": "الدفتر", "rows": []}
    dr, cr = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                        .where(JournalLine.account_id.in_(ids),
                               JournalEntry.entry_date >= date.fromisoformat(p["from"]),
                               JournalEntry.entry_date <= date.fromisoformat(p["to"]))).one()
    return {"answer": f"حركة الخزنة {p['label']}: دخل {_fmt(dr)} · خرج {_fmt(cr)} · الصافي {_fmt(_D(dr) - _D(cr))}.",
            "value": _money(_D(dr) - _D(cr)), "unit": "جنيه",
            "source": f"الدفتر: حسابات الخزينة · {p['from']} → {p['to']}",
            "rows": [_row("الوارد", dr), _row("الصادر", cr), _row("الصافي", _D(dr) - _D(cr))]}


def a_wallets(c: dict) -> dict:
    from app.api.wallets import list_wallets
    d = list_wallets(db=c["db"], user=c["user"])
    ws = d.get("wallets") or []
    total = _money(d.get("total_balance"))
    return {"answer": f"المحافظ: {_fmt(total)} في {len(ws)} {_plural(len(ws), 'رقم', 'أرقام')} (أرصدة دلوقتي)."
                      + (f" أعلاها {ws[0].get('label') or ws[0].get('number')} بـ {_fmt(ws[0].get('balance'))}." if ws else ""),
            "value": total, "unit": "جنيه", "source": "المحافظ (أرصدة حالية)",
            "rows": [_row(w.get("label") or w.get("number") or "", w.get("balance")) for w in ws[:8]]}


# ------------------------------------------------------------------ إجابات: عملاء وموردين
def a_customers_owing(c: dict) -> dict:
    from app.api.statements import receivables_aging
    d = receivables_aging(as_of=date.today(), db=c["db"], user=c["user"])
    rows = [r for r in d["rows"] if _money(r["total"]) > 0]
    rows.sort(key=lambda r: -_money(r["total"]))
    if not rows:
        return {"answer": "مفيش فلوس على العملاء دلوقتي — حساب المدينين صفر.", "value": 0, "unit": "جنيه",
                "source": "أعمار مديونية العملاء", "rows": []}
    top = rows[0]
    old = [r for r in rows if _money(r.get("above_90") or 0) > 0]
    return {"answer": f"اللي ليه عندنا {_fmt(d['total'])} على {len(rows)} عميل — أكترهم {top['name']} بـ {_fmt(top['total'])}"
                      + (f"، ومنهم {len(old)} عميل عليهم متأخر أكتر من ٩٠ يوم." if old else "."),
            "value": _money(d["total"]), "unit": "جنيه", "source": "أعمار مديونية العملاء (حساب 1200)",
            "rows": [_row(r["name"], r["total"], f"أقدم من ٩٠ يوم: {_fmt(r.get('above_90') or 0)}" if _money(r.get("above_90") or 0) else None)
                     for r in rows[:6]]}


def a_customers_top(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    invs = _invoices(db, cid, p, c["off"])
    per: dict[str, float] = {}
    for i in invs:
        k = i.customer_name or "عميل نقدي"
        per[k] = per.get(k, 0.0) + _money(i.total)
    if not per:
        return {"answer": f"مفيش فواتير {p['label']}.", "value": 0, "unit": "جنيه",
                "source": f"فواتير البيع · {p['from']} → {p['to']}", "rows": []}
    top = max(per.items(), key=lambda kv: kv[1])
    return {"answer": f"أكبر عميل {p['label']}: {top[0]} بـ {_fmt(top[1])} من {sum(1 for i in invs if (i.customer_name or 'عميل نقدي') == top[0])} فاتورة.",
            "value": _money(top[1]), "unit": "جنيه", "source": f"فواتير البيع · {p['from']} → {p['to']}",
            "rows": [_row(k, v) for k, v in sorted(per.items(), key=lambda kv: -kv[1])[:6]]}


def a_suppliers_owed(c: dict) -> dict:
    from app.api.statements import payables_aging
    d = payables_aging(as_of=date.today(), db=c["db"], user=c["user"])
    rows = [r for r in d["rows"] if _money(r["total"]) > 0]
    rows.sort(key=lambda r: -_money(r["total"]))
    if not rows:
        return {"answer": "مفيش مستحقات للموردين دلوقتي — حساب الدائنين صفر.", "value": 0, "unit": "جنيه",
                "source": "أعمار مستحقات الموردين", "rows": []}
    top = rows[0]
    return {"answer": f"علينا للموردين {_fmt(d['total'])} لـ {len(rows)} مورد — أكترهم {top['name']} بـ {_fmt(top['total'])}.",
            "value": _money(d["total"]), "unit": "جنيه", "source": "أعمار مستحقات الموردين (حساب 2000)",
            "rows": [_row(r["name"], r["total"]) for r in rows[:6]]}


# ------------------------------------------------------------------ إجابات: مخزون
def a_stock_low(c: dict) -> dict:
    rows = _stock_rows(c["db"], c["cid"])
    low = [r for r in rows if r["on_hand"] <= r["min"]]
    if not low:
        return {"answer": f"مفيش صنف عند الحد الأدنى — كل {len(rows)} صنف فوق الحد.", "value": 0, "unit": "صنف",
                "source": "أرصدة المخزون مقابل الحد الأدنى", "rows": []}
    low.sort(key=lambda r: r["on_hand"])
    return {"answer": f"{len(low)} صنف عند الحد الأدنى أو أقل — أقلهم {low[0]['name']} بـ {low[0]['on_hand']:,.0f}.",
            "value": len(low), "unit": "صنف", "source": "أرصدة المخزون مقابل الحد الأدنى",
            "rows": [_row(r["name"], r["on_hand"], f"الحد {r['min']:,.0f}", raw=True) for r in low[:8]]}


def a_stock_out(c: dict) -> dict:
    rows = _stock_rows(c["db"], c["cid"])
    out = [r for r in rows if r["on_hand"] <= 0]
    if not out:
        return {"answer": "مفيش صنف خلص خالص.", "value": 0, "unit": "صنف", "source": "أرصدة المخزون", "rows": []}
    return {"answer": f"{len(out)} صنف خلص خالص (الكمية صفر): " + "، ".join(r["name"] for r in out[:4]) + ".",
            "value": len(out), "unit": "صنف", "source": "أرصدة المخزون",
            "rows": [_row(r["name"], r["on_hand"], raw=True) for r in out[:8]]}


def a_stock_item(c: dict) -> dict:
    f = c["f"]
    if not f.get("product_id"):
        return {"answer": "حدّد اسم الصنف وأنا أقولك الكمية بتاعته.", "value": 0, "unit": "",
                "source": "أرصدة المخزون", "rows": [], "clarify": "اسم الصنف إيه؟"}
    st = _item_stats(c["db"], c["cid"], f["product_id"])
    return {"answer": f"«{f['product_name']}»: عندك {st['on_hand']:,.0f} وحدة، اتباع منها {st['qty']:,.0f} في آخر ٩٠ يوم "
                      f"(≈ {st['per_month']:,.1f} في الشهر).",
            "value": st["on_hand"], "unit": "وحدة", "source": "أرصدة المخزون + بنود فواتير البيع (٩٠ يوم)",
            "rows": [_row("المتاح دلوقتي", st["on_hand"], raw=True), _row("اتباع (٩٠ يوم)", st["qty"], raw=True),
                     _row("متوسط البيع في الشهر", st["per_month"]),
                     _row("سعر البيع", st["price"]), _row("التكلفة", st["cost"])]}


def a_stock_value(c: dict) -> dict:
    v = _balance(c["db"], c["cid"], ("1300",), date.today())
    return {"answer": f"قيمة المخزون في الدفتر {_fmt(v)} (حساب المخزون 1300) — دي القيمة المحاسبية، مش سعر بيع.",
            "value": _money(v), "unit": "جنيه", "source": "الدفتر: 1300 (رصيد تراكمي)", "rows": []}


# ------------------------------------------------------------------ إجابات: عربيات
def a_cars_available(c: dict) -> dict:
    rows = _cars(c["db"], c["user"])
    avail = [r for r in rows if _is_available(r)]
    picked, bits, applied = _car_filter(c["q"], avail, universe=rows)
    if applied:
        if not picked:
            return {"answer": f"مفيش عربية {bits} متاحة في المعرض دلوقتي (المتاح كله {len(avail)} عربية).",
                    "value": 0, "unit": "عربية", "source": "ملف العربيات: المتاح", "rows": []}
        if len(picked) == 1:
            _one = picked[0]
            _price = _D(_one.get("asking_price"))
            return {"answer": f"{_one.get('display_name') or 'العربية'} {bits}: سعر البيع {_fmt(_price)}"
                              + (f"، والتكلفة الحقيقية {_fmt(_D(_one.get('real_cost')))}." if _one.get("real_cost") else "."),
                    "value": _money(_price), "unit": "جنيه", "source": "ملف العربيات: سعر البيع",
                    "rows": [_row(_one.get("display_name") or "", _one.get("asking_price"),
                                  f"{_one.get('model_year') or ''} · قعدت {_one.get('days_in_showroom') or 0} يوم")]}
        return {"answer": f"في {len(picked)} {_plural(len(picked), 'عربية', 'عربيات')} {bits} متاحة في المعرض.",
                "value": len(picked), "unit": "عربية", "source": "ملف العربيات: المتاح",
                "rows": [_row(r.get("display_name") or "", r.get("asking_price"),
                              f"{r.get('model_year') or ''} · قعدت {r.get('days_in_showroom') or 0} يوم") for r in picked[:8]]}
    total_value = sum(_D(r.get("asking_price")) for r in avail)
    return {"answer": f"في المعرض {len(avail)} {_plural(len(avail), 'عربية', 'عربيات')} متاحة من {len(rows)} مسجّلة، "
                      f"بسعر بيع إجمالي {_fmt(total_value)}.",
            "value": len(avail), "unit": "عربية", "source": "ملف العربيات: المتاح",
            "rows": [_row(r.get("display_name") or "", r.get("asking_price"),
                          f"{r.get('model_year') or ''} · قعدت {r.get('days_in_showroom') or 0} يوم") for r in avail[:8]]}


def a_cars_aging(c: dict) -> dict:
    rows = [r for r in _cars(c["db"], c["user"]) if _is_available(r)]
    limit = next((int(r.get("aging_limit") or 60) for r in rows), 60)
    old = sorted([r for r in rows if (r.get("days_in_showroom") or 0) >= limit],
                 key=lambda r: -_D(r.get("real_cost")))
    if not old:
        return {"answer": f"مفيش عربية قعدت {limit} يوم أو أكتر — أطول واحدة {max((r.get('days_in_showroom') or 0) for r in rows) if rows else 0} يوم.",
                "value": 0, "unit": "عربية", "source": f"ملف العربيات: أيام في المعرض ≥ {limit}", "rows": []}
    capital = sum(_D(r.get("real_cost")) for r in old)
    return {"answer": f"{len(old)} عربية قعدت {limit} يوم أو أكتر، ومحبوس فيهام {_fmt(capital)} — أقدمها "
                      f"{old[0].get('display_name')} ({old[0].get('days_in_showroom')} يوم).",
            "value": _money(capital), "unit": "جنيه", "source": f"ملف العربيات: أيام في المعرض ≥ {limit}",
            "rows": [_row(r.get("display_name") or "", r.get("real_cost"), f"قعدت {r.get('days_in_showroom')} يوم") for r in old[:8]]}


def a_cars_capital(c: dict) -> dict:
    rows = [r for r in _cars(c["db"], c["user"]) if _is_available(r)]
    total = sum(_D(r.get("real_cost")) for r in rows)
    return {"answer": f"رأس المال المحبوس في {len(rows)} {_plural(len(rows), 'عربية', 'عربيات')} متاحة: {_fmt(total)} (التكلفة الحقيقية).",
            "value": _money(total), "unit": "جنيه", "source": "ملف العربيات: التكلفة الحقيقية للمتاح",
            "rows": [_row(r.get("display_name") or "", r.get("real_cost")) for r in sorted(rows, key=lambda x: -_D(x.get("real_cost")))[:8]]}


def a_cars_sold(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    lo, hi = _utc_bounds(p, c["off"])
    rows = db.execute(select(Product.name, SalesInvoice.number, SalesInvoice.total)
                      .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .join(CarDetail, CarDetail.product_id == Product.id)
                      .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
                      .where(SalesInvoice.status == "posted", SalesInvoice.created_at >= lo, SalesInvoice.created_at < hi)
                      .group_by(Product.name, SalesInvoice.number, SalesInvoice.total)).all()
    if not rows:
        return {"answer": f"مفيش عربيات اتباعت {p['label']}.", "value": 0, "unit": "عربية",
                "source": f"فواتير البيع (عربيات) · {p['from']} → {p['to']}", "rows": []}
    total = sum(_D(r[2]) for r in rows)
    return {"answer": f"اتباع {len(rows)} {_plural(len(rows), 'عربية', 'عربيات')} {p['label']} بإجمالي {_fmt(total)}.",
            "value": _money(total), "unit": "جنيه", "source": f"فواتير البيع (عربيات) · {p['from']} → {p['to']}",
            "rows": [_row(r[0], r[2], r[1]) for r in rows[:8]]}


def a_cars_profit(c: dict) -> dict:
    rows = [r for r in _cars(c["db"], c["user"]) if _money(r.get("sold_value")) > 0]
    if not rows:
        return {"answer": "مفيش عربية اتباعت مسجلة بأرقام ربح لسه.", "value": 0, "unit": "جنيه",
                "source": "ملف العربيات: الربح الفعلي", "rows": []}
    rows.sort(key=lambda r: -_money(r.get("profit")))
    total = sum(_D(r.get("profit")) for r in rows)
    return {"answer": f"ربح العربيات المباعة: {_fmt(total)} على {len(rows)} عربية — أحسنها {rows[0].get('display_name')} بـ {_fmt(rows[0].get('profit'))}.",
            "value": _money(total), "unit": "جنيه", "source": "ملف العربيات: الربح الفعلي (سعر البيع − التكلفة الحقيقية)",
            "rows": [_row(r.get("display_name") or "", r.get("profit"), f"اتباعت بـ {_fmt(r.get('sold_value'))}") for r in rows[:8]]}


def a_cars_reservations(c: dict) -> dict:
    db = c["db"]
    rows = list(db.scalars(select(CarReservation).where(CarReservation.status == "active")))
    if not rows:
        return {"answer": "مفيش حجوزات شغالة دلوقتي.", "value": 0, "unit": "جنيه", "source": "حجوزات العربيات", "rows": []}
    total = sum(_D(r.amount) for r in rows)
    names = {p.id: p.name for p in db.scalars(select(Product))}
    return {"answer": f"{len(rows)} حجز شغال بإجمالي عربون {_fmt(total)}.",
            "value": _money(total), "unit": "جنيه", "source": "حجوزات العربيات (الشغالة)",
            "rows": [_row(names.get(r.product_id, ""), r.amount,
                          f"{r.customer_name} · لحد {r.until_date}") for r in rows[:8]]}


# ------------------------------------------------------------------ إجابات: آجل وأقساط
def a_instalments(c: dict, overdue: bool = False) -> dict:
    db, p = c["db"], c["p"]
    today = date.today()
    q = select(CarInstallmentPart).where(CarInstallmentPart.paid_on.is_(None))
    if overdue:
        q = q.where(CarInstallmentPart.due_on < today)
    else:
        q = q.where(CarInstallmentPart.due_on <= date.fromisoformat(p["to"]))
    parts = list(db.scalars(q.order_by(CarInstallmentPart.due_on)))
    if not parts:
        return {"answer": ("مفيش أقساط متأخرة — كله مدفوع في ميعاده." if overdue else "مفيش أقساط مستحقة في الفترة دي."),
                "value": 0, "unit": "جنيه", "source": "أقساط العربيات", "rows": []}
    total = sum(_D(x.amount) for x in parts)
    plans = {pl.id: pl for pl in db.scalars(select(CarInstallmentPlan))}
    first = parts[0]
    who = plans.get(first.plan_id)
    return {"answer": (f"{len(parts)} قسط متأخر بإجمالي {_fmt(total)} — أقدمهم {who.customer_name if who else ''} "
                       f"مستحق من {first.due_on}." if overdue else
                       f"{len(parts)} قسط مستحق لحد {p['to']} بإجمالي {_fmt(total)}."),
            "value": _money(total), "unit": "جنيه",
            "source": "أقساط العربيات (غير مدفوعة)",
            "rows": [_row(plans.get(x.plan_id).customer_name if plans.get(x.plan_id) else "", x.amount, str(x.due_on))
                     for x in parts[:8]]}


def a_receivables(c: dict) -> dict:
    v = _balance(c["db"], c["cid"], ("1200",), date.today())
    inst = _balance(c["db"], c["cid"], ("1210",), date.today())
    return {"answer": f"اللي ليه عندنا (آجل) {_fmt(v)}" + (f" + {_fmt(inst)} أقساط عربيات" if inst else "") + " — رصيد 1200/1210 لحد النهاردة.",
            "value": _money(v), "unit": "جنيه", "source": "الدفتر: 1200 و1210 (رصيد تراكمي)",
            "rows": [_row("العملاء 1200", v), _row("أقساط عربيات 1210", inst)]}


def a_payables(c: dict) -> dict:
    v = _balance(c["db"], c["cid"], ("2000",), date.today(), side="cr")
    return {"answer": f"علينا للموردين {_fmt(v)} — رصيد حساب 2000 لحد النهاردة.",
            "value": _money(v), "unit": "جنيه", "source": "الدفتر: 2000 (رصيد تراكمي)", "rows": []}


# ------------------------------------------------------------------ إجابات: تقارير
def a_pnl(c: dict) -> dict:
    from app.api.statements import income_statement
    p = c["p"]
    d = income_statement(date_from=date.fromisoformat(p["from"]), date_to=date.fromisoformat(p["to"]),
                         brand_id=None, db=c["db"], user=c["user"])
    return {"answer": f"قائمة الدخل {p['label']}: مبيعات {_fmt(d['sales'])} · تكلفة {_fmt(d['cogs'])} · "
                      f"مصاريف {_fmt(d.get('expenses') or 0)} · صافي الربح {_fmt(d.get('net_profit') or 0)}.",
            "value": _money(d.get("net_profit") or 0), "unit": "جنيه",
            "source": f"قائمة الدخل · {p['from']} → {p['to']}",
            "rows": [_row("المبيعات", d["sales"]), _row("تكلفة البضاعة", d["cogs"]),
                     _row("إيرادات أخرى", d.get("other_income") or 0), _row("المصاريف", d.get("expenses") or 0),
                     _row("صافي الربح", d.get("net_profit") or 0)]}


def a_trial(c: dict) -> dict:
    from app.api.ledger import get_trial_balance
    d = get_trial_balance(up_to=None, db=c["db"], user=c["user"])
    return {"answer": f"ميزان المراجعة {'متوازن' if d['balanced'] else 'غير متوازن'}: مدين {_fmt(d['total_debit'])} · دائن {_fmt(d['total_credit'])}.",
            "value": _money(_D(d["total_debit"]) - _D(d["total_credit"])), "unit": "جنيه فرق",
            "source": "ميزان المراجعة", "rows": []}


def a_summary(c: dict) -> dict:
    db, cid, p = c["db"], c["cid"], c["p"]
    m = _metrics(db, cid, date.fromisoformat(p["from"]), date.fromisoformat(p["to"]))
    return {"answer": f"{p['label']}: مبيعات {_fmt(m['sales'])} · ربح {_fmt(m['profit'])} · مصاريف {_fmt(m['expenses'])} · "
                      f"صافي بعد المصاريف {_fmt(_D(m['profit']) - _D(m['expenses']))}.",
            "value": _money(m["sales"]), "unit": "جنيه", "source": f"الدفتر · {p['from']} → {p['to']}",
            "rows": [_row("المبيعات", m["sales"]), _row("تكلفة البضاعة", m["cogs"]), _row("الربح قبل المصاريف", m["profit"]),
                     _row("المصاريف", m["expenses"]), _row("الصافي", _D(m["profit"]) - _D(m["expenses"])),
                     _row("عدد الفواتير", m["invoices"], raw=True)]}


def a_shift(c: dict) -> dict:
    from app.api.shift import current
    d = current(register_key="", db=c["db"], user=c["user"])
    sh = d.get("shift")
    if not d.get("enabled"):
        return {"answer": "إقفال الوردية مش مفعّل لنشاط المحل ده.", "value": 0, "unit": "", "source": "الوردية الحالية", "rows": []}
    if not sh:
        return {"answer": "مفيش وردية مفتوحة دلوقتي.", "value": 0, "unit": "", "source": "الوردية الحالية", "rows": []}
    cash = next((l for l in d.get("lines", []) if l.get("is_cash")), None)
    exp = _money(cash["expected"]) if cash else 0.0
    return {"answer": f"الوردية مفتوحة من {sh['opened_at'][:16].replace('T', ' ')}، والمتوقع في الدرج {_fmt(exp)}.",
            "value": exp, "unit": "جنيه", "source": "الوردية الحالية", "rows": []}


# ------------------------------------------------------------------ الرأي
def _pct(q: str) -> float | None:
    m = re.search(r"(\d{1,2}(?:\.\d+)?)\s*(?:%|٪|في الميه|بالميه|ف الميه)", _digits(_norm(q)))
    if m:
        return float(m.group(1))
    m = re.search(r"خصم\s*(\d{1,2})", _norm(q))
    return float(m.group(1)) if m else None


def a_advice_stagnant(c: dict) -> dict:
    """الراكد: مرتب بالأموال المحبوسة، ومع كل واحد سبب التوصية من أرقامه."""
    db, user = c["db"], c["user"]
    cars = [r for r in _cars(db, user) if _is_available(r)]
    rows, advice, total = [], [], ZERO
    for r in cars:
        days = r.get("days_in_showroom") or 0
        if days < 45:
            continue
        cost, ask = _D(r.get("real_cost")), _D(r.get("asking_price"))
        margin = (ask - cost) / cost * 100 if cost else 0
        total += cost
        if margin >= 8:
            tip = f"نزّل ٣–٥٪ (هامشها {margin:.1f}%) — الخصم هنا بيحرّك كاش من غير خسارة"
        elif margin > 0:
            tip = f"هامشها {margin:.1f}% بس — الخصم مش مكانه؛ حرّكها بتبديل أو فرع تاني"
        else:
            tip = f"سعرها أقل من تكلفتها بـ {_fmt(cost - ask)} — راجع السعر قبل أي خصم"
        rows.append(_row(r.get("display_name") or "", cost, f"قعدت {days} يوم · هامش {margin:.1f}%"))
        advice.append(f"{r.get('display_name')}: {tip}")
    # بضاعة واقفة: عندها كمية ومباعتش في ٦٠ يوم
    since = date.today() - timedelta(days=60)
    for name, pid in _products(db, c["cid"]):
        st = _item_stats(db, c["cid"], pid, days=60)
        if st["on_hand"] <= 0 or st["qty"] > 0 or not st["cost"]:
            continue
        capital = _D(st["on_hand"]) * _D(st["cost"])
        if capital < 1:
            continue
        total += capital
        rows.append(_row(name, capital, f"{st['on_hand']:,.0f} وحدة · مفيش بيع ٦٠ يوم"))
        advice.append(f"{name}: {st['on_hand']:,.0f} وحدة محبوس فيها {_fmt(capital)} — وقّف إعادة طلبه واعمل عرض على الكمية")
    if not rows:
        return {"answer": "مفيش حاجة راكدة عندك دلوقتي: مفيش عربية فوق ٤٥ يوم ولا صنف واقف ٦٠ يوم من غير بيع.",
                "value": 0, "unit": "جنيه", "source": "ملف العربيات + أرصدة المخزون + مبيعات ٦٠ يوم", "rows": []}
    rows = sorted(rows, key=lambda r: -r["value"])
    return {"answer": f"الراكد عندك محبوس فيه {_fmt(total)} في {len(rows)} حاجة — مرتب بالأموال مش بالعدد. "
                      f"أول واحد {rows[0]['label']} بـ {_fmt(rows[0]['value'])}. رأيي: " + " · ".join(advice[:3]),
            "value": _money(total), "unit": "جنيه",
            "source": "ملف العربيات (أيام في المعرض) + مخزون ومبيعات آخر ٦٠ يوم", "rows": rows[:8], "mode": "advice"}


def a_advice_discount(c: dict) -> dict:
    """سيناريو خصم: بيحسب السعر والهامش والربح قبل وبعد — ومش بينفّذ حاجة."""
    db, cid, q, f = c["db"], c["cid"], c["q"], c["f"]
    pct = _pct(q)
    if pct is None:
        return {"answer": "قول لي نسبة الخصم اللي بتفكر فيها (مثال: «لو عملت خصم ١٠٪ على تيشيرت أوفرسايز»).",
                "value": 0, "unit": "", "source": "—", "rows": [], "clarify": "الخصم كام في المية؟"}
    if pct >= 100 or pct <= 0:
        return {"answer": "النسبة لازم تكون بين ١ و٩٩٪.", "value": 0, "unit": "", "source": "—", "rows": []}
    if f.get("product_id"):
        st = _item_stats(db, cid, f["product_id"])
        price = st["price"] or st["avg_price"]
        cost = st["cost"]
        if not price:
            return {"answer": f"مفيش سعر مسجل لـ«{f['product_name']}» فمش أقدر أحسب الخصم.", "value": 0, "unit": "",
                    "source": "أسعار الأصناف", "rows": []}
        new = price * (1 - pct / 100)
        m_now, m_after = price - cost, new - cost
        pct_now = (m_now / price * 100) if price else 0
        pct_after = (m_after / new * 100) if new else 0
        monthly = float(st["per_month"] or 0)
        m_now, m_after = float(m_now), float(m_after)
        if m_after < 0:
            verdict = (f"الخصم ده بيبيع بخسارة: التكلفة {_fmt(cost)} والسعر بعد الخصم {_fmt(new)} — "
                       f"خسارة {_fmt(-m_after)} في الوحدة. متعملوش.")
        elif pct_after < 5:
            verdict = f"الهامش بعد الخصم {pct_after:.1f}% بس — ضيق جدًا، أي مصروف زيادة بياكله."
        elif monthly and monthly < 2:
            verdict = (f"الصنف ده بيتبيع {monthly:,.1f} وحدة في الشهر — الخصم مش هو المشكلة، الحركة بطيئة. "
                       f"لو نزلت السعر هتكسب {_fmt(m_after)} في الوحدة بدل {_fmt(m_now)}.")
        else:
            verdict = (f"الهامش يستحمل: بيفضل {pct_after:.1f}% بعد الخصم. لو بعت نفس الكمية ({monthly:,.1f} في الشهر) "
                       f"الربح الشهري ينزل من {_fmt(monthly * m_now)} لـ {_fmt(monthly * m_after)}.")
        return {"answer": f"«{f['product_name']}» بسعر {_fmt(price)} وخصم {pct:g}% يبقى {_fmt(new)} للوحدة. {verdict}",
                "value": _money(new), "unit": "جنيه",
                "source": "أسعار الأصناف + متوسط تكلفة الشراء + مبيعات ٩٠ يوم",
                "rows": [_row("السعر الحالي", price), _row(f"السعر بعد خصم {pct:g}%", new),
                         _row("التكلفة", cost), _row("الربح للوحدة قبل", m_now), _row("الربح للوحدة بعد", m_after),
                         _row("البيع في الشهر", monthly)], "mode": "advice"}
    cars = [r for r in _cars(db, c["user"]) if _is_available(r)]
    picked, bits, applied = _car_filter(q, cars, universe=cars)
    if applied and picked:
        r = picked[0]
        cost, ask = _D(r.get("real_cost")), _D(r.get("asking_price"))
        new = ask * (1 - pct / 100)
        m_now, m_after = ask - cost, new - cost
        days = r.get("days_in_showroom") or 0
        if m_after < 0:
            verdict = f"الخصم ده بيحوّل الربح لخسارة ({_fmt(-m_after)} في العربية). متعملوش."
        elif days < 30:
            verdict = f"العربية قعدت {days} يوم بس — بدري على خصم. استنى لحد ٤٥–٦٠ يوم."
        else:
            verdict = (f"قعدت {days} يوم وده وقت معقول للخصم: الربح ينزل من {_fmt(m_now)} لـ {_fmt(m_after)} "
                       f"مقابل تحريك {_fmt(ask)} كاش.")
        return {"answer": f"{r.get('display_name')} بسعر {_fmt(ask)} وخصم {pct:g}% يبقى {_fmt(new)}. {verdict}",
                "value": _money(new), "unit": "جنيه", "source": "ملف العربيات (سعر البيع والتكلفة الحقيقية)",
                "rows": [_row("السعر المطلوب", ask), _row(f"بعد خصم {pct:g}%", new), _row("التكلفة الحقيقية", cost),
                         _row("الربح قبل", m_now), _row("الربح بعد", m_after)], "mode": "advice"}
    m = _metrics(db, cid, date.fromisoformat(c["p"]["from"]), date.fromisoformat(c["p"]["to"]))
    if not m["sales"]:
        return {"answer": "حدّد الصنف أو العربية اللي بتفكر تخصم عليها، وأنا أحسب التأثير على هامشها.",
                "value": 0, "unit": "", "source": "—", "rows": [], "clarify": "الخصم على إيه؟"}
    after = _D(m["sales"]) * (1 - pct / 100)
    return {"answer": f"خصم {pct:g}% على كل المبيعات ({c['p']['label']} = {_fmt(m['sales'])}) يبقى {_fmt(after)} — "
                      f"ينزل {_fmt(_D(m['sales']) - after)} من الإيراد. ده على مستوى الفترة كلها؛ حدّد صنف لو عايز حساب دقيق.",
            "value": _money(after), "unit": "جنيه", "source": f"الدفتر: 4000−4100 · {c['p']['from']} → {c['p']['to']}",
            "rows": [_row("المبيعات الحالية", m["sales"]), _row(f"بعد خصم {pct:g}%", after),
                     _row("الفرق", _D(m["sales"]) - after)], "mode": "advice"}


def a_advice_decision(c: dict) -> dict:
    """قرار على وشك: شراء كمية أو رفع سعر — بيرد بأرقامه هو، وبيقول لو التاريخ مش كفاية."""
    db, cid, q, f = c["db"], c["cid"], c["q"], c["f"]
    n = _norm(q)
    count = None
    m = re.search(r"(?:اشترى|اشتري|شراء|هجيب|ناوي اجيب|زود|هزود)\s*(\d{1,4})", n) or re.search(r"(\d{1,4})\s*(?:عربيه|عربيات|قطعه|قطعة|وحده|وحدة)", n)
    if m:
        count = int(m.group(1))
    else:
        for word, val in NUM_WORDS.items():
            if re.search(r"(?:^|\s)" + word + r"(?:\s|$)", n):
                count = val
                break
    pct = _pct(q)
    if f.get("product_id"):
        st = _item_stats(db, cid, f["product_id"])
        if not st["qty"] and not st["on_hand"]:
            return {"answer": f"مفيش تاريخ بيع ولا مخزون مسجل لـ«{f['product_name']}»، فمش عندي أساس أدّيك رأي عليه. "
                              f"سعّره الأول وابيع شوية وبعدين نسأل تاني.",
                    "value": 0, "unit": "", "source": "بنود فواتير البيع + أرصدة المخزون", "rows": [], "mode": "advice"}
        if pct:
            new = st["price"] * (1 + pct / 100)
            m_now, m_after = float(st["price"] - st["cost"]), float(new - st["cost"])
            monthly = float(st["per_month"] or 0)
            return {"answer": f"«{f['product_name']}» من {_fmt(st['price'])} لـ {_fmt(new)}: الهامش يطلع من "
                              f"{_fmt(m_now)} لـ {_fmt(m_after)} للوحدة. على حركة {monthly:,.1f} وحدة/شهر الربح الشهري "
                              f"يزيد {_fmt(monthly * (m_after - m_now))} — بشرط ما تقلش الكمية اللي بتبيعها، وده مش مضمون.",
                    "value": _money(new), "unit": "جنيه",
                    "source": "أسعار الأصناف + مبيعات ٩٠ يوم",
                    "rows": [_row("السعر الحالي", st["price"]), _row(f"بعد زيادة {pct:g}%", new),
                             _row("التكلفة", st["cost"]), _row("الهامش قبل", m_now), _row("الهامش بعد", m_after),
                             _row("البيع في الشهر", monthly)], "mode": "advice"}
        if count:
            capital = _D(count) * _D(st["cost"])
            cover = (count / st["per_month"]) if st["per_month"] else None
            view = (f"لو جبت {count} وحدة بتكلفة {_fmt(capital)}، ده يغطيك {cover:.1f} شهر بحركة البيع الحالية "
                    f"({st['per_month']:,.1f} وحدة/شهر)." if cover else
                    f"لو جبت {count} وحدة بتكلفة {_fmt(capital)} — مفيش حركة بيع كفاية أحسب منها التغطية.")
            if cover and cover > 4:
                view += " التغطية طويلة؛ خد كمية أقل أو اتفق على إرجاع."
            return {"answer": f"«{f['product_name']}»: {view}", "value": _money(capital), "unit": "جنيه",
                    "source": "أرصدة المخزون + متوسط تكلفة الشراء + مبيعات ٩٠ يوم",
                    "rows": [_row("المتاح دلوقتي", st["on_hand"], raw=True), _row("البيع في الشهر", st["per_month"]),
                             _row("تكلفة الكمية", capital), _row("تغطية بالأشهر", cover or 0, raw=True)], "mode": "advice"}
        return {"answer": f"«{f['product_name']}»: عندك {st['on_hand']:,.0f} وحدة، بيتبيع {st['per_month']:,.1f} في الشهر، "
                          f"وهامشه {_fmt(_D(st['price']) - _D(st['cost']))} للوحدة. قول لي القرار إيه (تشتري كمية؟ ترفع سعر؟) وأنا أحسبه.",
                "value": _money(st["price"]), "unit": "جنيه", "source": "أرصدة المخزون + مبيعات ٩٠ يوم",
                "rows": [_row("المتاح", st["on_hand"], raw=True), _row("البيع في الشهر", st["per_month"]),
                         _row("السعر", st["price"]), _row("التكلفة", st["cost"])], "mode": "advice"}
    cars = [r for r in _cars(db, c["user"]) if _is_available(r)]
    picked, bits, applied = _car_filter(q, cars, universe=cars)
    if applied and picked:
        r = picked[0]
        cost, ask = _D(r.get("real_cost")), _D(r.get("asking_price"))
        days = r.get("days_in_showroom") or 0
        return {"answer": f"{r.get('display_name')}: تكلفتها {_fmt(cost)} وسعرها {_fmt(ask)} (هامش {_fmt(ask - cost)})، "
                          f"وقعدت {days} يوم في المعرض. "
                          + ("الحركة بطيئة — تشتري زيها بس لو السعر أحسن من كده." if days > 60 else
                             "معدل القعدة معقول؛ القرار بيتوقف على السعر اللي هتجيبها بيه."),
                "value": _money(cost), "unit": "جنيه", "source": "ملف العربيات",
                "rows": [_row("التكلفة الحقيقية", cost), _row("سعر البيع", ask), _row("الهامش", ask - cost),
                         _row("أيام في المعرض", days, raw=True)], "mode": "advice"}
    return {"answer": "قول لي القرار بالتفصيل — بتفكر تشتري كمية إيه، أو ترفع سعر إيه بنسبة كام — وأنا أرد بأرقامك.",
            "value": 0, "unit": "", "source": "—", "rows": [], "clarify": "القرار إيه بالظبط؟"}


# ------------------------------------------------------------------ آخر بيع / سبب البيع
def _last_car_sale(db: Session, cid: int):
    """آخر عربية اتباعت فعلاً: الفاتورة + العربية + التفاصيل. مش مخزون."""
    car_invoices = (select(SalesInvoiceLine.invoice_id)
                    .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                    .join(CarDetail, CarDetail.product_id == ProductVariant.product_id))
    inv = db.scalar(select(SalesInvoice)
                    .where(SalesInvoice.company_id == cid, SalesInvoice.status == "posted",
                           SalesInvoice.id.in_(car_invoices))
                    .order_by(SalesInvoice.created_at.desc(), SalesInvoice.id.desc()))
    if inv is None:
        return None, None, []
    rows = db.execute(select(Product.name, Product.id, SalesInvoiceLine.unit_price, SalesInvoiceLine.qty)
                      .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                      .join(Product, Product.id == ProductVariant.product_id)
                      .join(CarDetail, CarDetail.product_id == Product.id)
                      .where(SalesInvoiceLine.invoice_id == inv.id)).all()
    return inv, (rows[0] if rows else None), rows


def a_last_car_sold(c: dict) -> dict:
    db, cid = c["db"], c["cid"]
    inv, first, rows = _last_car_sale(db, cid)
    if inv is None:
        return {"answer": "مفيش عربية اتباعت مسجلة لحد دلوقتي.", "value": 0, "unit": "عربية",
                "source": "فواتير البيع (عربيات)", "rows": []}
    name = first[0] if first else "عربية"
    profit = None
    for v in _cars(db, c["user"]):
        if first and v.get("product_id") == first[1]:
            profit = _money(v.get("profit"))
    when = (inv.created_at or datetime.now()).strftime("%Y-%m-%d %H:%M")
    bits = [f"آخر عربية اتباعت: {name} — فاتورة {inv.number} بتاريخ {when}، بسعر {_fmt(inv.total)}"]
    if inv.customer_name:
        bits.append(f"المشتري {inv.customer_name}")
    if profit is not None and profit != 0:
        bits.append(f"الربح المحقق {_fmt(profit)}")
    rows_out = [_row("العربية", 0, name, raw=True), _row("السعر", inv.total),
                _row("الربح المحقق", profit or 0)]
    return {"answer": "، ".join(bits) + ".", "value": _money(inv.total), "unit": "جنيه",
            "source": f"فواتير البيع + ملف العربيات · {inv.number}",
            "rows": [{"label": name, "value": _money(inv.total), "note": f"{when} · {inv.customer_name or 'بدون اسم'}"}]}


def a_car_sale_reason(c: dict) -> dict:
    """سبب البيع: بيقراه من السجل. لو مش مسجّل بيقول كده بصراحة — مش بيرجع لبطاقة مخزون."""
    db, cid = c["db"], c["cid"]
    inv, first, _rows = _last_car_sale(db, cid)
    if inv is None:
        return {"answer": "مفيش عربية اتباعت مسجلة، فمفيش سبب بيع أقراه.", "value": 0, "unit": "",
                "source": "فواتير البيع (عربيات)", "rows": []}
    from app.models import CarSaleContract, CarDeal
    name = first[0] if first else "العربية"
    contract = db.scalar(select(CarSaleContract).where(CarSaleContract.sale_invoice_id == inv.id)
                         .order_by(CarSaleContract.id.desc()))
    deal = db.scalar(select(CarDeal).where(CarDeal.invoice_id == inv.id).order_by(CarDeal.id.desc()))
    found = []
    for label, text in (("ملاحظة عقد البيع", contract.note if contract else None),
                        ("سبب الخصم", deal.discount_reason if deal else None),
                        ("ملاحظة الصفقة", deal.note if deal else None),
                        ("ملاحظة الفاتورة", inv.note)):
        if text and str(text).strip():
            found.append((label, str(text).strip()))
    if not found:
        return {"answer": f"مفيش سبب مسجل لبيع {name} (فاتورة {inv.number}). السجل فيه التاريخ والسعر والمشتري، "
                          f"بس مفيش خانة سبب مكتوبة — لو تحب تسجّله، اكتبه في ملاحظة عقد البيع أو ملاحظة الصفقة "
                          f"وساعتها أقدر أقراه.",
                "value": 0, "unit": "", "source": f"عقود بيع السيارات + صفقات السيارات + {inv.number}", "rows": []}
    label, text = found[0]
    return {"answer": f"السبب المسجل لبيع {name}: «{text}» ({label} · فاتورة {inv.number}).",
            "value": 0, "unit": "", "source": f"{label} · {inv.number}",
            "rows": [_row(l, 0, tx, raw=True) for l, tx in found]}


def a_last_sale(c: dict) -> dict:
    """آخر عملية بيع على الإطلاق (عربية أو صنف)."""
    db, cid = c["db"], c["cid"]
    inv = db.scalar(select(SalesInvoice).where(SalesInvoice.company_id == cid, SalesInvoice.status == "posted")
                    .order_by(SalesInvoice.created_at.desc(), SalesInvoice.id.desc()))
    if inv is None:
        return {"answer": "مفيش فواتير بيع مسجلة لسه.", "value": 0, "unit": "جنيه",
                "source": "فواتير البيع", "rows": []}
    items = db.execute(select(Product.name, func.sum(SalesInvoiceLine.qty))
                       .join(ProductVariant, ProductVariant.id == SalesInvoiceLine.variant_id)
                       .join(Product, Product.id == ProductVariant.product_id)
                       .where(SalesInvoiceLine.invoice_id == inv.id).group_by(Product.name)).all()
    names = "، ".join(f"{r[0]} ({_money(r[1]):,.0f})" for r in items[:3])
    when = (inv.created_at or datetime.now()).strftime("%Y-%m-%d %H:%M")
    return {"answer": f"آخر بيع: فاتورة {inv.number} بتاريخ {when} بـ {_fmt(inv.total)}"
                      + (f" — {inv.customer_name}" if inv.customer_name else "")
                      + (f". الأصناف: {names}" if names else "."),
            "value": _money(inv.total), "unit": "جنيه", "source": f"فواتير البيع · {inv.number}",
            "rows": [_row(r[0], r[1], "وحدة", raw=True) for r in items[:5]]}


# ------------------------------------------------------------------ كتالوج الأسئلة
# كل مدخل: مفتاح → دالة إجابة. أي إضافة هنا بتوسّع المساعد من غير ما تلمس الباقي.
TOOLS: list[dict] = [
    {"id": "sales", "keys": ["مبيعات", "بعت كام", "البيع كام", "ايراد المبيعات", "sales"], "fn": a_sales,
     "desc": "صافي المبيعات وعدد الفواتير في فترة، أو مبيعات طريقة دفع/موظف"},
    {"id": "profit", "keys": ["ربح", "مكسب", "هامش", "profit"], "fn": a_profit,
     "desc": "الربح قبل وبعد المصاريف في فترة (من الدفتر)"},
    {"id": "sales_items", "keys": ["بعت ايه", "اي اللي اتباع", "اكتر حاجه", "اكثر صنف", "بتبيع", "الاصناف"],
     "fn": a_sales_items, "desc": "الأصناف المباعة والكميات والإيراد في فترة"},
    {"id": "sales_method", "keys": ["باي طريقه", "طرق الدفع", "طريقه الدفع", "payment"], "fn": a_sales_method,
     "desc": "المبيعات مقسومة على طرق الدفع"},
    {"id": "sales_staff", "keys": ["مين باع", "الموظفين باعوا", "كل واحد باع", "by salesman", "البائع"],
     "fn": a_sales_staff, "desc": "مبيعات كل مستخدم/بائع"},
    {"id": "sales_invoices", "keys": ["قايمه الفواتير", "كام فاتوره", "الفواتير", "فواتير"], "fn": a_sales_invoices,
     "desc": "قائمة فواتير الفترة وأكبرها"},
    {"id": "sales_returns", "keys": ["مرتجعات", "اترجع"], "fn": a_sales_returns, "desc": "مرتجعات المبيعات في فترة"},
    {"id": "purchases", "keys": ["مشتريات", "شريت", "توريد", "purchases"], "fn": a_purchases,
     "desc": "المشتريات في فترة، ومن أي مورد"},
    {"id": "purchases_items", "keys": ["اشتريت ايه", "مشتريات اصناف"], "fn": a_purchases_items,
     "desc": "الأصناف المشتراة والكميات والتكلفة"},
    {"id": "expenses", "keys": ["مصاريف", "مصروف", "صرفت", "نفقات", "expenses"], "fn": a_expenses,
     "desc": "المصاريف في فترة مقسومة على التصنيف"},
    {"id": "expenses_biggest", "keys": ["اكبر مصروف", "اغلى مصروف"], "fn": a_expenses_biggest,
     "desc": "أكبر مصروف أو بند مصاريف في فترة"},
    {"id": "treasury", "keys": ["الخزنه", "خزنه", "الدرج", "البنك", "فلوس في الخزنه", "treasury"], "fn": a_treasury,
     "desc": "أرصدة الخزينة والبنك والمحافظ دلوقتي"},
    {"id": "treasury_flow", "keys": ["دخل وخرج", "حركه الخزنه", "الوارد والصادر"], "fn": a_treasury_flow,
     "desc": "الوارد والصادر من الخزينة في فترة"},
    {"id": "wallets", "keys": ["المحافظ", "محفظه", "فودافون كاش", "wallet"], "fn": a_wallets,
     "desc": "أرصدة أرقام المحافظ"},
    {"id": "customers_owing", "keys": ["مين عليه", "مدينون", "ليه عندنا", "عليه فلوس", "عليهم فلوس"],
     "fn": a_customers_owing, "desc": "مين عليه فلوس وكام وقد إيه متأخر"},
    {"id": "customers_top", "keys": ["اكبر عميل", "اكتر عميل", "احسن عميل", "top customer"], "fn": a_customers_top,
     "desc": "أكبر العملاء في فترة"},
    {"id": "suppliers_owed", "keys": ["علينا", "للموردين", "الموردين", "مستحق للموردين"], "fn": a_suppliers_owed,
     "desc": "المستحق للموردين ولكل مورد"},
    {"id": "stock_low", "keys": ["قرب يخلص", "الحد الادني", "ناقص", "low stock"], "fn": a_stock_low,
     "desc": "أصناف عند الحد الأدنى"},
    {"id": "stock_out", "keys": ["خلص خالص", "مفيش منه", "الكميه صفر"], "fn": a_stock_out,
     "desc": "أصناف خلصت خالص"},
    {"id": "stock_item", "keys": ["كام عندي", "الكميه اللي عندي", "المخزون من"], "fn": a_stock_item,
     "desc": "كمية صنف بالاسم وسرعة بيعه"},
    {"id": "stock_value", "keys": ["قيمه المخزون", "المخزون بكام", "stock value"], "fn": a_stock_value,
     "desc": "قيمة المخزون في الدفتر"},
    {"id": "last_car_sold", "keys": ["اخر عربيه اتبيعت", "اخر عربيه اتباعت", "اخر عربية اتبيعت", "اخر عربية اتباعت",
                                     "اخر عربيه اتباعت", "اخر بيع عربيه", "اخر عربية اتبيعت", "اخر عربيه اتباعت"],
     "fn": a_last_car_sold, "desc": "آخر عربية اتباعت: التاريخ والسعر والمشتري والربح"},
    {"id": "car_sale_reason", "keys": ["ليه اتبيعت", "ليه اتباعت", "سبب البيع", "ليه اتبيع", "سبب بيع العربيه"],
     "fn": a_car_sale_reason, "desc": "سبب بيع آخر عربية من السجل — أو إنه مش مسجل"},
    {"id": "last_sale", "keys": ["اخر بيع", "اخر فاتوره", "اخر عمليه بيع", "اخر حاجه اتباعت", "اخر اللي اتباع"],
     "fn": a_last_sale, "desc": "آخر عملية بيع على الإطلاق: الفاتورة والأصناف"},
    {"id": "cars_available", "keys": ["عربيات", "عربيه", "سيارات", "سياره", "المعرض", "متاحه", "cars"],
     "fn": a_cars_available, "desc": "العربيات المتاحة، وفلترة بالموديل/الماركة/السنة/النوع"},
    {"id": "cars_aging", "keys": ["راكده", "راكد", "قاعده من فتره", "aging", "قعدت كتير"], "fn": a_cars_aging,
     "desc": "عربيات قعدت في المعرض أكتر من الحد"},
    {"id": "cars_capital", "keys": ["راس المال", "محبوس"], "fn": a_cars_capital, "desc": "رأس المال المحبوس في العربيات"},
    {"id": "cars_sold", "keys": ["عربيات اتباعت", "بعت عربيات", "مبيعات العربيات", "عربيات اتبيعت"], "fn": a_cars_sold,
     "desc": "العربيات المباعة في فترة"},
    {"id": "cars_profit", "keys": ["ربح العربيات", "ربح كل عربيه", "هامش العربيه"], "fn": a_cars_profit,
     "desc": "ربح كل عربية والربح الإجمالي"},
    {"id": "cars_reservations", "keys": ["حجوزات", "حجز", "عربون", "مقدمات"], "fn": a_cars_reservations,
     "desc": "الحجوزات الشغالة والعربون"},
    {"id": "instalments_due", "keys": ["اقساط", "تقسيط", "مستحق", "استحقاق"], "fn": a_instalments,
     "desc": "أقساط مستحقة لحد تاريخ"},
    {"id": "instalments_overdue", "keys": ["اقساط متأخره", "اقساط متأخرة", "اقساط فاتت", "متأخر", "فات ميعاده", "overdue"],
     "fn": lambda c: a_instalments(c, overdue=True), "desc": "أقساط متأخرة عن ميعادها"},
    {"id": "receivables", "keys": ["الاجل", "اجل كام", "اللي ليه عندنا"], "fn": a_receivables,
     "desc": "إجمالي الآجل على العملاء"},
    {"id": "payables", "keys": ["اللي علينا", "دائنين"], "fn": a_payables, "desc": "إجمالي المستحق للموردين"},
    {"id": "pnl", "keys": ["قائمه الدخل", "صافي الربح", "الاداء المالي", "pnl"], "fn": a_pnl,
     "desc": "قائمة الدخل للفترة"},
    {"id": "trial", "keys": ["ميزان المراجعه", "متوازن", "trial"], "fn": a_trial, "desc": "توازن ميزان المراجعة"},
    {"id": "summary", "keys": ["ملخص", "الوضع", "ازاي الشغل", "summary"], "fn": a_summary,
     "desc": "ملخص الفترة: مبيعات وربح ومصاريف"},
    {"id": "shift", "keys": ["الورديه", "الشفت", "shift"], "fn": a_shift, "desc": "حالة الوردية والمتوقع في الدرج"},
    {"id": "advice_stagnant", "keys": ["راي", "تنصحني", "رايك", "اعمل ايه", "الراكد", "بضاعه راكده", "مش بتتحرك"],
     "fn": a_advice_stagnant, "desc": "رأي في الراكد: إيه المحبوس فيه فلوس وإيه اللي تعمله", "mode": "advice"},
    {"id": "advice_discount", "keys": ["لو عملت خصم", "خصم", "اخصم", "discount"], "fn": a_advice_discount,
     "desc": "سيناريو خصم: السعر والهامش والربح قبل وبعد", "mode": "advice"},
    {"id": "advice_decision", "keys": ["ناوي", "هرفع سعر", "هزود", "هجيب", "قرار", "اشترى كمية"],
     "fn": a_advice_decision, "desc": "قرار على وشك: شراء كمية أو رفع سعر — بالأرقام", "mode": "advice"},
]

# أولوية صريحة: السؤال اللي فيه «ليه/سبب» عن بيعة يروح لسبب البيع، مش لآخر بيعة ولا للمخزون.
CAR_WORDS = ("عربيه", "عربيات", "سياره", "سيارات", "معرض")
SALE_STEMS = ("اتب", "بعت", "باعت", "بيع", "بيعت", "مبيعات", "تبيعت", "تباع")
REASON_WORDS = ("ليه", "لييه", "لية", "سبب", "لماذا", "اشمعني", "ليه؟")


def _has_word(tokens: list[str], words: tuple[str, ...], fuzzy: bool = False) -> bool:
    """كلمة موجودة؟ المطابقة حرفية افتراضيًا — «ايه» مش «ليه» بمسافة حرف واحدة،
    والخلط بينهم كان بيودّي سؤال «آخر عربية اتباعت» لسبب البيع."""
    for t in tokens:
        for w in words:
            if t == w:
                return True
            if fuzzy and len(w) >= 4 and len(t) >= 4 and _lev1(t, w):
                return True
    return False


def _has_stem(tokens: list[str]) -> bool:
    """فعل بيع أو اتباع بأي صيغة شائعة — «اتباعت/اتبيعت/اتبعت/بعت/باعت/تبيعت»."""
    return any(t.startswith("اتب") or t in SALE_STEMS or t.startswith("مبيعات") for t in tokens)


def _forced_tool(n: str) -> str | None:
    """أولوية صريحة قبل أي مطابقة: السؤال عن البيع والسبب يروح لنيته الصح، مش للمخزون.

    ده اللي كان بيوقّع «ليه اخر عربية اتبيعت»: GUARDS كانت بتمنع بطاقة المخزون،
    وأولوية بالـregex مش دقيقة كانت بتسيب السؤال من غير أداة → الرد العام.
    """
    t = n.split()
    car = _has_word(t, CAR_WORDS)
    sale = _has_stem(t)
    if _has_word(t, REASON_WORDS) and sale:
        return "car_sale_reason"
    if _has_word(t, ("اخر", "اخيره", "احدث")) and car and sale:
        return "last_car_sold"
    if _has_word(t, ("اخر", "اخيره", "احدث")) and _has_word(t, ("بيع", "فاتوره", "عمليه")):
        return "last_sale"
    if _has_word(t, ("كام", "عدد", "عندي")) and car:
        return "cars_available"
    if car and sale:
        return "car_sale_reason"
    return None


# كل أداة والكلمات اللي بتخرّجها من المنافسة — «عربية» لوحدها مش كفاية تسأل عن مخزون
GUARDS = {
    "cars_available": ("اتباع", "اتباعت", "اتبيع", "بعت", "بيع", "مبيعات", "ليه", "سبب"),
    "stock_low": ("اتباع", "اتباعت", "بعت"),
    "cars_capital": ("اتباع", "اتباعت", "اتبيع"),
}

INSTANT = {"last_car_sold", "car_sale_reason", "last_sale", "cars_available", "cars_capital", "cars_aging", "cars_sold", "cars_profit", "cars_reservations",
           "treasury", "wallets", "customers_owing", "customers_top", "suppliers_owed", "stock_low", "stock_out",
           "stock_item", "stock_value", "receivables", "payables", "trial", "shift", "instalments_due",
           "instalments_overdue", "advice_stagnant", "advice_discount", "advice_decision"}

WRITE_WORDS = ("احذف", "امسح", "الغي", "عدل ", "ضيف ", "سجل ", "نفذ", "طبق", "بيعلي", "بيع لي",
               "اعمل فاتوره", "اعمل صنف", "delete", "update", "create", "remove")
FOLLOWUPS = ("وليه", "ليه", "ازاي", "تفاصيل", "اكتر", "اشرح", "فسر", "وبعدين", "طب")


def _has_followup(n: str) -> bool:
    return any(re.search(r"(?:^|\s)" + re.escape(w) + r"(?:\s|$)", n) for w in FOLLOWUPS)


def _key_hit(q_tokens: list[str], key: str) -> int:
    """المفتاح بيتطابق لو جملته موجودة حرفيًا، أو كل كلمة فيه ليها كلمة في السؤال
    (بمسافة حرف واحدة كحد أقصى). بيرجع طول المفتاح كدرجة، أو صفر."""
    kn = _norm(key)
    if not kn:
        return 0
    if kn in " ".join(q_tokens):
        return len(kn)
    kt = kn.split()
    if len(kt) == 1 and len(kt[0]) < 4:
        return 0
    for tok in kt:
        if len(tok) < 3:
            if tok not in q_tokens:
                return 0
            continue
        if not any(_lev1(tok, qt) for qt in q_tokens if abs(len(qt) - len(tok)) <= 1):
            return 0
    return len(kn) - 1


def _score(q: str) -> tuple[list[dict], int]:
    n = _norm(q)
    q_tokens = n.split()
    scored = []
    for t in TOOLS:
        guard = GUARDS.get(t["id"])
        if guard and any(w in n for w in guard):
            continue
        best = 0
        for k in t["keys"]:
            hit = _key_hit(q_tokens, k)
            if hit > best:
                best = hit
        if best:
            scored.append((best, t))
    if not scored:
        return [], 0
    top = max(s for s, _ in scored)
    return [t for s, t in scored if s == top], top


def _filters(db: Session, cid: int, q: str) -> dict:
    f: dict[str, Any] = {}
    pid, pname = _named(q, _products(db, cid))
    if pid:
        f["product_id"], f["product_name"] = pid, pname
    mid, _ = _named(q, _methods(db, cid))
    if not mid:
        nq = _norm(q)
        for words, code in ((("كاش", "نقدي", "كاشي"), "cash"), (("فودافون", "فودا"), "vodafone_cash"),
                            (("فيزا", "بطاقه", "كارت", "card"), "card"), (("تحويل", "بنك", "bank"), "bank_transfer")):
            if any(re.search(r"(?:^|\s)(?:ب|بال)?" + re.escape(w), nq) for w in words):
                row = db.scalar(select(PaymentMethod).where(PaymentMethod.company_id == cid, PaymentMethod.code == code))
                if row is not None:
                    mid = row.id
                break
    if mid:
        f["method_id"] = mid
    sid, _ = _named(q, _staff(db))
    if sid:
        f["staff_id"] = sid
    cid2, _ = _named(q, _customers(db, cid))
    if cid2:
        f["customer_id"] = cid2
    sup, _ = _named(q, _suppliers(db, cid))
    if sup:
        f["supplier_id"] = sup
    return f


QUESTIONS = {
    "sales": "مبيعات النهاردة كام؟", "profit": "ربح الشهر ده كام؟", "sales_items": "إيه أكتر حاجة بتتبيع؟",
    "sales_method": "المبيعات بكاش كام؟", "sales_staff": "مين باع أكتر؟", "sales_invoices": "كام فاتورة النهاردة؟",
    "sales_returns": "المرتجعات كام؟", "purchases": "المشتريات الشهر ده؟", "purchases_items": "اشتريت إيه الشهر ده؟",
    "expenses": "مصاريف الشهر ده كام؟", "expenses_biggest": "أكبر مصروف الشهر ده إيه؟",
    "treasury": "فلوس الخزنة كام؟", "treasury_flow": "دخل وخرج الخزنة النهاردة؟", "wallets": "أرصدة المحافظ؟",
    "customers_owing": "مين عليه فلوس؟", "customers_top": "أكبر عميل الشهر ده؟", "suppliers_owed": "علينا كام للموردين؟",
    "stock_low": "إيه اللي قرب يخلص؟", "stock_out": "إيه اللي خلص خالص؟", "stock_item": "كام عندي من الصنف ده؟",
    "stock_value": "قيمة المخزون كام؟", "cars_available": "كام عربية متاحة في المعرض؟", "cars_aging": "عربيات راكدة؟",
    "cars_capital": "رأس المال المحبوس كام؟", "cars_sold": "بعت كام عربية الشهر ده؟", "cars_profit": "ربح العربيات كام؟",
    "cars_reservations": "الحجوزات والعربون كام؟", "instalments_due": "الأقساط المستحقة؟",
    "instalments_overdue": "الأقساط المتأخرة؟", "receivables": "الآجل عند العملاء كام؟", "payables": "اللي علينا كام؟",
    "pnl": "قائمة الدخل الشهر ده؟", "trial": "ميزان المراجعة متوازن؟", "summary": "ملخص الشهر ده؟",
    "shift": "الوردية مفتوحة؟", "advice_stagnant": "إيه رأيك في الراكد؟",
    "last_car_sold": "إيه آخر عربية اتباعت؟", "car_sale_reason": "ليه آخر عربية اتباعت؟",
    "last_sale": "إيه آخر عملية بيع؟",
    "advice_discount": "لو عملت خصم ١٠٪ على صنف؟", "advice_decision": "ناوي أشتري كمية — رأيك؟",
}


def _suggest(exclude: str | None = None, limit: int = 5) -> list[dict]:
    pool = [t for t in TOOLS if t["id"] != exclude and t.get("mode") != "advice"]
    return [{"id": t["id"], "q_ar": QUESTIONS.get(t["id"], t["keys"][0])} for t in pool[:limit]]


# ------------------------------------------------------------------ الواجهة اللي أي محرك بيتكلم بيها
class Answerer:
    """الواجهة الواحدة: بتاخد دور المستخدم + المحادثة اللي قبله، وبترجع إجابة.

    النهاردة المحرك الحتمي هو اللي بينفّذها. لو دخل موديل لغوي بعدين، بيكتب كلاس تاني
    بنفس التوقيع — وبيستخدم نفس TOOLS (الوصول للبيانات في مكان واحد) عشان الموديل
    مايلمسش قاعدة البيانات ولا يخترع رقم.
    """

    def answer(self, db: Session, user: User, q: str, history: list[dict], tz: int) -> dict:
        raise NotImplementedError


class DeterministicAnswerer(Answerer):
    def answer(self, db: Session, user: User, q: str, history: list[dict], tz: int) -> dict:
        today = (datetime.utcnow() + timedelta(minutes=max(-840, min(840, int(tz or 0))))).date()
        n = _norm(q)
        if not n:
            return {"kind": "unknown", "answer": "اكتب سؤالك الأول.", "suggestions": _suggest()}
        if any(w in n + " " for w in WRITE_WORDS):
            return {"kind": "refused", "answer": READ_ONLY_REFUSAL, "suggestions": _suggest(limit=4)}

        p = _period(q, today)
        forced = _forced_tool(n)
        if forced:
            tool_forced = next((t for t in TOOLS if t["id"] == forced), None)
            matches = [tool_forced] if tool_forced else []
        else:
            matches, _scorev = _score(q)
        last = next((h for h in reversed(history or []) if h.get("metric")), None)

        if len(matches) > 1:
            names = " ولا ".join(t["keys"][0] for t in matches[:3])
            return {"kind": "clarify", "answer": f"سؤالك ممكن يكون عن أكتر من حاجة ({names}). تحب أجاوب على إيه؟",
                    "options": [{"id": t["id"], "q_ar": QUESTIONS.get(t["id"], t["keys"][0])} for t in matches[:3]],
                    "suggestions": _suggest()}

        tool = matches[0] if matches else None
        if tool is None and re.search(r"(اللي قبله|قبله|اللي فات من السؤال)", n) and len(history or []) >= 2:
            prev = next((h for h in reversed(history[:-1]) if h.get("metric")), None)
            if prev:
                tool = next((t for t in TOOLS if t["id"] == prev.get("metric")), None)
                p = _period(prev.get("q") or "", today)
        # السؤال التكميلي («كام سعره؟» · «والمتاح منه؟») بيرجع لآخر حاجة اتكلمنا عنها.
        # بنعيد استخدام أداة آخر سؤال **ومعاها نص السؤال القديم**، لأن الفلتر (ماركة/موديل)
        # كان في السؤال الأول مش في التكميلي — من غير كده الأداة بتشتغل على سؤال فاضي وترد
        # «مش عندي إجابة» أو رقم المعرض كله.
        q_ctx = q
        if tool is None:
            if last and p["explicit"]:
                tool = next((t for t in TOOLS if t["id"] == last.get("metric")), None)
                q_ctx = f"{last.get('q') or ''} {q}".strip()
            elif last and _has_followup(n):
                tool = next((t for t in TOOLS if t["id"] == last.get("metric")), None)
                q_ctx = f"{last.get('q') or ''} {q}".strip()
                if tool and not p["explicit"]:
                    p = _period(last.get("q") or "", today)
            elif last and len(n.split()) <= 3:
                tool = next((t for t in TOOLS if t["id"] == last.get("metric")), None)
                q_ctx = f"{last.get('q') or ''} {q}".strip()
        if tool is None:
            return {"kind": "unknown",
                    "answer": "مش عندي إجابة للسؤال ده. أقدر أجاوب على المبيعات والأرباح والمصاريف والمشتريات، "
                              "الخزنة والمحافظ، العملاء والموردين، المخزون والعربيات، الآجل والأقساط، "
                              "والقوائم المالية — وكمان أدي رأي في الراكد وأي خصم أو قرار بتفكر فيه.",
                    "suggestions": _suggest(limit=6)}

        # فترة: لو السؤال مذكرش فترة، بنكمّل بفترة آخر سؤال في نفس المحادثة
        if not p["explicit"] and last:
            p = _period(last.get("q") or "", today)
            if not p["explicit"]:
                p = _period("", today)

        ctx = {"db": db, "user": user, "cid": _company(db, user), "p": p, "q": q_ctx, "tz": tz,
               "off": timedelta(minutes=max(-840, min(840, int(tz or 0)))), "f": _filters(db, _company(db, user), q_ctx)}
        try:
            out = tool["fn"](ctx)
        except Exception as exc:  # noqa: BLE001 — القراءة فشلت: بنقولها، مانخمّنش رقم
            return {"kind": "error",
                    "answer": f"حصلت مشكلة وأنا بقرا البيانات ({type(exc).__name__}) — مجاوبتش عشان ما أديش رقم غلط. جرّب تاني.",
                    "suggestions": _suggest(exclude=tool["id"])}
        last_answer = next((h.get("a") for h in reversed(history or []) if isinstance(h.get("a"), str)), None)
        if last_answer and out.get("answer") == last_answer and tool["id"] != (last or {}).get("metric"):
            return {"kind": "clarify",
                    "answer": "السؤال ده ممكن يكون عن حاجة تانية غير اللي جاوبت عليه. تحب أجاوب على إيه؟",
                    "options": [{"id": "last_car_sold", "q_ar": QUESTIONS["last_car_sold"]},
                                {"id": "car_sale_reason", "q_ar": QUESTIONS["car_sale_reason"]},
                                {"id": "cars_available", "q_ar": QUESTIONS["cars_available"]}],
                    "suggestions": _suggest(exclude=tool["id"])}
        instant = tool["id"] in INSTANT
        mode = out.get("mode") or tool.get("mode") or "answer"
        res = {"kind": "answer", "id": tool["id"], "mode": mode, "answer": out["answer"],
               "value": out.get("value"), "unit": out.get("unit"), "rows": out.get("rows") or [],
               "period": None if instant else p, "source": out.get("source"),
               "computed_at": datetime.now().isoformat(timespec="seconds"),
               "intent": {"metric": tool["id"], "period_key": p["key"]},
               "suggestions": _suggest(exclude=tool["id"])}
        if out.get("clarify"):
            res["kind"] = "clarify"
            res["clarify"] = out["clarify"]
        return res


ANSWERER: Answerer = DeterministicAnswerer()


def ask(db: Session, user: User, q: str, history: list[dict], tz: int) -> dict:
    """نقطة واحدة بيعدي منها أي سؤال — تبديل المحرك بيحصل هنا وبس."""
    return ANSWERER.answer(db, user, q, history, tz)


class ChatIn(BaseModel):
    q: str = Field(min_length=1, max_length=300)
    tz: int = 0
    history: list[dict[str, Any]] = Field(default_factory=list)


@router.get("/questions")
def questions():
    return {"questions": [{"id": t["id"], "q_ar": QUESTIONS.get(t["id"], t["keys"][0]), "q_en": t["id"]} for t in TOOLS]}


@router.get("/catalog")
def catalog():
    """وصف البيانات اللي المساعد بيقراها — اللي أي محرك (حتى موديل لغوي) بيشتغل عليها."""
    return {"count": len(TOOLS), "tools": [{"id": t["id"], "desc": t["desc"], "mode": t.get("mode", "answer")} for t in TOOLS]}


@router.post("/chat")
def chat(data: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    hist = [h for h in (data.history or []) if isinstance(h, dict)][-6:]
    return ask(db, user, data.q, hist, data.tz)


@router.get("/ask")
def ask_get(q: str = Query(min_length=1, max_length=300), tz: int = 0, db: Session = Depends(get_db),
            user: User = Depends(get_current_user)):
    return ask(db, user, q, [], tz)


@router.get("/ask/{qid}")
def ask_by_id(qid: str, tz: int = 0, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tool = next((t for t in TOOLS if t["id"] == qid), None)
    if tool is None:
        return {"kind": "unknown", "answer": "السؤال مش موجود.", "suggestions": []}
    out = ask(db, user, QUESTIONS.get(tool["id"], tool["keys"][0]), [], tz)
    out["suggestions"] = []
    return out
