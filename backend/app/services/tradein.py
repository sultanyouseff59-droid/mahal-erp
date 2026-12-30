"""تسوية الاستبدال: قيمة عربية العميل اللي بتقفل فاتورة البيع.

الفاتورة بتحمّل العميل ثمن عربية المعرض كله (مدين ١٢٠٠)، وقيمة عربية العميل بتتسجل
تسوية عليه في قيد cars_tradein (دائن ١٢٠٠). فالرقم اللي بيقفل الفاتورة هو
car_tradeins.amount بتاع نفس الفاتورة — من هنا كل الشاشات (الآجل، ملف العميل،
الفاتورة المطبوعة، قايمة الفواتير) بتقرا نفس الرقم، عشان محدش يوري العميل
مديون بفلوس عربيته هو اللي دفعها.
"""
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def settled_map(db: Session, invoice_ids: list[int]) -> dict[int, Decimal]:
    """قيمة الاستبدال لكل فاتورة بيع — فاتورة واحدة لكل صفقة استبدال."""
    from app.models import CarTradeIn
    ids = [i for i in (invoice_ids or []) if i]
    if not ids:
        return {}
    out: dict[int, Decimal] = {}
    for iid, amount in db.execute(
            select(CarTradeIn.sale_invoice_id, func.coalesce(func.sum(CarTradeIn.amount), 0))
            .where(CarTradeIn.sale_invoice_id.in_(ids))
            .group_by(CarTradeIn.sale_invoice_id)).all():
        value = Decimal(str(amount or 0))
        if value > 0:
            out[int(iid)] = value
    return out


def settled_for(db: Session, invoice_id: int) -> Decimal:
    return settled_map(db, [invoice_id]).get(invoice_id, Decimal(0))
