"""حقول فورم الصنف بتيجي من تعريف النشاط، والقيم بتتحفظ في جدول السمات + العمود القديم.

الاختبارات دي بتغطي اللي طلبه بالاسم:
(أ) صنف أثاث بياخد خامة/تشطيب/مدة تسليم، (ب) نفس الصنف لما النوع يبقى ملابس الحقول بتتغير والقيم
القديمة بتفضل، (ج) قيمة مش من النوع الحالي بتترفض، (د) إجباري ناقص بيترفض، (هـ) العمود القديم لسه بيتكتب.
"""
import os
import tempfile

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api import industry as api
from app.models import Base, Brand, Company, CustomFieldValue, Product, User
from app.services import industry as ind


def _set_type(payload, _req, db, user):
    """تبديل النشاط في التستات من الخدمة مباشرة.

    نقطة الـAPI (`api.set_type`) بقت ترفض أي تغيير بعد أول اختيار (409) — ده قرار المنتج:
    النوع بيتحدد مرة واحدة. اللي التستات بتتحقق منه هو إن التبديل ما بيضيّعش بيانات،
    وده سلوك الخدمة نفسها، فالنداء بقى عليها.
    """
    ind.choose_type(db, payload["key"], user)
    db.commit()



@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite+pysqlite:///{path}")
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    s = S()
    company = Company(code="S1", name="Shop", currency_code="EGP")
    s.add(company)
    s.flush()
    s.add(Brand(company_id=company.id, code="B1", name="Brand"))
    s.add(User(username="owner", email="o@x.y", full_name="Owner", hashed_password="x", is_superuser=True))
    s.commit()
    yield s
    s.close()
    # ويندوز: SQLite لسه ماسك الملف بعد إغلاق الجلسة، فالحذف بيفشل بـWinError 32.
    # dispose() بيقفل الاتصال فعلاً، والـtry/except بيمنع فشل التنضيف من إسقاط التست.
    engine.dispose()
    try:
        os.unlink(path)
    except OSError:
        pass


def _user(db):
    return db.scalar(select(User).limit(1))


def _product(db, name="صنف تجربة", code="P1"):
    company = db.scalar(select(Company).limit(1))
    brand = db.scalar(select(Brand).limit(1))
    p = Product(company_id=company.id, brand_id=brand.id, code=code, name=name)
    db.add(p)
    db.commit()
    return p


def _keys(db):
    return [f["key"] for f in ind.bundle(db)["fields"]]


def test_furniture_fields_come_from_the_config(db):
    _set_type({"key": "furniture"}, None, db, _user(db))
    assert _keys(db) == ["material", "finish", "delivery_days"]
    defs = {f["key"]: f for f in ind.bundle(db)["fields"]}
    assert defs["delivery_days"]["type"] == "number"
    assert defs["material"]["required"] is True

    p = _product(db)
    api.put_values("item", p.id, {"values": {"material": "خشب زان", "finish": "لاكي",
                                             "delivery_days": 21}}, None, db, _user(db))
    got = api.get_values("item", p.id, db, _user(db))["values"]
    assert got == {"material": "خشب زان", "finish": "لاكي", "delivery_days": 21}


def test_switching_the_type_changes_the_form_and_keeps_the_values(db):
    _set_type({"key": "furniture"}, None, db, _user(db))
    p = _product(db)
    api.put_values("item", p.id, {"values": {"material": "خشب زان", "finish": "لاكي"}}, None, db, _user(db))

    _set_type({"key": "clothing"}, None, db, _user(db))
    assert _keys(db) == ["season", "fabric", "department"]      # الفورم اتغير
    # القيمة القديمة لسه في القاعدة
    row = db.scalar(select(CustomFieldValue).where(CustomFieldValue.field_key == "material"))
    assert row is not None and row.value_text == "خشب زان"
    # وحقل النوع الجديد بيتحفظ جنبها
    api.put_values("item", p.id, {"values": {"season": "صيفي"}}, None, db, _user(db))
    assert api.get_values("item", p.id, db, _user(db))["values"]["season"] == "صيفي"

    # ورجوع النوع بيرجّع القيمة القديمة زي ما هي
    _set_type({"key": "furniture"}, None, db, _user(db))
    assert api.get_values("item", p.id, db, _user(db))["values"]["material"] == "خشب زان"


def test_a_value_from_another_type_is_refused(db):
    _set_type({"key": "furniture"}, None, db, _user(db))
    p = _product(db)
    with pytest.raises(HTTPException) as e:
        api.put_values("item", p.id, {"values": {"imei": "356789012345678"}}, None, db, _user(db))
    assert e.value.status_code == 400


def test_a_missing_required_field_is_refused(db):
    _set_type({"key": "furniture"}, None, db, _user(db))
    p = _product(db)
    with pytest.raises(HTTPException) as e:
        api.put_values("item", p.id, {"values": {"finish": "لاكي"}}, None, db, _user(db))
    assert e.value.status_code == 400
    assert "الخامة" in str(e.value.detail)          # الرسالة بتقول الناقص بالعربي
    # ولما تتملى، الحفظ بيمشي
    api.put_values("item", p.id, {"values": {"material": "خشب موسكي"}}, None, db, _user(db))


def test_a_number_field_refuses_text(db):
    _set_type({"key": "furniture"}, None, db, _user(db))
    p = _product(db)
    with pytest.raises(HTTPException) as e:
        api.put_values("item", p.id, {"values": {"material": "خشب", "delivery_days": "أسبوعين"}},
                       None, db, _user(db))
    assert e.value.status_code == 400
    assert "مدة التسليم" in str(e.value.detail)


def test_the_old_column_is_still_written(db):
    """أثناء الترحيل القيمة بتتكتب في جدول السمات وفي العمود القديم، فالتقارير القديمة مابتتكسرش."""
    _set_type({"key": "furniture"}, None, db, _user(db))
    p = _product(db)
    api.put_values("item", p.id, {"values": {"material": "خشب بلوط"}}, None, db, _user(db))
    db.refresh(p)
    assert p.material == "خشب بلوط"
    row = db.scalar(select(CustomFieldValue).where(CustomFieldValue.field_key == "material"))
    assert row is not None and row.value_text == "خشب بلوط"
