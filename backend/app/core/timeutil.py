from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, text


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes even for timezone-aware columns; treat them as UTC."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def business_date():
    """The date a document belongs to on the shop's own clock.

    Timestamps are stored in UTC, but a sale rung up at 00:30 belongs to that day for the shop, not
    to the day before. The app runs on the shop's own computer, so the local date is the business
    date, and the home screen, the reports and the income statement all group by the same day.
    """
    return datetime.now().date()


MAX_TZ_MINUTES = 840


def tz_offset(tz_minutes: int | None = None) -> timedelta:
    """The shop's UTC offset.

    Nothing given means this computer's own clock: the app runs on the shop's own machine, so that is
    the shop's day. The screens pass the viewer's own offset in minutes (the same number the home
    dashboard takes), so anyone looking from another clock still sees his own day.
    """
    if tz_minutes is None:
        return datetime.now().astimezone().utcoffset() or timedelta(0)
    return timedelta(minutes=max(-MAX_TZ_MINUTES, min(MAX_TZ_MINUTES, int(tz_minutes))))


def shop_now(off: timedelta, now: datetime | None = None) -> datetime:
    """The shop's wall clock, naive."""
    base = now or utcnow()
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.replace(tzinfo=None) + off


def shop_today(off: timedelta, now: datetime | None = None) -> date:
    """The shop's calendar day. At 01:00 in Cairo this is the new day even though UTC still says yesterday."""
    return shop_now(off, now).date()


def shop_day_start(day: date, off: timedelta) -> datetime:
    """The UTC instant the shop's day begins, naive, the form stored timestamps are compared in."""
    return datetime(day.year, day.month, day.day) - off


def shop_day_start_aware(day: date, off: timedelta) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - off


def shop_day_expr(db, col, off: timedelta):
    """SQL: the shop's calendar day of a stored UTC timestamp, so a day bucket never splits at UTC midnight."""
    minutes = int(off.total_seconds() // 60)
    if db.get_bind().dialect.name == "postgresql":
        return func.date(func.timezone("UTC", col) + text(f"interval '{minutes} minutes'"))
    return func.date(col, f"{minutes:+d} minutes")
