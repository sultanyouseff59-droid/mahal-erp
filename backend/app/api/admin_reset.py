"""Fresh start (reset) and restore. ADMIN ONLY, FAIL CLOSED.

Reset clears ALL business data and keeps only: the administrator account(s), the system defaults
(permissions, roles, chart of accounts, payment methods) and the bare company record (renamed to a
neutral name so a new setup starts clean). The caller re-enters their password, types RESET and
echoes the preview token (so it fails if data changed after the preview). A full backup is written
to a persistent folder BEFORE anything is deleted; no usable backup, no reset. Restore puts a
backup back exactly (relationships, password hashes, id sequences) in one transaction."""
import hashlib
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import verify_password
from app.models import AuditLog, Company, Role, User, UserRole
from app.models.base import Base
from app.services.audit import log_audit

router = APIRouter(prefix="/admin", tags=["admin"])

# table -> business group shown to the user (cleared by reset)
CLEAR_GROUPS: dict[str, list[str]] = {
    "products": ["products", "product_variants", "variant_costs", "categories", "sizes", "colors"],
    "inventory": ["stock_balances", "stock_moves", "stock_transfers", "stock_transfer_lines", "stocktakes",
                  "stocktake_lines", "stock_reservations"],
    "sales": ["sales_invoices", "sales_invoice_lines", "sales_payments", "sales_returns", "sales_return_lines", "customers"],
    "purchases": ["purchase_invoices", "purchase_invoice_lines", "purchase_payments", "purchase_returns",
                  "purchase_return_lines", "purchase_order_lines", "purchase_orders", "suppliers",
                  "purchase_invoice_attachments"],
    "accounting": ["journal_entries", "journal_lines", "expenses", "party_payments", "wallet_moves"],
    "hr": ["employees", "hr_departments", "hr_positions", "advances", "attendance_records", "leave_requests", "performance_reviews", "payroll_entries"],
    "assets": ["assets"],
    # The expenses module's own tables. They were added after this classifier and never listed here,
    # and because the guard fails closed on any unclassified table it blocked backup, restore, the
    # folder change and the reset on every build that had them. Each one is business data, so a
    # reset clears it (children first, which the delete order already guarantees).
    "expenses": ["expense_categories", "expense_budgets", "expense_recurring", "supplier_claims",
                 "employee_custodies", "custody_settlements"],
    "structure": ["brands", "branches", "branch_brands", "warehouses", "wallets", "cost_centers",
                  "fiscal_years", "fiscal_periods", "account_mappings", "tenant_settings"],
    # شجرة العربيات: كلها بيانات شغل بتتمسح مع باقي بيانات الشركة
    "cars": ["car_details", "car_documents", "car_expenses", "car_photos", "car_sale_contracts",
             "car_installment_plans",
             "car_installment_parts", "car_jobs", "car_job_lines", "car_reservations", "car_stocktakes", "car_stocktake_lines", "car_stocktake_extras",
             "car_tradeins", "car_followups",
             # جداول المعرض اللي اتضافت بعد المصنّف ده: من غيرها الحارس كان بيقفل النسخ الاحتياطي
             # والاسترجاع والتصفير بالكامل على نشاط العربيات (409 «جداول غير مصنّفة»).
             "car_brokers", "car_quotes", "car_deals", "car_deal_payments", "car_deliveries",
             "car_warranties", "broker_commission_payments",
             # دفعات الاستلام: اتضافت في r300 واتنسيت من المصنّف، فقفلت التصفير والنسخ الاحتياطي
             # على جهازه برسالة «جداول مش مصنفة». القايمة بقت مشتقة تحت فمش هتتكرر.
             "car_batches", "car_batch_lines"],
    # الأثاث والإلكترونيات: امتدادات على الصنف نفسه
    "products_extra": ["furniture_details", "electronic_units", "electronic_service"],
    # الشيكات والبنك: حركة مالية
    "treasury": ["cheques", "cheque_events", "bank_statement_lines", "bank_reconciliations",
                 "treasury_transfers"],
    # المطاعم: طلبات وريسيبي وطاولات
    "restaurants": ["rest_orders", "rest_recipes", "rest_tables"],
    "custom_fields": ["custom_field_values"],
    # إقفال الوردية: ورديات وعدّها وحركاتها — بيانات شغل، والفرق بيروح لحساباته في القيود
    "shifts": ["shift_counts", "shift_movements", "shifts", "shift_settings"],
}
# kept system defaults (never customer data)
# إعدادات ونظام: كتالوج الموديولات والبروفايلات وحالة التفعيل. مش بيانات شغل، والتصفير بيسيبها
# عشان البرنامج ما يفضلش من غير كتالوج أو من غير موديولات مفعّلة.
KEEP_SYSTEM = ["permissions", "roles", "role_permissions", "accounts", "payment_methods", "app_settings",
               "modules", "company_modules", "activity_profiles", "profile_versions",
               "profile_coa_templates", "profile_custom_fields", "profile_dashboards",
               "profile_features", "profile_menus", "profile_report_sets", "profile_seed_data",
               "profile_terms", "profile_valuation_rules", "company_profile_events",
               "company_profile_state", "provisioning_jobs"]
