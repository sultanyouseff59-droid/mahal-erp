"""قواعد ترحيل معرض السيارات: العربون، عقد البيع بالتريد-إن والتقسيط، التكلفة، العمولة، القسط.

كل دالة بتبني سطور قيد واحد، والترحيل نفسه بيمشي على `post_entry` — نفس محرك اليومية اللي كل
المستندات بتمشي عليه. يعني مفيش قيد يدوي: الشاشة بتنادي القاعدة دي على الحدث، والقاعدة بترحّل.

الأكواد من شجرة السيارات (draft لحد توقيع المحاسب):
  1000 خزينة · 1210 أقساط مستحقة · 1215 فوايد غير مكتسبة · 1300 مخزون · 1320 عربيات مستعملة
  2200 مقدمات حجز · 2300 عمولات مستحقة · 4000 مبيعات · 4290 فرق استبدال (ربح) · 4300 فوايد تقسيط
  4900 غرامات وإلغاءات · 5000 تكلفة المبيعات · 6390 فرق استبدال (خسارة) · 6600 عمولات

ملاحظة محاسبية مقصودة: الجمارك والشحن والإصلاح بتتحمّل على تكلفة العربية (أصل) وقت الشراء،
فمفيش حساب مصروف للتكاليف الرأسمالية في الشجرة — التكلفة اللي بتتنقل لـ5000 هي التكلفة الكاملة.
"""
from decimal import Decimal

from app.services.ledger import Line, money

CASH = "1000"
INSTALLMENTS = "1210"
UNEARNED_INTEREST = "1215"
INVENTORY = "1300"
USED_STOCK = "1320"
DEPOSITS = "2200"
COMMISSIONS_PAYABLE = "2300"
SALES = "4000"
TRADEIN_GAIN = "4290"
INTEREST = "4300"
PENALTIES = "4900"
COGS = "5000"
TRADEIN_LOSS = "6390"
COMMISSION = "6600"


def reservation(deposit) -> list[Line]:
    """عربون محصّل قبل العقد: التزام علينا، مش إيراد."""
    amount = money(deposit)
    return [Line(CASH, debit=amount, memo="عربون حجز"),
            Line(DEPOSITS, credit=amount, memo="عربون حجز")]


def reservation_cancelled(deposit, penalty=None) -> list[Line]:
    """إلغاء الحجز: الالتزام بيتقفل، والغرامة (لو فيه) إيراد آخر مش إيراد مبيعات."""
    amount = money(deposit)
    kept = money(penalty or 0)
    lines = [Line(DEPOSITS, debit=amount, memo="إلغاء حجز")]
    if kept:
        lines.append(Line(PENALTIES, credit=kept, memo="غرامة إلغاء"))
    if amount - kept > 0:
        lines.append(Line(CASH, credit=amount - kept, memo="رد العربون"))
    return lines


def contract(*, sale_price, deposit, tradein_agreed, tradein_fair, down_payment,
             financed_principal, interest) -> list[Line]:
    """عقد البيع: الإيراد كامل، المخزون المستعمل بقيمته العادلة، وفرق الاستبدال خسارة/ربح،
    والفوايد غير المكتسبة التزام مقابل (1215)."""
    sale = money(sale_price)
    dep = money(deposit)
    agreed = money(tradein_agreed)
    fair = money(tradein_fair)
    down = money(down_payment)
    principal = money(financed_principal)
    intr = money(interest)
    lines = [
        Line(DEPOSITS, debit=dep, memo="إقفال عربون الحجز"),
        Line(USED_STOCK, debit=fair, memo="عربية العميل بقيمتها العادلة"),
        Line(CASH, debit=down, memo="مقدم نقدي"),
        Line(INSTALLMENTS, debit=principal + intr, memo="أقساط مستحقة (أصل + فوايد)"),
        Line(SALES, credit=sale, memo="عقد بيع عربية"),
        Line(UNEARNED_INTEREST, credit=intr, memo="فوايد غير مكتسبة"),
    ]
    diff = agreed - fair
    if diff > 0:
        lines.append(Line(TRADEIN_LOSS, debit=diff, memo="فرق الاستبدال (اتفاق أعلى من القيمة العادلة)"))
    elif diff < 0:
        lines.append(Line(TRADEIN_GAIN, credit=-diff, memo="فرق الاستبدال (اتفاق أقل من القيمة العادلة)"))
    return lines


