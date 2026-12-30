"""تقرير للقراءة بس: فواتير بيع بإجمالي صفر ومن غير سطور.

مبيمسحش ومبيعدّلش أي حاجة. بيطبع لكل فاتورة: الرقم، التاريخ، العميل، اللي أنشأها، وهل ليها
دفعة أو قيد محاسبي أو حركة مخزون مرتبطة — عشان المالك يقرر.

    python -m scripts.report_empty_invoices
    python -m scripts.report_empty_invoices --csv /tmp/empty-invoices.csv
"""
import csv
import sys
from decimal import Decimal

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models import (JournalEntry, SalesInvoice, SalesInvoiceLine, SalesPayment,
                        StockMove, User)


def main(csv_path: str | None) -> int:
    db = SessionLocal()
    try:
        rows = db.scalars(select(SalesInvoice).order_by(SalesInvoice.id)).all()
        found = []
        for inv in rows:
            lines = db.scalar(select(func.count(SalesInvoiceLine.id))
                              .where(SalesInvoiceLine.invoice_id == inv.id)) or 0
            if lines or Decimal(inv.total or 0) != 0:
                continue
            moves = db.scalar(select(func.count(StockMove.id))
                              .join(SalesInvoiceLine, SalesInvoiceLine.move_id == StockMove.id)
                              .where(SalesInvoiceLine.invoice_id == inv.id)) or 0
            pays = db.scalar(select(func.count(SalesPayment.id))
                             .where(SalesPayment.invoice_id == inv.id)) or 0
            journal = db.scalar(select(func.count(JournalEntry.id)).where(
                JournalEntry.source_type == "sales_invoice",
                JournalEntry.source_id == inv.id)) or 0
            who = db.get(User, inv.created_by_id) if inv.created_by_id else None
            found.append({"number": inv.number, "id": inv.id, "created_at": str(inv.created_at),
                          "status": inv.status, "customer": inv.customer_name or "",
                          "created_by": (who.username if who else ""),
                          "payments": pays, "journal_entries": journal, "stock_moves": moves})

        print(f"فواتير بإجمالي صفر ومن غير سطور: {len(found)}")
        for r in found:
            print(f"  {r['number']} | {r['created_at']} | {r['status']} | عميل: {r['customer'] or '—'} "
                  f"| أنشأها: {r['created_by'] or '—'} | دفعات: {r['payments']} "
                  f"| قيود: {r['journal_entries']} | حركات مخزون: {r['stock_moves']}")
        if csv_path:
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as fh:
                cols = list(found[0].keys()) if found else ["number", "id", "created_at", "status",
                                                            "customer", "created_by", "payments",
                                                            "journal_entries", "stock_moves"]
                w = csv.DictWriter(fh, fieldnames=cols)
                w.writeheader()
                w.writerows(found)
            print(f"CSV: {csv_path}")
        print("تقرير بس — مفيش أي تعديل على البيانات.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    args = sys.argv[1:]
    path = args[args.index("--csv") + 1] if "--csv" in args else None
    sys.exit(main(path))