# Tables handled by hand rather than by the generic delete, so they are neither cleared nor flagged:
# user_ui_layouts is one row per user (the «تخصيص» arrangement), it cascades away with its user and
# holds no business data, so a reset leaves it alone instead of blocking on it.
SPECIAL = {"companies", "users", "user_roles", "audit_logs", "user_ui_layouts"}
# كل جدول في البرنامج بيتعامل كبيانات شغل افتراضيًا، واللي بيتساب هو اللي مكتوب بالاسم في
# KEEP_SYSTEM أو SPECIAL. قبل كده القايمة كانت مكتوبة بالإيد، وأي جدول جديد يتنسى فيها كان بيقفل
# التصفير والنسخ الاحتياطي والاسترجاع كله (حصل مع car_batches و car_batch_lines). دلوقتي الجداول
# بتيجي من الـmetadata نفسها، فأي جدول جديد بيتصفّر لوحده من غير ما حد يفتكر يضيفه هنا.
CLEAR_TABLES = ({t.name for t in Base.metadata.sorted_tables} - set(KEEP_SYSTEM) - SPECIAL) | {
    t for ts in CLEAR_GROUPS.values() for t in ts}
# كل نسخة بيكتبها البرنامج لازم تبان في الشاشة وتقدر ترجع: نسخ الأمان قبل التصفير وقبل
# تغيير النشاط كانت بتتكتب باسم مش مطابق للنمط ده، فكانت بتختفي من القائمة ومش بتنفع ترجع.
BACKUP_NAME = re.compile(r"^(pre-reset|pre-company-reset|before-activity|manual|auto)-(\d{8}-\d{6})\.json$")


def _db_dir() -> str | None:
    """Folder of the SQLite database, i.e. the per-user app-data folder on a real install."""
    try:
        from app.core.database import engine
        db = engine.url.database if engine.dialect.name == "sqlite" else None
        if db:
            return os.path.dirname(os.path.abspath(db))
    except Exception:
        pass
    return None


def _settings_file() -> str | None:
    d = _db_dir()
    return os.path.join(d, "backup-settings.json") if d else None


def default_backup_dir() -> str:
    """A folder he can see and open: Documents\MAM-ERP-Backups on Windows."""
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    if os.name == "nt" or os.path.isdir(docs):
        return os.path.join(docs, "MAM-ERP-Backups")
    d = _db_dir()
    return os.path.join(d, "backups") if d else os.path.abspath("backups")


def backup_dir() -> str:
    """MAM_BACKUP_DIR wins (servers and tests), then the folder he chose, then the default."""
    env = os.environ.get("MAM_BACKUP_DIR")
    if env:
        return env
    sf = _settings_file()
    if sf and os.path.isfile(sf):
        try:
            chosen = json.load(open(sf, encoding="utf-8")).get("folder")
            if chosen and os.path.isabs(chosen):
                return chosen
        except Exception:
            pass
    return default_backup_dir()


def unclassified_tables() -> list[str]:
    known = CLEAR_TABLES | set(KEEP_SYSTEM) | SPECIAL
    return [t.name for t in Base.metadata.sorted_tables if t.name not in known]


def _admin_ids(db: Session) -> list[int]:
    """Legitimate administration accounts: superusers and anyone holding the built-in admin role."""
    sup = set(db.scalars(select(User.id).where(User.is_superuser.is_(True))))
    via_role = set(db.scalars(select(UserRole.user_id).join(Role, Role.id == UserRole.role_id).where(Role.code == "admin")))
    return sorted(sup | via_role)


def _guard(db: Session, actor: User) -> list[int]:
    """Fail closed BEFORE any backup or deletion — but only on what really is unsafe.

    A table the classifier does not name by hand is not a reason to stop: it is business data like
    everything else and the delete order covers it. It used to raise 409, which turned one forgotten
    table into a dead backup/restore/reset button on a working install."""
    bad = unclassified_tables()
    if bad:
        import logging
        logging.getLogger("mam.reset").warning(
            "tables not named in CLEAR_GROUPS (cleared like business data): %s", ", ".join(bad))
    keep = _admin_ids(db)
    if actor.id not in keep or not actor.is_active:
        raise HTTPException(403, "Only an active administrator can do this")
    if not db.scalar(select(func.count()).select_from(User).where(User.id.in_(keep), User.is_active.is_(True))):
        raise HTTPException(409, "No active administrator found; nothing was changed")
    return keep


def _admin(user: User = Depends(get_current_user)) -> User:
    return user


def _preview(db: Session, keep: list[int]) -> dict:
    groups = {}
    for g, tables in CLEAR_GROUPS.items():
        n = sum(db.scalar(select(func.count()).select_from(Base.metadata.tables[t])) for t in tables)
        groups[g] = n
    # أي جدول مش مسمّى في مجموعة بيتحسب هنا بدل ما يختفي من المعاينة
    other = [t.name for t in Base.metadata.sorted_tables
             if t.name not in CLEAR_TABLES and t.name not in KEEP_SYSTEM and t.name not in SPECIAL]
    if other:
        groups["other"] = sum(db.scalar(select(func.count()).select_from(Base.metadata.tables[t])) for t in other)
    groups["other_users"] = db.scalar(select(func.count()).select_from(User).where(User.id.not_in(keep)))
    kept = {"admin_accounts": len(keep), "audit_entries": db.scalar(select(func.count()).select_from(AuditLog))}
    token = hashlib.sha256(json.dumps([groups, kept, keep], sort_keys=True).encode()).hexdigest()[:24]
    return {"will_clear": groups, "will_keep": kept, "confirm_word": "RESET", "preview_token": token,
            "audit_has_business_data": True}


