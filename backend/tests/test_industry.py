"""إعداد النشاط: القايمة المعتمدة، حزمة الإعداد، وقيم الحقول المخصصة.

الاختبارات على قاعدة مؤقتة مستقلة، وبتثبت ثلاث حاجات: النوع من قايمة مش نص حر، والقيمة
بتتحقق من تعريف الحقل على السيرفر، وتغيير النوع مابيحذفش ولا بيعدّل صف بيانات.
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
    s.add(User(username="owner", email="o@x.y", full_name="Owner", hashed_password="x",
               is_superuser=True))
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


def _product(db):
    company = db.scalar(select(Company).limit(1))
    brand = db.scalar(select(Brand).limit(1))
    p = Product(company_id=company.id, brand_id=brand.id, code="P1", name="صنف تجربة")
    db.add(p)
    db.commit()
    return p


def test_allowed_list_has_no_free_text(db):
    keys = ind.allowed_keys()
    assert "general" in keys
    assert "mobiles" in keys
    # أي مفتاح مش في القايمة مرفوض
    assert ind.is_allowed("حاجة-من-عندي") is False
    with pytest.raises(HTTPException) as e:
        _set_type({"key": "نشاط جديد من دماغي"}, None, db, _user(db))
    assert e.value.status_code == 400


def test_bundle_follows_the_chosen_type(db):
    _set_type({"key": "mobiles"}, None, db, _user(db))
    b = ind.bundle(db)
    assert b["type"] == "mobiles"
    keys = [f["key"] for f in b["fields"]]
    assert "imei" in keys and "storage_gb" in keys
    assert b["cards"], "لازم كروت للنوع"
    assert b["terms"]["item"]["ar"] == "جهاز"
    # نوع تاني = حقول تانية
    _set_type({"key": "furniture"}, None, db, _user(db))
    b2 = ind.bundle(db)
    assert b2["type"] == "furniture"
    assert "imei" not in [f["key"] for f in b2["fields"]]
    assert "material" in [f["key"] for f in b2["fields"]]


def test_values_are_validated_and_written(db):
    _set_type({"key": "mobiles"}, None, db, _user(db))
    p = _product(db)
    api.put_values("item", p.id, {"values": {"imei": "356789012345678", "storage_gb": 128}},
                   None, db, _user(db))
    db.refresh(p)
    assert p.imei == "356789012345678"          # العمود القديم (قراءة مزدوجة)
    row = db.scalar(select(CustomFieldValue).where(CustomFieldValue.field_key == "storage_gb"))
    assert row is not None and float(row.value_number) == 128
    got = api.get_values("item", p.id, db, _user(db))
    assert got["values"]["imei"] == "356789012345678"
    assert got["values"]["storage_gb"] == 128


def test_bad_values_are_refused_on_the_server(db):
    _set_type({"key": "mobiles"}, None, db, _user(db))
    p = _product(db)
    with pytest.raises(HTTPException):
        api.put_values("item", p.id, {"values": {"storage_gb": "مش رقم"}}, None, db, _user(db))
    with pytest.raises(HTTPException):
        api.put_values("item", p.id, {"values": {"device_condition": "حالة مش موجودة"}},
                       None, db, _user(db))
    with pytest.raises(HTTPException):
        # حقل مش من نشاط الشركة الحالي
        api.put_values("item", p.id, {"values": {"chassis_no": "123"}}, None, db, _user(db))


def test_switching_type_keeps_data(db):
    _set_type({"key": "mobiles"}, None, db, _user(db))
    p = _product(db)
    api.put_values("item", p.id, {"values": {"imei": "111222333"}}, None, db, _user(db))
    _set_type({"key": "general"}, None, db, _user(db))
    # الصنف زي ما هو
    again = db.get(Product, p.id)
    assert again is not None and again.code == "P1"
    # القيمة لسه موجودة في القاعدة
    row = db.scalar(select(CustomFieldValue).where(CustomFieldValue.field_key == "imei"))
    assert row is not None and row.value_text == "111222333"
    # والنوع رجع يقبل الرجوع لنشاط تاني من غير فقدان
    _set_type({"key": "mobiles"}, None, db, _user(db))
    got = api.get_values("item", p.id, db, _user(db))
    assert got["values"]["imei"] == "111222333"


def test_the_type_is_chosen_once_and_then_refused(db):
    """قرار المنتج: نوع النشاط بيتحدد مرة واحدة. أي محاولة تغيير من جوه البرنامج بترجع 409،
    والتغيير الحقيقي بقى من أداة «تغيير نوع النشاط» اللي برّه الشاشات (بتنادي الخدمة مباشرة)."""
    from fastapi import HTTPException

    _set_type({"key": "cars"}, None, db, _user(db))
    with pytest.raises(HTTPException) as err:
        api.set_type({"key": "clothing"}, None, db, _user(db))
    assert err.value.status_code == 409
    assert ind.current_type(db) == "cars"


def test_the_activity_screen_is_gone_and_the_stored_activity_wins(db, tmp_path, monkeypatch):
    """النشاط بقى بيتختار على شاشة الدخول قبل ما الجلسة تبدأ، فمفيش شاشة نشاط جوه البرنامج.

    ملف إعادة الاختيار لسه بيتقرأ (عشان شاشة الدخول تعرف تسأل من جديد)، بس مش بيرجّع أي
    شاشة داخلية، والنشاط المتسجل بيكسب في كل الحالات — ومفيش صف بيانات بيتمسح."""
    _set_type({"key": "clothing"}, None, db, _user(db))
    assert ind.must_choose(db, _user(db)) is False
    assert ind.current_type(db) == "clothing"

    marker = tmp_path / ind.RESET_FILE
    marker.write_text("reset", encoding="utf-8")
    monkeypatch.setenv("MAM_APP_DIR", str(tmp_path))
    assert ind.reset_requested() is True
    assert ind.repick_pending(db) is True
    # الملف مش بيفتح شاشة جوه البرنامج، والنشاط المتسجل بيكسب
    assert ind.must_choose(db, _user(db)) is False
    assert ind.current_type(db) == "clothing"

    ind.clear_reset_file()
    assert marker.exists() is False
    assert ind.reset_requested() is False
    assert ind.repick_pending(db) is False
    assert ind.current_type(db) == "clothing"
