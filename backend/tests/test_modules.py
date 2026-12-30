"""The module layer: the catalog, per-company switching, the activity log and data safety.

These tests build their own throw-away SQLite database, so they never touch the demo shop data.
"""
import os
import tempfile

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.module_registry import MODULES, catalog, route_owner
from app.models import AuditLog, Base, Branch, Company, CompanyModule, Module, User
from app.services.modules import is_enabled, library, set_enabled, sync_catalog


@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite+pysqlite:///{path}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    s = Session()
    s.add(Company(code="T1", name="Test shop", currency_code="EGP"))
    s.flush()
    s.add(Branch(company_id=1, code="HQ", name="HQ", is_headquarters=True))
    s.add(User(username="admin", email="a@b.c", full_name="Admin", hashed_password="x", is_superuser=True))
    s.flush()
    sync_catalog(s)
    s.commit()
    yield s
    s.close()
    engine.dispose()
    os.unlink(path)


def test_catalog_is_seeded_once_and_refreshable(db):
    sync_catalog(db)
    db.commit()
    keys = [m.key for m in db.scalars(select(Module))]
    assert keys.count("clothing") == 1
    assert set(keys) == set(MODULES)


def test_new_module_starts_disabled(db):
    rows = library(db)
    assert rows, "the library must not be empty"
    assert all(r["enabled"] is False for r in rows)


def test_enable_then_disable_writes_the_activity_log(db):
    user = db.scalar(select(User))
    set_enabled(db, "clothing", True, user)
    db.commit()
    assert is_enabled(db, "clothing") is True
    set_enabled(db, "clothing", False, user)
    db.commit()
    assert is_enabled(db, "clothing") is False
    actions = [a.action for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]
    assert actions == ["module.enable", "module.disable"]
    row = db.scalar(select(AuditLog).order_by(AuditLog.id))
    assert row.entity == "module" and row.entity_id == "clothing" and row.username == "admin"


def test_disabling_keeps_the_row_and_its_timestamps(db):
    user = db.scalar(select(User))
    set_enabled(db, "clothing", True, user)
    db.commit()
    set_enabled(db, "clothing", False, user)
    db.commit()
    row = db.scalar(select(CompanyModule).where(CompanyModule.module_key == "clothing"))
    assert row is not None, "deactivation must never delete the activation row"
    assert row.enabled_at is not None and row.disabled_at is not None
    assert row.enabled is False


def test_switching_twice_the_same_way_does_not_double_log(db):
    user = db.scalar(select(User))
    set_enabled(db, "clothing", True, user)
    set_enabled(db, "clothing", True, user)
    db.commit()
    assert len(list(db.scalars(select(AuditLog)))) == 1


def test_route_owner_claims_module_routes_only():
    assert route_owner("/clothing/matrix") == "clothing"
    assert route_owner("/clothing") == "clothing"
    # core routes belong to no module, so they can never be switched off
    for core in ("/sales", "/inventory/stock", "/accounting/journal", "/treasury/movements", "/modules"):
        assert route_owner(core) is None


def test_unknown_module_cannot_be_switched(db):
    with pytest.raises(KeyError):
        set_enabled(db, "no-such-module", True, None)


def test_catalog_entries_carry_a_real_description_and_functions():
    for row in catalog():
        assert row["name_ar"] and row["name_en"]
        assert row.get("description_ar")
        assert row.get("functions_ar"), f"{row['key']} must list what it actually does"
        assert row.get("frontend"), f"{row['key']} must point at a real screen"
