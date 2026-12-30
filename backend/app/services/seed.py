"""Idempotent seed: safe to run on every start.

- Permissions: missing ones are added, existing ones untouched.
- System roles: 'admin' always regains any missing permission. 'viewer' is created once; later
  runs only add .view permissions that are NEW (so manual edits to it are never reverted).
- Bootstrap admin: created ONLY when the users table is empty (never re-created if renamed).
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DEFAULT_ADMIN_PASSWORD, settings
from app.core.permissions import MODULES
from app.core.security import hash_password
from app.services.ledger import seed_ledger
from app.services.periods import seed_year
from app.services.profiles import seed_profiles
from app.services.modules import sync_catalog
from app.models import Branch, Brand, Company, Permission, Role, User, UserRole, Warehouse


# What the built-in «موظف مبيعات» role gets. Deliberately narrow: no accounting, no reports, no
# settings, no users, no phone-link page. sales.create also covers the shift screens.
# «موظف مبيعات» محتاج يقرا الأساسيات اللي شاشة البيع بتفتحها: الوحدات (عشان يعرف الوحدة مفعّلة
# ولا لأ)، والشركة/الفروع/المخازن (عشان يختار مخزنه). من غيرها الشاشة بتقع على 403 وبتفضل
# واقفة على «بنجهّز المخزن الرئيسي».
SALES_CODES = frozenset({"dashboard.view", "sales.view", "sales.create", "products.view",
                         "inventory.view", "customers.view", "customers.create"})

NOT_FOR_VIEWER = frozenset({"performance.view", "accounting.view", "financial_statements.view", "pnl.view", "cogs.view",
                          "payroll.view", "loans.view", "expenses.view", "wallets.view",
                          "phone.view", "phone.manage"})


def sync_permissions(db: Session) -> tuple[dict[str, Permission], set[str]]:
    existing = {p.code: p for p in db.scalars(select(Permission))}
    new_codes: set[str] = set()
    for module, actions in MODULES.items():
        for action in actions:
            code = f"{module}.{action}"
            if code not in existing:
                p = Permission(code=code, module=module, action=action)
                db.add(p)
                existing[code] = p
                new_codes.add(code)
    db.flush()
    return existing, new_codes


def _add_missing(role: Role, wanted: list[Permission]) -> None:
    have = {p.code for p in role.permissions}
    role.permissions.extend(p for p in wanted if p.code not in have)


def _ensure_brand(db: Session, company: Company, code: str, name: str, legacy_code: str | None = None) -> Brand:
    """Find-or-create. A legacy brand (e.g. OHC) is renamed IN PLACE (same id), never duplicated."""
    def find(c: str) -> Brand | None:
        return db.scalar(select(Brand).where(Brand.company_id == company.id, Brand.code == c))

    current = find(code)
    legacy = find(legacy_code) if legacy_code else None
    if current is not None:
        if legacy is not None:
            raise RuntimeError(f"Brands {legacy_code} and {code} both exist; merge them manually before seeding")
        return current
    if legacy is not None:
        legacy.code, legacy.name = code, name
        db.flush()
        return legacy
    brand = Brand(company_id=company.id, code=code, name=name)
    db.add(brand)
    db.flush()
    return brand


def _seed(db: Session) -> None:
    perms, new_codes = sync_permissions(db)

    company = db.scalar(select(Company).where(Company.code == "MAM"))
    if company is None:
        # Fresh database only: organisation setup is created once and never re-created after a reset.
        company = Company(code="MAM", name="MAM" if settings.seed_default_brands else "Mahal",
                          currency_code=settings.default_currency)
        db.add(company)
        db.flush()
        if settings.seed_default_brands:
            brands = [
                _ensure_brand(db, company, "BARON", "Baron"),
                _ensure_brand(db, company, "OTTO", "Otto", legacy_code="OHC"),
            ]
            hq = Branch(company_id=company.id, code="HQ", name="Head Office", is_headquarters=True)
            hq.brands = brands
            db.add(hq)
            db.flush()
            db.add(Warehouse(company_id=company.id, branch_id=hq.id, code="WH-MAIN",
                             name="Main Warehouse", warehouse_type="main"))
            # الـflush مطلوب: الجلسة autoflush=False، والفحص اللي تحت (مخزن موجود ولا لأ) مش هيشوف
            # الصف المعلّق، فكان بيضيف مخزن تاني بنفس الكود ويقع على UNIQUE(company_id, code).
            db.flush()
    elif settings.seed_default_brands:
        # existing Baron/Otto install: keep the old self-healing behaviour for BOTH brands only
        _ensure_brand(db, company, "BARON", "Baron")
        _ensure_brand(db, company, "OTTO", "Otto", legacy_code="OHC")

    if db.scalar(select(Warehouse.id).limit(1)) is None:
        db.add(Warehouse(company_id=company.id, branch_id=None, code="WH-MAIN", name="المخزن الرئيسي", warehouse_type="main"))
        db.flush()
    seed_ledger(db, company)
    seed_year(db, company.id)
    seed_profiles(db)
    # تنصيب قديم على نسخة بروفايل أقدم: بياخد المنشورة الأحدث تلقائياً (تسجيل في التدقيق)
    from app.services.profiles import auto_apply_published
    auto_apply_published(db)

    admin_role = db.scalar(select(Role).where(Role.code == "admin"))
    if admin_role is None:
        admin_role = Role(code="admin", name="Administrator", description="Full access", is_system=True)
        db.add(admin_role)
    _add_missing(admin_role, list(perms.values()))

    # Sensitive read rights (performance reviews; financial detail, which the owner made administration-only) are never handed to the built-in Viewer role automatically (not on a
    # fresh install, not on an upgrade): an admin grants them on purpose. Older modules keep the old rule.
    viewable = lambda c: c.endswith(".view") and c not in NOT_FOR_VIEWER
    viewer = db.scalar(select(Role).where(Role.code == "viewer"))
    if viewer is None:
        viewer = Role(code="viewer", name="Viewer", description="Read-only access", is_system=True)
        db.add(viewer)
        _add_missing(viewer, [p for c, p in perms.items() if viewable(c)])
    else:
        _add_missing(viewer, [p for c, p in perms.items() if c in new_codes and viewable(c)])
    db.flush()

    # «موظف مبيعات»: a ready-made role so a shop can add a seller without touching permission
    # codes. Selling, the phone scanner's own pages, product lookup and the shift are in; money,
    # reports, settings, users and the phone-link page are out. It is a preset, not a cage: the
    # manager can still make a custom role with any set of switches.
    sales_role = db.scalar(select(Role).where(Role.code == "sales"))
    if sales_role is None:
        sales_role = Role(code="sales", name="موظف مبيعات", description="بيع وسكانر بس", is_system=True)
        db.add(sales_role)
        _add_missing(sales_role, [p for c, p in perms.items() if c in SALES_CODES])
    else:
        # قاعدة قديمة: نكمّل الناقص من كل قايمة المبيعات مش الجديد بس — وإلا الصلاحيات اللي
        # اتضافت للقايمة بعد التنصيب (زي modules.view) عمرها ما توصل لدور موجود.
        _add_missing(sales_role, [p for c, p in perms.items() if c in SALES_CODES])
    db.flush()

    # A database that came from an older build can hold one active user with no role at all: the
    # role rows it pointed at are gone, so the app opens with every screen hidden. Give that single
    # user the administrator role rather than leaving the shop locked out of its own data.
    active_users = db.scalars(select(User).where(User.is_active.is_(True))).all()
    if len(active_users) == 1:
        only = active_users[0]
        if not only.is_superuser and not only.role_assignments:
            db.add(UserRole(user_id=only.id, role_id=admin_role.id))
            db.flush()

    if db.scalar(select(func.count()).select_from(User)) == 0:
        if settings.is_production and settings.first_admin_password == DEFAULT_ADMIN_PASSWORD:
            raise RuntimeError("Set FIRST_ADMIN_PASSWORD to a non-default value before seeding in production")
        admin = User(username=settings.first_admin_username.strip().lower(),
                     email=settings.first_admin_email.strip().lower(), full_name="System Administrator",
                     hashed_password=hash_password(settings.first_admin_password), is_superuser=True)
        db.add(admin)
        db.flush()
        db.add(UserRole(user_id=admin.id, role_id=admin_role.id))


def run_seed(db: Session) -> None:
    try:
        _seed(db)
        sync_catalog(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
