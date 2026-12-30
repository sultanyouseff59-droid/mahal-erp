"""البياع: مين البيعة بتتحسب عليه.

قرار صاحب المحل: كل موظف بحسابه، فالبيعة بتتسجل على **المستخدم اللي داخل** من غير ما حد يكتب
حاجة. لو المستخدم اختار «الموظف المسؤول» بنفسه، اختياره هو اللي يكسب. والصفوف القديمة اللي
مفيهاش موظف بتتحسب على `created_by_id` — عشان التقارير والفلتر ما يسيبلوش بيعة من غير صاحب.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User


def resolve(db: Session, user: User | None, salesperson_id: int | None = None,
            salesperson_name: str | None = None) -> tuple[int | None, str | None]:
    """(المعرّف، الاسم) للبيعة الجديدة: الاختيار الصريح الأول، وبعده اللي داخل."""
    if salesperson_id:
        picked = db.get(User, int(salesperson_id))
        if picked is not None:
            return picked.id, (picked.full_name or picked.username)
    name = (salesperson_name or "").strip()
    if name:
        # اسم مكتوب بإيد: لو طابق حساب موجود بنربطه، وإلا بيتحفظ كاسم زي ما هو
        found = db.scalar(select(User).where(func.lower(User.full_name) == name.lower()))
        return (found.id if found is not None else None), (found.full_name if found is not None else name)
    if user is not None:
        return user.id, (user.full_name or user.username)
    return None, None


def name_for(db: Session, salesperson_id: int | None, salesperson_name: str | None,
             created_by_id: int | None) -> str | None:
    """اسم الموظف اللي بيتطبع: المحفوظ وقت البيع، وإلا حسابه، وإلا اللي أنشأ الفاتورة."""
    if (salesperson_name or "").strip():
        return salesperson_name.strip()
    for uid in (salesperson_id, created_by_id):
        if not uid:
            continue
        u = db.get(User, int(uid))
        if u is not None:
            return u.full_name or u.username
    return None


def effective_id(salesperson_id: int | None, created_by_id: int | None) -> int | None:
    """المفتاح اللي الفلتر بيمشي عليه: الموظف المسؤول، وإلا اللي أنشأ البيعة (الصفوف القديمة)."""
    return salesperson_id or created_by_id
