import os
import re

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.core import sqlite_compat  # noqa: F401  (adds now() to SQLite connections)
from app.models import Base  # importing app.models registers every table on Base.metadata

config = context.config
# A URL set programmatically (tests) wins; otherwise use the application settings.
if not config.get_main_option("sqlalchemy.url"):
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
target_metadata = Base.metadata


def _drop_stale_version_rows(connection) -> None:
    """Older builds stamped a bare '0039' next to the real revision ids. Alembic then sees two
    heads and refuses to upgrade, which would stop an update on a shop's machine. Prune any row
    that is not a revision this code actually ships, then let the normal upgrade run."""
    try:
        rows = connection.exec_driver_sql("select version_num from alembic_version").fetchall()
    except Exception:
        return
    if not rows:
        return
    known = set()
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for f in os.listdir(os.path.join(here, "alembic", "versions")):
        if not f.endswith(".py"):
            continue
        try:
            txt = open(os.path.join(here, "alembic", "versions", f), encoding="utf-8").read()
        except OSError:
            continue
        m = re.search(r'^revision\s*=\s*["\']([^"\']+)["\']', txt, re.M)
        if m:
            known.add(m.group(1))
    if not known:
        return
    stale = [r[0] for r in rows if r[0] not in known]
    for v in stale:
        connection.exec_driver_sql("delete from alembic_version where version_num = ?" if connection.dialect.name == "sqlite"
                                   else "delete from alembic_version where version_num = %s", (v,))
    if stale:
        connection.commit()


def run_migrations_offline() -> None:
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=target_metadata,
                      literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:   # SQLite rebuilds a table for some ALTERs; that needs foreign keys off (checked again after)
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        _drop_stale_version_rows(connection)
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()
        if sqlite:
            bad = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise RuntimeError(f"Migration left broken foreign-key references: {bad[:5]}")
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