def cost_of_sold(full_cost) -> list[Line]:
    """التكلفة الكاملة (شراء + جمارك + شحن + إصلاح) من المخزون لتكلفة المبيعات."""
    amount = money(full_cost)
    return [Line(COGS, debit=amount, memo="تكلفة العربية المباعة"),
            Line(INVENTORY, credit=amount, memo="تكلفة العربية المباعة")]


def commission(amount) -> list[Line]:
    """عمولة السمسار مصروف وقت العقد، ومستحقة للمدفوعات لحد ما تتدفع."""
    value = money(amount)
    return [Line(COMMISSION, debit=value, memo="عمولة سمسار"),
            Line(COMMISSIONS_PAYABLE, credit=value, memo="عمولة سمسار")]


def installment_paid(*, cash, interest_part, receivable: str = INSTALLMENTS,
                     customer_id: int | None = None) -> list[Line]:
    """قسط محصّل: النقد بيقلل المديونية (حساب الأقساط 1210 أو حساب العميل 1200 حسب اللي
    اتفتحت عليه الخطة)، وبنفس الوقت بنكتسب جزء من الفوايد من 1215 لإيراد 4300."""
    paid = money(cash)
    intr = money(interest_part)
    lines = [Line(CASH, debit=paid, memo="قسط محصّل"),
             Line(receivable, credit=paid, memo="تخفيض الأقساط", customer_id=customer_id)]
    if intr > 0:
        lines.append(Line(UNEARNED_INTEREST, debit=intr, memo="اكتساب فوايد"))
        lines.append(Line(INTEREST, credit=intr, memo="إيراد فوايد تقسيط"))
    return lines


INTEREST_METHOD_KEY = "interest_method"     # straight_line (الافتراضي) أو effective


def interest_method(db, company_id: int) -> str:
    """طريقة تثبيت الفوايد: التساوي هو الافتراضي، والفايدة الفعلية خيار في الإعدادات."""
    from app.models import AppSetting
    row = db.get(AppSetting, INTEREST_METHOD_KEY)
    value = (row.value or "").strip() if row else ""
    return value if value in ("straight_line", "effective") else "straight_line"


def monthly_interest(total_interest, months: int) -> Decimal:
    """الفايدة بتتوزع على الشهور بالتساوي — الافتراضي المعتمد."""
    if months <= 0:
        return Decimal("0.00")
    return money(Decimal(str(total_interest)) / months)


def interest_schedule(principal, total_interest, months: int, method: str = "straight_line") -> list[Decimal]:
    """جدول الفوايد لكل شهر. التساوي: نفس المبلغ كل شهر. الفايدة الفعلية: على الرصيد المتناقص
    بمعدل ثابت، والإجمالي بيفضل نفسه (36,000 في السيناريو)."""
    principal = Decimal(str(principal))
    total = Decimal(str(total_interest))
    if months <= 0:
        return []
    if method != "effective" or total <= 0 or principal <= 0:
        per = money(total / months)
        return [per] * (months - 1) + [money(total - per * (months - 1))]
    payment = (principal + total) / months
    lo, hi = Decimal("0"), Decimal("1")
    for _ in range(200):
        mid = (lo + hi) / 2
        if mid == 0:
            lo = Decimal("0.0000001")
            continue
        pv = payment * (1 - (1 + mid) ** -months) / mid
        if pv > principal:
            lo = mid
        else:
            hi = mid
    rate = (lo + hi) / 2
    out: list[Decimal] = []
    balance = principal
    accrued = Decimal("0")
    for i in range(months):
        part = money(balance * rate) if i < months - 1 else money(total - accrued)
        out.append(part)
        accrued += part
        balance -= (payment - part)
    return out
