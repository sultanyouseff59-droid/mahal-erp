"""ترقية البروفايل التلقائية: تنصيب على v1 بياخد v2 لوحده، والتدقيق بيسجل ليه."""
import os
import tempfile

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models import AuditLog, Base, Branch, Company
from app.models.profiles import ActivityProfile, CompanyProfileState, ProfileVersion, TenantSetting
from app.services.profiles import apply_profile, auto_apply_published, seed_profiles


@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite+pysqlite:///{path}")
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    s = S()
    c = Company(code="P1", name="Shop", currency_code="EGP")
    s.add(c)
    s.flush()
    s.add(Branch(company_id=c.id, code="HQ", name="HQ", is_headquarters=True))
    s.commit()
    seed_profiles(s)
    yield s, c
    s.close()
    engine.dispose()
    os.unlink(path)


def _flag(db, company, key="shift_close"):
    row = db.scalar(select(TenantSetting).where(TenantSetting.company_id == company.id,
                                                TenantSetting.scope == "feature",
                                                TenantSetting.key == key))
    return None if row is None else str(row.value)


def test_clothing_on_v1_is_upgraded_to_v2_automatically(db):
    s, company = db
    prof = s.scalar(select(ActivityProfile).where(ActivityProfile.key == "clothing"))
    v1 = s.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id, ProfileVersion.version == 1))
    apply_profile(s, company.id, v1.id)
    assert _flag(s, company) in ("0", "False", "false")

    done = auto_apply_published(s)
    assert done and done[0]["to"] == 2
    assert _flag(s, company) in ("1", "True", "true")
    state = s.scalar(select(CompanyProfileState).where(CompanyProfileState.company_id == company.id))
    assert s.get(ProfileVersion, state.version_id).version == 2
    log = s.scalars(select(AuditLog).where(AuditLog.action == "auto_upgrade")).all()
    assert log and log[0].after["version"] == 2 and log[0].before["version"] == 1
    # تشغيل تاني مش بيعمل حاجة
    assert auto_apply_published(s) == []


def test_cars_is_left_alone(db):
    s, company = db
    prof = s.scalar(select(ActivityProfile).where(ActivityProfile.key == "cars"))
    v1 = s.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id,
                                               ProfileVersion.version == 1))
    apply_profile(s, company.id, v1.id)
    before = _flag(s, company)
    auto_apply_published(s)
    assert _flag(s, company) == before          # مفيش v2 للسيارات، فمفيش تغيير