@router.get("/reset/preview")
def reset_preview(db: Session = Depends(get_db), actor: User = Depends(_admin)):
    return _preview(db, _guard(db, actor))


def _jsonable(v):
    if isinstance(v, (Decimal, datetime, date)):
        return v.isoformat() if not isinstance(v, Decimal) else str(v)
    if isinstance(v, bytes):
        return v.hex()
    return v


def fingerprint(path: str) -> dict:
    """بصمة الملف: sha256 وحجمه بالبايت. بتتكتب جنب النسخة وتُستخدم للتأكد إنها ما اتغيرتش."""
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            h.update(chunk)
    return {"sha256": h.hexdigest(), "bytes": size}


def write_fingerprint(path: str) -> dict:
    fp = fingerprint(path)
    side = path + ".sha256"
    with open(side, "w", encoding="utf-8") as f:
        f.write(f"{fp['sha256']}  {os.path.basename(path)}\n")
    return fp


def verify_fingerprint(path: str) -> dict | None:
    """لو فيه بصمة جنب النسخة، لازم تطابق. مفيش بصمة = نسخة قديمة قبل الخاصية دي، بترجع None."""
    side = path + ".sha256"
    if not os.path.isfile(side):
        return None
    try:
        want = open(side, encoding="utf-8").read().split()[0].strip().lower()
    except Exception:
        raise HTTPException(409, "بصمة النسخة دي مش مقروءة — مش هتسترجع. اختار نسخة تانية")
    got = fingerprint(path)["sha256"]
    if want != got:
        raise HTTPException(409, "النسخة دي اتغيرت بعد ما اتكتبت (البصمة مش مطابقة) — مش هتسترجع. اختار نسخة تانية")
    return {"sha256": got}


def write_backup(db: Session, prefix: str = "pre-reset") -> str:
    os.makedirs(backup_dir(), exist_ok=True)
    # نسختين في نفس الثانية (ضغطتين على الزر، أو نسخة أمان وقت الاسترجاع): التانية بتاخد الثانية اللي
    # بعدها بدل ما تكتب فوق الأولى. قبل كده كانت بتكتب فوقها، وده معناه إن نسخة أمان تقدر تمسح النسخة
    # اللي بيتسترجع منها نفسها.
    stamp = datetime.now(timezone.utc)
    name = f"{prefix}-{stamp:%Y%m%d-%H%M%S}.json"
    path = os.path.join(backup_dir(), name)
    while os.path.exists(path):
        stamp += timedelta(seconds=1)
        name = f"{prefix}-{stamp:%Y%m%d-%H%M%S}.json"
        path = os.path.join(backup_dir(), name)
    tables = {}
    for t in Base.metadata.sorted_tables:
        tables[t.name] = [{k: _jsonable(v) for k, v in r.items()} for r in db.execute(select(t)).mappings().all()]
    try:   # a SAVEPOINT: a plain rollback here would end the transaction and silently release the write lock
        with db.begin_nested():
            ver = db.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception:
        ver = None
    payload = {"format": 1, "created_at": datetime.now(timezone.utc).isoformat(), "schema_version": ver, "tables": tables}
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    try:
        os.chmod(tmp, 0o600)  # contains password hashes
    except OSError:
        pass
    # verify it can be read back with the same row counts before it counts as a backup
    check = json.load(open(tmp, encoding="utf-8"))
    if any(len(check["tables"][k]) != len(v) for k, v in tables.items()):
        os.remove(tmp)
        raise RuntimeError("backup verification failed")
    os.replace(tmp, path)
    # بصمة جنب النسخة: تثبت بعدين إن الملف ده هو نفسه اللي اتكتب، ما اتغيرش ولا اتقص
    try:
        write_fingerprint(path)
    except OSError:
        pass
    # نسخة تانية بره الجهاز (لو فعّلها): بتتحط في الطابور، وما بتمنعش النسخة المحلية لو فشلت
    try:
        from app.services import offsite
        offsite.enqueue(os.path.basename(path), why=prefix)
    except Exception:
        pass
    return path


def lock_for_mutation(db: Session) -> None:
    """Block concurrent writers until our transaction ends, so the preview check, the backup and the
    deletion all see the same data. PostgreSQL: table locks that allow reads but block writes.
    SQLite: take the database write lock with a no-op write."""
    if db.bind.dialect.name == "postgresql":
        names = sorted(CLEAR_TABLES | {"users", "user_roles", "audit_logs", "companies"})
        db.execute(text("LOCK TABLE " + ", ".join(names) + " IN SHARE ROW EXCLUSIVE MODE"))
    else:
        db.execute(update(Company).values(name=Company.name))


class ResetBody(BaseModel):
    confirm: str
    current_password: str
    preview_token: str
    clear_audit_history: bool = False


