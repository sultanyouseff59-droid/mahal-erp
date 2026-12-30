"""Fiscal periods: one year (January to December) split into twelve monthly periods.

The year is created on first use, so an install that upgrades keeps working without a migration
step and without a screen visit. A closed period refuses new entries in the ledger engine.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.gl import FiscalPeriod, FiscalYear


def seed_year(db: Session, company_id: int, year: int | None = None) -> FiscalYear:
    """Idempotent: creates the fiscal year and its twelve periods if they are not there yet."""
    year = year or date.today().year
    fy = db.scalar(select(FiscalYear).where(FiscalYear.company_id == company_id, FiscalYear.name == str(year)))
    if fy is None:
        fy = FiscalYear(company_id=company_id, name=str(year), starts_on=date(year, 1, 1),
                        ends_on=date(year, 12, 31), status="open")
        db.add(fy)
        db.flush()
    have = {p.month for p in db.scalars(select(FiscalPeriod).where(FiscalPeriod.year_id == fy.id)).all()}
    for m in range(1, 13):
        if m in have:
            continue
        start = date(year, m, 1)
        end = date(year + 1, 1, 1) if m == 12 else date(year, m + 1, 1)
        db.add(FiscalPeriod(company_id=company_id, year_id=fy.id, month=m, starts_on=start,
                            ends_on=date.fromordinal(end.toordinal() - 1), status="open"))
    db.flush()
    return fy


def period_for(db: Session, company_id: int, day: date) -> FiscalPeriod | None:
    return db.scalar(select(FiscalPeriod).where(FiscalPeriod.company_id == company_id,
                                                FiscalPeriod.starts_on <= day,
                                                FiscalPeriod.ends_on >= day))
