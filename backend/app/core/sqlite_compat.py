"""SQLite support for the single-user desktop edition. The migrations use PostgreSQL's now() as a
column default; SQLite has no such function, so every SQLite connection gets one. In production
mode SQLite also enforces foreign keys and uses a write-ahead log (safer on crash)."""
import os
from datetime import datetime, timezone

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.core.config import settings


@event.listens_for(Engine, "connect")
def _sqlite_connect(dbapi_conn, _record):
    if dbapi_conn.__class__.__module__.split(".")[0] != "sqlite3":
        return
    dbapi_conn.create_function("now", 0, lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f"))
    if settings.is_production or os.environ.get("MAM_SQLITE_STRICT"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()


# SQLite has no time zones: DateTime(timezone=True) columns come back naive, which the browser would read
# as local time (wrong by the UTC offset). Everything is stored as UTC, so mark those columns as UTC on read.
from sqlalchemy import types as _t
from sqlalchemy.dialects.sqlite import DATETIME as _SQLITE_DATETIME
from sqlalchemy.dialects.sqlite.base import SQLiteDialect as _SQLiteDialect


class _UtcDateTime(_SQLITE_DATETIME):
    def result_processor(self, dialect, coltype):
        inner = super().result_processor(dialect, coltype)
        if not self.timezone:
            return inner

        def proc(value):
            v = inner(value) if inner else value
            return v.replace(tzinfo=timezone.utc) if v is not None and v.tzinfo is None else v
        return proc


from sqlalchemy.dialects.sqlite.pysqlite import SQLiteDialect_pysqlite as _Pysqlite

for _d in (_SQLiteDialect, _Pysqlite):
    _d.colspecs = {**_d.colspecs, _t.DateTime: _UtcDateTime}
