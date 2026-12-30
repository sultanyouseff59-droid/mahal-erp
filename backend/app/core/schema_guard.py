"""Bring an older database forward automatically when the app opens it.

His install has to survive an update whose models are newer than the database it opens. Before this
guard, a model column the database did not have (customers.opening_balance) surfaced as a raw
sqlite3 error in the exit backup. The guard compares every model against the real schema and adds
what is missing - tables, columns and indexes - inside one transaction, and logs every change.

Rules: never drop or rename anything, never touch data, add columns with a safe default so existing
rows stay valid, and never raise: a guard failure is logged and the app still starts.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateIndex, CreateTable

from app.models.base import Base

log = logging.getLogger("mam.schema")


def _default_sql(col) -> str:
    """A safe SQL default for a column that existing rows must satisfy.

    A nullable column gets no default at all: the existing rows take NULL, which is the honest
    value. Giving it '' or 0 instead would fill every old row with a value it never had, and would
    also break a unique index added afterwards (all the old rows would collide on the same '')."""
    if col.nullable:
        return ""
    if col.server_default is not None:
        try:
            return " DEFAULT " + str(col.server_default.arg)
        except Exception:
            pass
    if col.default is not None and getattr(col.default, "is_scalar", False):
        try:
            v = col.default.arg
            v = v() if callable(v) else v
            if isinstance(v, bool):
                return " DEFAULT %d" % (1 if v else 0)
            if isinstance(v, (int, float, Decimal)):
                return " DEFAULT %s" % v
            if isinstance(v, (datetime, date)):
                return " DEFAULT '%s'" % v.isoformat()
            return " DEFAULT '%s'" % str(v).replace("'", "''")
        except Exception:
            pass
    try:
        py = col.type.python_type
    except Exception:
        py = None
    if py in (int, float, Decimal, bool):
        return " DEFAULT 0"
    if py is str:
        return " DEFAULT ''"
    return ""


def _sql_type(col) -> str:
    try:
        return col.type.compile(dialect=_engine_dialect[0])
    except Exception:
        return str(col.type)


_engine_dialect: list = [None]


def ensure_schema(engine) -> dict:
    """Add anything the models need that the database does not have. Returns what was changed."""
    _engine_dialect[0] = engine.dialect
    changed = {"tables": [], "columns": [], "indexes": [], "errors": []}
    try:
        insp = inspect(engine)
        have_tables = set(insp.get_table_names())
    except Exception as exc:  # never block startup
        log.warning("schema guard skipped: %s", exc)
        changed["errors"].append(str(exc))
        return changed
    if "alembic_version" not in have_tables:
        # A brand new database file: the migrations build it from nothing. The guard's job is only
        # to bring an ALREADY INSTALLED database forward, never to race the first-run migrations.
        return changed

    for table in Base.metadata.sorted_tables:
        try:
            if table.name not in have_tables:
                with engine.begin() as conn:
                    conn.execute(CreateTable(table, if_not_exists=True))
                changed["tables"].append(table.name)
                log.warning("schema guard: created table %s", table.name)
                continue
            have_cols = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have_cols:
                    continue
                ddl = 'ALTER TABLE "%s" ADD COLUMN "%s" %s%s' % (
                    table.name, col.name, _sql_type(col), _default_sql(col))
                with engine.begin() as conn:
                    conn.execute(text(ddl))
                changed["columns"].append("%s.%s" % (table.name, col.name))
                log.warning("schema guard: added column %s.%s", table.name, col.name)
            # بعض قواعد العميل بترمي هنا (فهرس تعبيري/جدول غريب) — ما نوقفش البرنامج عشانها،
            # بنسجل اسم الجدول اللي وقع ونكمّل.
            try:
                have_idx = {i["name"] for i in insp.get_indexes(table.name)}
            except Exception as exc:
                log.warning("schema guard: get_indexes failed on table %s: %s", table.name, exc)
                changed["errors"].append(f"{table.name}: {exc}")
                have_idx = set()
            # SQLite's inspector cannot reflect an expression index (uq_product_variants_combo), so it
            # reported it missing on every start; read the real names from the catalog as well
            try:
                with engine.connect() as conn:
                    have_idx |= {r[0] for r in conn.exec_driver_sql(
                        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=?", (table.name,))}
            except Exception:
                pass
            for idx in table.indexes:
                if idx.name in have_idx:
                    continue
                with engine.begin() as conn:
                    conn.execute(CreateIndex(idx, if_not_exists=True))
                changed["indexes"].append(idx.name)
                log.warning("schema guard: created index %s on %s", idx.name, table.name)
        except Exception as exc:
            log.warning("schema guard could not bring %s forward: %s", table.name, exc)
            changed["errors"].append("%s: %s" % (table.name, exc))
    return changed