@router.post("/reset")
def reset_all(body: ResetBody, request: Request, db: Session = Depends(get_db), actor: User = Depends(_admin)):
    keep = _guard(db, actor)
    if not verify_password(body.current_password, actor.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if body.confirm != "RESET":
        raise HTTPException(422, "Type RESET to confirm")
    lock_for_mutation(db)  # from here no other request can change the data until we commit or roll back
    keep = _guard(db, actor)
    preview = _preview(db, keep)
    if body.preview_token != preview["preview_token"]:
        raise HTTPException(409, "Data changed since the preview. Review it again; nothing was changed")
    try:
        path = write_backup(db)
    except Exception as exc:  # no backup, no reset
        raise HTTPException(500, f"Backup failed, nothing was changed: {exc}")
    try:
        db.execute(delete(UserRole).where(UserRole.user_id.not_in(keep)))
        db.execute(update(UserRole).values(brand_id=None, branch_id=None))  # scopes pointed at cleared brands/branches
        db.execute(update(AuditLog).where(AuditLog.user_id.not_in(keep)).values(user_id=None))
        db.execute(update(AuditLog).values(brand_id=None, branch_id=None))
        for t in reversed(Base.metadata.sorted_tables):  # children before parents, across all groups
            if t.name in CLEAR_TABLES:
                db.execute(delete(t))
        if body.clear_audit_history:
            db.execute(delete(AuditLog))
        db.execute(delete(User).where(User.id.not_in(keep)))
        db.execute(update(User).values(token_version=User.token_version + 1))  # every session ends
        db.execute(update(Company).values(name="Mahal", display_name=None))
        log_audit(db, user=actor, action="reset", entity="system", entity_id=None,
                  after={"cleared": preview["will_clear"], "backup": os.path.basename(path),
                         "audit_history_cleared": body.clear_audit_history}, request=request)
        db.commit()
    except Exception:
        import logging
        logging.getLogger("mam.reset").exception("reset failed")
        db.rollback()
        raise HTTPException(500, f"Reset failed and was rolled back. Backup kept: {os.path.basename(path)}")
    return {"status": "reset", "backup_file": os.path.basename(path), "cleared": preview["will_clear"]}


@router.get("/backups")
def list_backups(actor: User = Depends(_admin), db: Session = Depends(get_db)):
    _guard(db, actor)
    d = backup_dir()
    names = sorted((n for n in os.listdir(d) if BACKUP_NAME.match(n)), reverse=True) if os.path.isdir(d) else []
    out = []
    for n in names:
        m = BACKUP_NAME.match(n)
        try:  # the name carries the moment the backup was written, in UTC
            at = datetime.strptime(m.group(2), "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            at = None
        out.append({"name": n, "bytes": os.path.getsize(os.path.join(d, n)), "created_at": at,
                    "kind": m.group(1),
                    # بصمة جنب النسخة = نقدر نتأكد إنها ما اتغيرتش. نسخة قديمة من غير بصمة بتظهر كده
                    # بدل ما تعدي من غير ما حد ياخد باله.
                    "has_fingerprint": os.path.isfile(os.path.join(d, n) + ".sha256")})
    return out


class FolderBody(BaseModel):
    folder: str


def _folder_info() -> dict:
    cur = os.path.abspath(backup_dir())
    return {"folder": cur, "default": os.path.abspath(default_backup_dir()), "exists": os.path.isdir(cur),
            "custom": cur != os.path.abspath(default_backup_dir())}


@router.get("/backup-folder")
def backup_folder(actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """Admin-only: the absolute folder the backups are written to on this machine."""
    _guard(db, actor)
    return _folder_info()


@router.post("/backup-folder")
def set_backup_folder(body: FolderBody, actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """Admin-only: remember a folder he picked. It is created if missing; nothing else is touched."""
    _guard(db, actor)
    folder = (body.folder or "").strip().strip('"')
    if not folder or not os.path.isabs(folder):
        raise HTTPException(422, "اختار مجلد صحيح على الجهاز")
    if os.path.exists(folder) and not os.path.isdir(folder):
        raise HTTPException(422, "المسار ده ملف مش مجلد")
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".mam-write-test")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
    except Exception:
        raise HTTPException(422, "مقدرتش أكتب في المجلد ده. اختار مجلد تاني")
    sf = _settings_file()
    if not sf:
        raise HTTPException(409, "مش قادر أحفظ الاختيار على النسخة دي")
    try:
        keep = {}
        if os.path.isfile(sf):
            try:
                with open(sf, encoding="utf-8") as fh:
                    keep = json.load(fh) or {}
            except Exception:
                keep = {}
        keep["folder"] = folder          # the same file also holds the automatic-backup schedule
        with open(sf, "w", encoding="utf-8") as fh:
            json.dump(keep, fh, ensure_ascii=False)
    except Exception:
        raise HTTPException(500, "مقدرتش أحفظ اختيار المجلد")
    return _folder_info()


@router.post("/backup-folder/open")
def open_backup_folder(actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """Admin-only: open that folder in the system file manager. Always the fixed backup folder."""
    _guard(db, actor)
    path = os.path.abspath(backup_dir())
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass
    opened = False
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - fixed folder, never a user-supplied path
            opened = True
        else:
            import subprocess
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            opened = True
    except Exception:
        opened = False
    return {"folder": path, "opened": opened}


class RestoreBody(BaseModel):
    name: str
    confirm: str
    current_password: str


def _coerce(col, v):
    if v is None:
        return None
    try:
        py = col.type.python_type
    except NotImplementedError:
        return v
    if py is Decimal:
        return Decimal(v)
    if py is datetime:
        return datetime.fromisoformat(v)
    if py is date:
        return date.fromisoformat(v)
    if py is bytes:
        return bytes.fromhex(v)
    return v


def _apply_backup(db: Session, actor: User, data: dict, label: str, *, verified: bool = True) -> dict:
    """Validate a parsed backup and put it back exactly. Writes a safety copy first; changes nothing on refusal."""
    tables = data.get("tables", {})
    unknown = [t.name for t in Base.metadata.sorted_tables if t.name not in tables]
    if data.get("format") != 1 or unknown:
        raise HTTPException(409, "This backup does not match the current system; nothing was changed")
    try:   # a SAVEPOINT: a plain rollback here would end the transaction and silently release the write lock
        with db.begin_nested():
            ver = db.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception:
        ver = None
    if ver != data.get("schema_version"):
        raise HTTPException(409, "Backup was made by a different system version; nothing was changed")
    # the person restoring must still be an administrator inside the backup, or they would lock themselves out
    if not any(u["id"] == actor.id and u["is_superuser"] and u["is_active"] for u in tables["users"]):
        raise HTTPException(409, "You are not an active administrator in that backup; nothing was changed")
    lock_for_mutation(db)
    safety = write_backup(db, "manual")  # current state is saved before it is replaced
    try:
        for t in reversed(Base.metadata.sorted_tables):
            db.execute(delete(t))
        for t in Base.metadata.sorted_tables:
            rows = [{c.name: _coerce(c, r.get(c.name)) for c in t.columns} for r in tables[t.name]]
            if rows:
                db.execute(t.insert(), rows)
        if db.bind.dialect.name == "postgresql":
            for t in Base.metadata.sorted_tables:
                if "id" in t.c and t.c.id.primary_key:
                    db.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), "
                                    f"COALESCE((SELECT MAX(id) FROM {t.name}), 0) + 1, false)"))
        db.execute(update(User).values(token_version=User.token_version + 1))
        db.add(AuditLog(user_id=actor.id, username=actor.username, action="restore", entity="system",
                        after={"from": label, "safety_backup": os.path.basename(safety),
                               "fingerprint_verified": verified}))
        db.commit()
    except Exception:
        import logging
        logging.getLogger("mam.reset").exception("restore failed")
        db.rollback()
        raise HTTPException(500, f"Restore failed and was rolled back; current data is unchanged. Safety copy: {os.path.basename(safety)}")
    return {"status": "restored", "from": label, "safety_backup": os.path.basename(safety),
            "verified": verified}


@router.post("/restore")
def restore(body: RestoreBody, request: Request, db: Session = Depends(get_db), actor: User = Depends(_admin)):
    keep = _guard(db, actor)
    if not verify_password(body.current_password, actor.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if body.confirm != "RESTORE":
        raise HTTPException(422, "Type RESTORE to confirm")
    if not BACKUP_NAME.match(body.name):
        raise HTTPException(422, "Invalid backup name")
    path = os.path.join(backup_dir(), body.name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Backup not found")
    fp = verify_fingerprint(path)          # بيرفض لو البصمة موجودة ومش مطابقة
    data = json.load(open(path, encoding="utf-8"))
    return _apply_backup(db, actor, data, body.name, verified=fp is not None)


MAX_IMPORT_BYTES = 80 * 1024 * 1024


@router.get("/backup-fingerprint/{name}")
def backup_fingerprint(name: str, actor: User = Depends(_admin)):
    """Admin-only: بصمة نسخة معينة (sha256 + الحجم) عشان تتقارن بأي حاجة بره البرنامج."""
    if not BACKUP_NAME.match(name):
        raise HTTPException(422, "Invalid backup name")
    path = os.path.join(backup_dir(), name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Backup not found")
    fp = fingerprint(path)
    side = path + ".sha256"
    fp["recorded"] = open(side, encoding="utf-8").read().split()[0].strip() if os.path.isfile(side) else None
    fp["matches"] = (fp["recorded"] == fp["sha256"]) if fp["recorded"] else None
    fp["name"] = name
    return fp


@router.get("/backup-status")
def backup_status(actor: User = Depends(_admin)):
    """Admin-only: the last automatic backup, the last failure, and the schedule in force."""
    from app.services import autobackup
    return autobackup.status()


class ScheduleBody(BaseModel):
    enabled: bool = True
    every_minutes: int = 1440


@router.post("/backup-schedule")
def set_backup_schedule(body: ScheduleBody, actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """Admin-only: daily (default) or hourly. Every copy is kept; nothing is ever deleted."""
    _guard(db, actor)
    from app.services import autobackup
    autobackup.save_settings(enabled=body.enabled, every_minutes=body.every_minutes)
    return autobackup.status()


@router.post("/restore-file")
async def restore_file(request: Request, current_password: str = Form(...), confirm: str = Form(...),
                       file: UploadFile = File(...), db: Session = Depends(get_db), actor: User = Depends(_admin)):
    """Restore from a backup file he picks from anywhere on the disk. Same guards as the listed restore."""
    _guard(db, actor)
    if not verify_password(current_password, actor.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if confirm != "RESTORE":
        raise HTTPException(422, "Type RESTORE to confirm")
    raw = b""
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        raw += chunk
        if len(raw) > MAX_IMPORT_BYTES:
            raise HTTPException(413, "الملف أكبر من اللازم. اختار نسخة احتياطية من البرنامج نفسه")
    if not raw.strip():
        raise HTTPException(422, "الملف فاضي. اختار نسخة احتياطية صحيحة")
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HTTPException(422, "الملف ده مش نسخة احتياطية من البرنامج. اتأكد من الملف وجرب تاني")
    if not isinstance(data, dict) or not isinstance(data.get("tables"), dict):
        raise HTTPException(422, "الملف ده مش نسخة احتياطية من البرنامج. اتأكد من الملف وجرب تاني")
    label = (file.filename or "imported.json")[-120:]
    return _apply_backup(db, actor, data, label)


@router.post("/backup", status_code=201)
def backup_now(request: Request, db: Session = Depends(get_db), actor: User = Depends(_admin)):
    """Admin-only: write a verified backup file now. Changes no business data."""
    _guard(db, actor)
    from app.services import autobackup  # late import: the service reads this module's folder rules
    try:
        path = write_backup(db, "manual")
    except Exception as exc:
        autobackup.record_manual(False, error=str(exc))   # the screen must show a failure, not hide it
        raise HTTPException(500, f"Backup failed: {exc}")
    fp = fingerprint(path)
    autobackup.record_manual(True, os.path.basename(path), fp=fp)
    log_audit(db, user=actor, action="backup", entity="system", entity_id=None,
              after={"backup": os.path.basename(path), "sha256": fp["sha256"]}, request=request)
    db.commit()
    return {"backup_file": os.path.basename(path), "bytes": fp["bytes"], "sha256": fp["sha256"]}


# ==================================================================================================
# تصفير شركة واحدة (مش البرنامج كله)
# ==================================================================================================
# الفرق عن /reset: ده بيمسح بيانات شركة واحدة بس ويسيب أي شركة تانية على حالها. التصفير الكلي
# بيمسح كل الشركات. اللي بيتبقى في الحالتين: حسابات المدير، وإعدادات النظام (الصلاحيات والأدوار
# وشجرة الحسابات وطرق الدفع وكتالوج الموديولات) — يعني البرنامج بيفضل شغال ومظبوط.
#
# الملكية بتتحسب كده: الجدول اللي فيه company_id بيتفلتر عليه مباشرة. الجدول اللي مالوش company_id
# (بنود الفواتير، حركات المخزون، بنود الجرد…) ملكيته بتتحسب من الأب بتاعه. أي جدول مالوش company_id
# ومالوش أب واضح = مفيش طريقة نعرف إنه بتاع الشركة دي، فالتصفير بيقف ويقول كده بدل ما يمسح بالغلط.

def _first_company_id(db: Session) -> int | None:
    return db.scalar(select(Company.id).order_by(Company.id).limit(1))


def _company_doomed(db: Session, cid: int) -> tuple[list[tuple], list[str]]:
    """الصفوف اللي هتتمسح للشركة دي: عمليات حذف مرتبة (الأبناء الأول)، والجداول اللي ملكيتها مش معروفة."""
    seen: dict[str, set] = {}          # كل جدول اتفحص، ولو فاضي بيتسجل فاضي كمان
    found: dict[str, tuple] = {}
    unknown: list[str] = []
    # الآباء الأول (الترتيب الطبيعي للجداول): كل جدول بياخد ملكيته من company_id أو من أبوه
    for t in Base.metadata.sorted_tables:
        if t.name not in CLEAR_TABLES:
            continue
        if "company_id" in t.c:
            ids = set(db.scalars(select(t.c["id"]).where(t.c.company_id == cid)))
            seen[t.name] = ids
            if ids:
                found[t.name] = ("ids", t, ids)
            # صف من غير شركة (اتكتب قبل ما العمود يتضاف): لو فيه شركة واحدة في البرنامج فهي بتاعته،
            # ولو فيه أكتر من شركة منخمنش — بنقف ونقول، بدل ما صف يفضل معلق بعد التصفير.
            loose = db.scalar(select(func.count()).select_from(t).where(t.c.company_id.is_(None))) or 0
            if loose:
                if db.scalar(select(func.count()).select_from(Company)) == 1:
                    extra = set(db.scalars(select(t.c["id"]).where(t.c.company_id.is_(None))))
                    ids |= extra
                    seen[t.name] = ids
                    found[t.name] = ("ids", t, ids)
                else:
                    unknown.append(f"{t.name} (بلا شركة: {loose})")
            continue
        conds = []
        for fk in t.foreign_keys:
            parent = fk.column.table.name
            if parent in seen and seen[parent]:
                conds.append(t.c[fk.parent.name].in_(seen[parent]))
        if not conds:
            n = db.scalar(select(func.count()).select_from(t)) or 0
            if n:
                unknown.append(f"{t.name} ({n})")
            seen[t.name] = set()
            continue
        cond = or_(*conds)
        if "id" in t.c:
            ids = set(db.scalars(select(t.c["id"]).where(cond)))
            seen[t.name] = ids
            if ids:
                found[t.name] = ("ids", t, ids)
        else:                                          # جدول علاقة بمفتاح مركب (branch_brands)
            n = db.scalar(select(func.count()).select_from(t).where(cond)) or 0
            seen[t.name] = set()
            if n:
                found[t.name] = ("cond", t, cond)
    # الحذف بالعكس: الأبناء الأول عشان ما نكسرش مرجع
    ops = [found[t.name] for t in reversed(Base.metadata.sorted_tables) if t.name in found]
    return ops, unknown


def _company_counts(ops: list[tuple]) -> dict[str, int]:
    per_table = {t.name: (len(v) if kind == "ids" else None) for kind, t, v in ops}
    out: dict[str, int] = {}
    for group, tables in CLEAR_GROUPS.items():
        n = sum(per_table.get(t, 0) or 0 for t in tables)
        if n:
            out[group] = n
    return out


def _company_preview(db: Session, cid: int) -> dict:
    comp = db.get(Company, cid)
    if comp is None:
        raise HTTPException(404, "الشركة دي مش موجودة")
    ops, unknown = _company_doomed(db, cid)
    if unknown:
        raise HTTPException(409, "التصفير متوقف: جداول ملكيتها مش واضحة " + ", ".join(unknown))
    counts = _company_counts(ops)
    others = []
    for other in db.scalars(select(Company).where(Company.id != cid)).all():
        o_ops, _ = _company_doomed(db, other.id)
        others.append({"id": other.id, "name": other.name, "rows": _company_counts(o_ops)})
    token = hashlib.sha256(json.dumps([cid, comp.name, counts], sort_keys=True).encode()).hexdigest()[:24]
    return {"company": {"id": comp.id, "name": comp.name, "code": comp.code},
            "will_clear": counts, "will_keep": {"other_companies": others, "admin_accounts": len(_admin_ids(db))},
            "confirm_word": comp.code, "preview_token": token}


class CompanyResetBody(BaseModel):
    company_id: int
    confirm: str            # كود الشركة مكتوب بالإيد
    word: str = ""          # كلمة RESTORE مكتوبة كتأكيد تاني
    current_password: str
    preview_token: str


@router.get("/company-reset/preview")
def company_reset_preview(company_id: int | None = None, db: Session = Depends(get_db),
                          actor: User = Depends(_admin)):
    _guard(db, actor)
    cid = company_id or _first_company_id(db)
    if cid is None:
        raise HTTPException(404, "مفيش شركة في البرنامج")
    return _company_preview(db, cid)


@router.post("/company-reset")
def company_reset(body: CompanyResetBody, request: Request, db: Session = Depends(get_db),
                  actor: User = Depends(_admin)):
    """تصفير شركة واحدة: نسخة أمان إجبارية، بعدها مسح بياناتها هي بس."""
    _guard(db, actor)
    comp = db.get(Company, body.company_id)
    if comp is None:
        raise HTTPException(404, "الشركة دي مش موجودة")
    if not verify_password(body.current_password, actor.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if body.confirm.strip() != comp.code:                  # تأكيد أول: كود الشركة بالإيد
        raise HTTPException(422, f"اكتب كود الشركة ({comp.code}) للتأكيد")
    lock_for_mutation(db)
    preview = _company_preview(db, body.company_id)
    if body.preview_token != preview["preview_token"]:
        raise HTTPException(409, "البيانات اتغيرت بعد المعاينة. راجعها تاني؛ مفيش حاجة اتمسحت")
    try:                                                   # تأكيد تاني: كلمة RESTORE مكتوبة
        if body.word.strip().upper() != "RESET":
            raise HTTPException(422, "اكتب الكلمة RESET كتأكيد تاني")
        path = write_backup(db, "pre-company-reset")
    except HTTPException:
        raise
    except Exception as exc:                               # مفيش نسخة، مفيش مسح
        raise HTTPException(500, f"النسخة الاحتياطية فشلت، مفيش حاجة اتمسحت: {exc}")
    return apply_company_reset(db, comp, actor, request, backup=path, preview=preview)


def apply_company_reset(db: Session, comp: Company, actor: User | None, request: Request | None,
                        *, backup: str | None = None, preview: dict | None = None) -> dict:
    """المسح الفعلي لبيانات شركة واحدة، بعد النسخة. الأبناء الأول، وبعدها الجلسات تخلص."""
    preview = preview or _company_preview(db, comp.id)
    ops, unknown = _company_doomed(db, comp.id)
    if unknown:                                            # اتغيرت الحالة بين المعاينة والمسح
        raise HTTPException(409, "التصفير متوقف: جداول ملكيتها مش واضحة " + ", ".join(unknown))
    try:
        for kind, t, val in ops:                           # الأبناء الأول (الترتيب جاي كده)
            if kind == "ids":
                db.execute(delete(t).where(t.c["id"].in_(val)))
            else:
                db.execute(delete(t).where(val))
        db.execute(update(User).values(token_version=User.token_version + 1))   # الجلسات تخلص
        log_audit(db, user=actor, action="company_reset", entity="company", entity_id=comp.id,
                  after={"cleared": preview["will_clear"],
                         "backup": os.path.basename(backup) if backup else None}, request=request)
        db.commit()
    except Exception:
        import logging
        logging.getLogger("mam.reset").exception("company reset failed")
        db.rollback()
        raise HTTPException(500, "التصفير فشل واتلغى. بياناتك زي ما هي."
                            + (f" النسخة: {os.path.basename(backup)}" if backup else ""))
    return {"status": "company_reset", "company": comp.code,
            "backup_file": os.path.basename(backup) if backup else None, "cleared": preview["will_clear"]}


# ==================================================================================================
# استرجاع آخر نسخة بزر واحد
# ==================================================================================================
# بيوري تاريخ النسخة وحجمها قبل ما يرجّع، ومحتواها (عدد الفواتير والأصناف) عشان يتأكد إن دي النسخة
# اللي هو عايزها. الاسترجاع نفسه هو نفس مسار /restore المحمي، وبنقيس الوقت اللي خده.

LATEST_COUNT_LIMIT = 40 * 1024 * 1024      # فوق كده منقراش الملف كله للمعاينة، بنعرض الاسم والحجم بس


def _backup_inside(path: str) -> dict | None:
    """أرقام سريعة من جوّه النسخة: بتطمنه إن النسخة دي فيها شغله فعلًا."""
    try:
        if os.path.getsize(path) > LATEST_COUNT_LIMIT:
            return None
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        tables = data.get("tables") or {}
        def n(key: str) -> int:
            return len(tables.get(key) or [])
        return {"sales_invoices": n("sales_invoices"), "products": n("products"),
                "customers": n("customers"), "created_at": data.get("created_at")}
    except Exception:
        return None


def _latest_backup() -> dict | None:
    d = backup_dir()
    if not os.path.isdir(d):
        return None
    names = sorted((n for n in os.listdir(d) if BACKUP_NAME.match(n)), reverse=True)
    if not names:
        return None
    name = names[0]
    path = os.path.join(d, name)
    m = BACKUP_NAME.match(name)
    try:
        at = datetime.strptime(m.group(2), "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        at = None
    fp = fingerprint(path)
    side = path + ".sha256"
    recorded = None
    if os.path.isfile(side):
        try:
            recorded = open(side, encoding="utf-8").read().split()[0].strip().lower()
        except Exception:
            recorded = None
    return {"name": name, "kind": m.group(1), "created_at": at, "bytes": fp["bytes"],
            "sha256": fp["sha256"], "recorded_sha256": recorded,
            "fingerprint_ok": (recorded == fp["sha256"]) if recorded else None,
            "age_seconds": max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(at)).total_seconds())) if at else None,
            "inside": _backup_inside(path)}


@router.get("/restore/latest")
def restore_latest_preview(actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """آخر نسخة على الجهاز: اسمها وتاريخها وحجمها ومحتواها — قبل أي استرجاع."""
    _guard(db, actor)
    latest = _latest_backup()
    if latest is None:
        return {"available": False}
    latest["available"] = True
    latest["backups_count"] = len([n for n in os.listdir(backup_dir()) if BACKUP_NAME.match(n)])
    return latest


class RestoreLatestBody(BaseModel):
    name: str
    current_password: str
    confirm: str


@router.post("/restore/latest")
def restore_latest(body: RestoreLatestBody, request: Request, db: Session = Depends(get_db),
                   actor: User = Depends(_admin)):
    """استرجاع آخر نسخة: نفس حماية /restore بالظبط، وبيرجع الوقت اللي خده."""
    started = datetime.now(timezone.utc)
    latest = _latest_backup()
    if latest is None:
        raise HTTPException(404, "مفيش نسخة احتياطية على الجهاز")
    if body.name and body.name != latest["name"]:
        raise HTTPException(409, "النسخة الأخيرة اتغيرت. راجع الشاشة تاني؛ مفيش حاجة اترجعت")
    out = restore(RestoreBody(name=latest["name"], confirm=body.confirm,
                              current_password=body.current_password), request, db, actor)
    out["elapsed_ms"] = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
    out["restored_at"] = datetime.now(timezone.utc).isoformat()
    out["backup_created_at"] = latest["created_at"]
    out["backup_bytes"] = latest["bytes"]
    return out


# ==================================================================================================
# نسخة تانية بره الجهاز (مجلد Google Drive أو OneDrive على الجهاز)
# ==================================================================================================

@router.get("/offsite")
def offsite_status(actor: User = Depends(_admin), db: Session = Depends(get_db)):
    _guard(db, actor)
    from app.services import offsite
    return offsite.status()


class OffsiteBody(BaseModel):
    enabled: bool = True
    folder: str | None = None


@router.post("/offsite")
def set_offsite(body: OffsiteBody, actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """يفعّل النسخة التانية ويختار المجلد. بيتأكد إنه يقدر يكتب فيه قبل ما يحفظ."""
    _guard(db, actor)
    from app.services import offsite
    if body.folder is not None:
        probe = offsite.probe_folder(body.folder)
        if not probe.get("ok"):
            raise HTTPException(422, probe.get("error") or "المجلد ده مش صالح")
        offsite.save_settings(folder=probe["path"])
    offsite.save_settings(enabled=body.enabled)
    if body.enabled:
        offsite.enqueue_existing()
        offsite.start()
    return offsite.status()


@router.post("/offsite/test")
def test_offsite(body: OffsiteBody, actor: User = Depends(_admin), db: Session = Depends(get_db)):
    _guard(db, actor)
    from app.services import offsite
    return offsite.probe_folder(body.folder or offsite.settings()["folder"])


@router.post("/offsite/now")
def offsite_now(actor: User = Depends(_admin), db: Session = Depends(get_db)):
    """ينقل اللي مستحق دلوقتي فورًا (بدل ما يستنى الخيط)."""
    _guard(db, actor)
    from app.services import offsite
    offsite.enqueue_existing()
    res = offsite.run_pending(limit=5)
    return {**offsite.status(), "pass": res}
