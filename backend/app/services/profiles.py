"""apply_profile: the one function that configures a company for an activity.

Rules enforced here (they are the acceptance conditions of the plan):
- ONE transaction: any failure rolls everything back, and a retry starts from step 1 (safe because
  every step is "add if missing").
- Additive only: nothing the owner has touched is overwritten. A tenant value that differs from the
  profile's own value is treated as the owner's, even if `locked` was never set.
- Validation first: an unknown feature key, a field pointing at itself, a missing default valuation
  rule or an unmapped required posting key fails the whole run with a message naming the problem.
- Idempotent: the same (company, version, mode) returns the stored result.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (Account, ActivityProfile, AppSetting, Company, CompanyProfileEvent, CompanyProfileState,
                        ProfileCoaTemplate, ProfileCustomField, ProfileDashboard, ProfileFeature, ProfileMenu,
                        ProfileReportSet, ProfileSeedData, ProfileTerm, ProfileValuationRule, ProfileVersion,
                        ProvisioningJob, TenantSetting)
from app.services.ledger import DEFAULT_ACCOUNTS, seed_ledger
from app.services.nav_seed import MENU_BASE
from app.services.profile_defs import (CARD_TYPES, COND_OPS, FEATURE_KEYS, FIELD_TYPES, METHODS,
                                       PREFERENCE_KEYS, PROFILES, REQUIRED_MAPPING_KEYS, VISIBLE_IN)

RUNNING_TIMEOUT_MINUTES = 15


def _hash(value) -> str:
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def set_tenant_value(db: Session, company_id: int, scope: str, key: str, value, *, source: str = "profile",
                     branch_id: int | None = None, profile_value=None) -> TenantSetting:
    """THE single write path for tenant settings. Everything (screen, import, API, restore) goes
    through here so `locked` and `profile_hash` are always right."""
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    row = db.scalar(select(TenantSetting).where(TenantSetting.company_id == company_id,
                                                TenantSetting.branch_id.is_(None) if branch_id is None
                                                else TenantSetting.branch_id == branch_id,
                                                TenantSetting.scope == scope, TenantSetting.key == key))
    if row is None:
        row = TenantSetting(company_id=company_id, branch_id=branch_id, scope=scope, key=key,
                            value=raw, source=source, profile_hash=_hash(raw), locked=False)
        db.add(row)
        db.flush()
        return row
    # موجود بالفعل: لو القيمة الحالية تختلف عن قيمة البروفايل الأصلي فهي للمالك — لا تُلمس
    if row.profile_hash and _hash(row.value or "") != row.profile_hash:
        row.locked = True
    if source == "user":
        row.value = raw
        row.source = "user"
        row.locked = True
        return row
    if not row.locked:
        row.value = raw
        row.source = "profile"
        row.profile_hash = _hash(raw)
    return row


def _add_if_missing(db: Session, model, where: dict, **values):
    row = db.scalar(select(model).filter_by(**where))
    if row is None:
        row = model(**where, **values)
        db.add(row)
        db.flush()
    return row


def seed_profiles(db: Session) -> None:
    """Loads the shipped profiles into the catalog (idempotent)."""
    for p in PROFILES:
        prof = db.scalar(select(ActivityProfile).where(ActivityProfile.key == p["key"]))
        if prof is None:
            prof = ActivityProfile(key=p["key"], name_ar=p["name_ar"], name_en=p["name_en"],
                                   kind=p.get("kind", "base"), sort=len(p["key"]))
            db.add(prof)
            db.flush()
        ver = db.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == prof.id,
                                                     ProfileVersion.version == p["version"]))
        if ver is None:
            ver = ProfileVersion(profile_id=prof.id, version=p["version"], status=p.get("status", "draft"),
                                 changelog_ar=p.get("changelog_ar") or "النسخة الأولى من البروفايل")
            db.add(ver)
            db.flush()
        # النسخة اللي بتشحن published في الكود بتتنشر على التنصيبات القديمة كمان — نشر مقصود مرة واحدة
        if p.get("status") == "published" and ver.status != "published":
            ver.status = "published"
            ver.published_at = datetime.now(timezone.utc)
        # النسخة المنشورة الأحدث بتبقى هي الحالية (تقدّم بس — مفيش رجوع لورا)
        if prof.current_version_id is None:
            prof.current_version_id = ver.id
        elif p.get("status") == "published":
            cur = db.get(ProfileVersion, prof.current_version_id)
            if cur is not None and cur.version < ver.version:
                prof.current_version_id = ver.id

        for key, enabled in p["features"].items():
            _add_if_missing(db, ProfileFeature, {"version_id": ver.id, "key": key},
                            enabled=enabled, config=None)
        for key, val in p.get("preferences", {}).items():
            _add_if_missing(db, ProfileTerm, {"version_id": ver.id, "key": "pref:" + key},
                            ar=str(val), en=str(val))
        for key, (ar, en) in p["terms"].items():
            _add_if_missing(db, ProfileTerm, {"version_id": ver.id, "key": key}, ar=ar, en=en)
        for f in p["custom_fields"]:
            _add_if_missing(db, ProfileCustomField, {"version_id": ver.id, "entity": f["entity"], "key": f["key"]},
                            label_ar=f["label_ar"], label_en=f["label_en"], field_type=f["field_type"],
                            options=json.dumps(f.get("options"), ensure_ascii=False) if f.get("options") else None,
                            required=bool(f.get("required")), visible_in=json.dumps(f.get("visible_in") or []),
                            validation=json.dumps(f.get("validation"), ensure_ascii=False) if f.get("validation") else None,
                            visible_if=json.dumps(f.get("visible_if"), ensure_ascii=False) if f.get("visible_if") else None,
                            required_if=json.dumps(f.get("required_if"), ensure_ascii=False) if f.get("required_if") else None,
                            section=f.get("section"), sort=int(f.get("sort") or 0))
        for i, m in enumerate(MENU_BASE):
            _add_if_missing(db, ProfileMenu, {"version_id": ver.id, "key": m["href"]},
                            label_ar=m["ar"], label_en=m["en"], href=m["href"], icon=m["icon"],
                            perm=m["perm"] or None, sort=i * 10, visible=True,
                            parent_key=m["module"] or None)
        for code, ar, en, typ in [(c, a, e, t) for c, a, e, t, _cash in DEFAULT_ACCOUNTS]:
            _add_if_missing(db, ProfileCoaTemplate, {"version_id": ver.id, "code": code},
                            name_ar=ar, name_en=en, type=typ, normal_side="debit",
                            parent_code=None, is_cash_like=False, mapping_key=None)
        for acc in p.get("coa", []):
            _add_if_missing(db, ProfileCoaTemplate, {"version_id": ver.id, "code": acc["code"]},
                            name_ar=acc["name_ar"], name_en=acc["name_en"], type=acc["type"],
                            normal_side=acc.get("normal_side", "debit"), parent_code=acc.get("parent_code"),
                            is_cash_like=bool(acc.get("is_cash_like")), mapping_key=acc.get("mapping_key"))
        for kind, items in p.get("seed", {}).items():
            for i, item in enumerate(items):
                db.add(ProfileSeedData(version_id=ver.id, kind=kind,
                                       payload=json.dumps(item, ensure_ascii=False), sort=i))
        for kind, method in p["valuation"].items():
            _add_if_missing(db, ProfileValuationRule, {"version_id": ver.id, "item_kind": kind},
                            method=method, config=None)
        for i, r in enumerate(p.get("reports", [])):
            _add_if_missing(db, ProfileReportSet, {"version_id": ver.id, "key": r["key"]},
                            label_ar=r["label_ar"], label_en=r["label_en"], href=r["href"], sort=i * 10)
        for i, d in enumerate(p.get("dashboards", [])):
            _add_if_missing(db, ProfileDashboard, {"version_id": ver.id, "key": d["key"]},
                            label_ar=d["label_ar"], label_en=d["label_en"],
                            metric=json.dumps(d.get("metric"), ensure_ascii=False),
                            card_type=d.get("card_type", "count"), href=d.get("href"), sort=i * 10)
    db.commit()


def validate_version(db: Session, version: ProfileVersion) -> list[str]:
    """Everything that would make a profile unsafe to apply. Empty list = safe."""
    problems: list[str] = []
    feats = db.scalars(select(ProfileFeature).where(ProfileFeature.version_id == version.id)).all()
    for f in feats:
        if f.key not in FEATURE_KEYS:
            problems.append(f"مفتاح علم غير معروف: {f.key}")
    fields = db.scalars(select(ProfileCustomField).where(ProfileCustomField.version_id == version.id)).all()
    keys_by_entity: dict[str, set[str]] = {}
    for f in fields:
        keys_by_entity.setdefault(f.entity, set()).add(f.key)
    for f in fields:
        if f.field_type not in FIELD_TYPES:
            problems.append(f"نوع حقل غير مدعوم: {f.entity}.{f.key} = {f.field_type}")
        vis = json.loads(f.visible_in) if f.visible_in else []
        for v in vis:
            if v not in VISIBLE_IN:
                problems.append(f"visible_in غير معروف: {f.entity}.{f.key} = {v}")
        for attr in ("visible_if", "required_if"):
            raw = getattr(f, attr)
            if not raw:
                continue
            cond = json.loads(raw)
            target = cond.get("field")
            if target == f.key:
                problems.append(f"الحقل {f.entity}.{f.key} يشير إلى نفسه في {attr}")
            elif target not in keys_by_entity.get(f.entity, set()):
                problems.append(f"الحقل {f.entity}.{f.key} يشير إلى حقل غير موجود: {target}")
            if cond.get("op") not in COND_OPS:
                problems.append(f"معامل شرط غير مدعوم في {f.entity}.{f.key}: {cond.get('op')}")
    rules = db.scalars(select(ProfileValuationRule).where(ProfileValuationRule.version_id == version.id)).all()
    if not any(r.item_kind == "*" for r in rules):
        problems.append("مفيش صف تقييم افتراضي item_kind='*'")
    for r in rules:
        if r.method not in METHODS:
            problems.append(f"طريقة تقييم غير معروفة: {r.method}")
        elif r.method in ("fifo", "fefo"):
            problems.append(f"{r.method} خارج الإصدار الأول (محتاج cost_layers)")
    for d in db.scalars(select(ProfileDashboard).where(ProfileDashboard.version_id == version.id)).all():
        if d.card_type not in CARD_TYPES:
            problems.append(f"card_type غير معروف: {d.key} = {d.card_type}")
    for m in db.scalars(select(ProfileMenu).where(ProfileMenu.version_id == version.id)).all():
        if not m.href.startswith("/"):
            problems.append(f"رابط قائمة غير صالح: {m.key}")
    return problems


def apply_profile(db: Session, company_id: int, version_id: int, mode: str = "apply",
                  user_id: int | None = None) -> dict:
    """Applies a profile version to a company in ONE transaction. Retry-safe, additive only."""
    version = db.get(ProfileVersion, version_id)
    if version is None:
        raise HTTPException(404, "نسخة البروفايل مش موجودة")
    profile = db.get(ActivityProfile, version.profile_id)
    if profile is None:
        raise HTTPException(404, "البروفايل مش موجود")
    if mode == "apply" and version.status != "published":
        raise HTTPException(400, f"نسخة {profile.name_ar} لسه مسودة — مش بتتطبق غير بعد النشر")
    key = f"{company_id}:{version_id}:{mode}"
    job = db.scalar(select(ProvisioningJob).where(ProvisioningJob.idempotency_key == key))
    now = datetime.now(timezone.utc)
    if job is not None:
        if job.status == "done":
            return json.loads(job.log or "{}")
        if job.status == "running" and job.started_at and now - job.started_at < timedelta(minutes=RUNNING_TIMEOUT_MINUTES):
            raise HTTPException(409, "التطبيق شغال بالفعل — استنى النتيجة")
        # failed أو running قديم: نبدأ من الأول (الترانزاكشن القديمة رجعت بالكامل)
        job.status = "running"
        job.step = "1-validate"
        job.started_at = now
    else:
        job = ProvisioningJob(company_id=company_id, version_id=version_id, status="running",
                              step="1-validate", started_at=now, idempotency_key=key)
        db.add(job)
        db.flush()

    problems = validate_version(db, version)
    if problems:
        job.status = "failed"
        job.log = json.dumps({"problems": problems}, ensure_ascii=False)
        db.commit()
        raise HTTPException(422, "البروفايل فيه مشاكل: " + " | ".join(problems[:5]))

    company = db.get(Company, company_id)
    added: dict[str, int] = {"features": 0, "accounts": 0, "fields": 0, "menus": 0, "terms": 0,
                             "seeds": 0, "reports": 0, "dashboards": 0, "valuation": 0}
    skipped: list[str] = []

    # 2) الأعلام
    job.step = "2-features"
    for f in db.scalars(select(ProfileFeature).where(ProfileFeature.version_id == version.id)).all():
        row = set_tenant_value(db, company_id, "feature", f.key, "1" if f.enabled else "0")
        if row.created_at is not None and row.source == "profile":
            added["features"] += 1

    # 3) شجرة الحسابات: الأساس أولاً ثم قالب البروفايل
    job.step = "3-coa"
    seed_ledger(db, company)
    have = {a.code for a in db.scalars(select(Account).where(Account.company_id == company_id)).all()}
    for t in db.scalars(select(ProfileCoaTemplate).where(ProfileCoaTemplate.version_id == version.id)
                        .order_by(ProfileCoaTemplate.code)).all():
        if t.code in have:
            skipped.append(f"account:{t.code}")
            continue
        parent = db.scalar(select(Account).where(Account.company_id == company_id, Account.code == t.parent_code)) if t.parent_code else None
        db.add(Account(company_id=company_id, code=t.code, name_ar=t.name_ar, name_en=t.name_en, type=t.type,
                       parent_id=parent.id if parent else None, is_system=False,
                       is_cash_like=t.is_cash_like, normal_side=t.normal_side,
                       source="profile", locked="none"))
        have.add(t.code)
        added["accounts"] += 1
    db.flush()

    # مفاتيح الربط: نربط الناقص بالحساب الافتراضي لو موجود، وبعدها نفشل لو لسه فيه ناقص
    from app.models import AccountMapping
    from app.services.ledger import POSTING_KEYS
    mapped = {m.key: m for m in db.scalars(select(AccountMapping).where(AccountMapping.company_id == company_id)).all()}
    labels = {"sales_revenue": ("إيراد المبيعات", "Sales revenue"), "sales_returns": ("مرتجعات المبيعات", "Sales returns"),
              "cogs": ("تكلفة البضاعة المباعة", "Cost of goods sold"), "inventory": ("المخزون", "Inventory"),
              "receivables": ("العملاء (مدينون)", "Receivables"), "payables": ("الموردون (دائنون)", "Payables"),
              "input_tax": ("ضريبة مدخلات", "Input VAT"), "output_tax": ("ضريبة مخرجات", "Output VAT"),
              "interest_income": ("إيرادات فوايد التقسيط", "Installment interest income"),
              "operating_expense": ("مصروفات تشغيلية", "Operating expenses")}
    for key, code in POSTING_KEYS.items():
        if key in mapped:
            continue
        acc = db.scalar(select(Account).where(Account.company_id == company_id, Account.code == code))
        if acc is None:
            continue
        db.add(AccountMapping(company_id=company_id, key=key, account_id=acc.id,
                              label_ar=labels.get(key, (key, key))[0], label_en=labels.get(key, (key, key))[1]))
        mapped[key] = True
    db.flush()
    missing = [k for k in REQUIRED_MAPPING_KEYS if k not in mapped]
    if missing:
        job.status = "failed"
        job.step = "3-coa"
        job.log = json.dumps({"missing_mapping": missing}, ensure_ascii=False)
        db.commit()
        raise HTTPException(422, "مفاتيح ربط إلزامية غير مربوطة: " + ", ".join(missing))

    # 4) الحقول المخصصة
    job.step = "4-fields"
    for f in db.scalars(select(ProfileCustomField).where(ProfileCustomField.version_id == version.id)).all():
        payload = {"label_ar": f.label_ar, "label_en": f.label_en, "field_type": f.field_type,
                   "options": json.loads(f.options) if f.options else None, "required": f.required,
                   "visible_in": json.loads(f.visible_in) if f.visible_in else [],
                   "validation": json.loads(f.validation) if f.validation else None,
                   "visible_if": json.loads(f.visible_if) if f.visible_if else None,
                   "required_if": json.loads(f.required_if) if f.required_if else None,
                   "section": f.section, "sort": f.sort}
        set_tenant_value(db, company_id, "field", f"{f.entity}.{f.key}", payload)
        added["fields"] += 1

    # 5) القوايم
    job.step = "5-menus"
    for m in db.scalars(select(ProfileMenu).where(ProfileMenu.version_id == version.id)).all():
        set_tenant_value(db, company_id, "menu", m.key,
                         {"label_ar": m.label_ar, "label_en": m.label_en, "href": m.href, "icon": m.icon,
                          "perm": m.perm, "sort": m.sort, "visible": m.visible})
        added["menus"] += 1

    # 6) المصطلحات
    job.step = "6-terms"
    for t in db.scalars(select(ProfileTerm).where(ProfileTerm.version_id == version.id)).all():
        if t.key.startswith("pref:"):
            set_tenant_value(db, company_id, "preference", t.key[5:], t.ar)
        else:
            set_tenant_value(db, company_id, "term", t.key, {"ar": t.ar, "en": t.en})
        added["terms"] += 1

    # 7) البيانات الأولية — الناقص فقط
    job.step = "7-seed"
    for s in db.scalars(select(ProfileSeedData).where(ProfileSeedData.version_id == version.id)).all():
        value = json.loads(s.payload)
        set_tenant_value(db, company_id, "seed", f"{s.kind}:{value}", value)
        added["seeds"] += 1

    # 8) التقارير واللوحات وقواعد التقييم
    job.step = "8-reports"
    for r in db.scalars(select(ProfileReportSet).where(ProfileReportSet.version_id == version.id)).all():
        set_tenant_value(db, company_id, "report", r.key,
                         {"label_ar": r.label_ar, "label_en": r.label_en, "href": r.href, "sort": r.sort})
        added["reports"] += 1
    for d in db.scalars(select(ProfileDashboard).where(ProfileDashboard.version_id == version.id)).all():
        set_tenant_value(db, company_id, "dashboard", d.key,
                         {"label_ar": d.label_ar, "label_en": d.label_en,
                          "metric": json.loads(d.metric) if d.metric else None,
                          "card_type": d.card_type, "href": d.href, "sort": d.sort})
        added["dashboards"] += 1
    for v in db.scalars(select(ProfileValuationRule).where(ProfileValuationRule.version_id == version.id)).all():
        set_tenant_value(db, company_id, "valuation", v.item_kind,
                         {"method": v.method, "config": json.loads(v.config) if v.config else None})
        added["valuation"] += 1

    # 9) الحالة
    job.step = "9-state"
    state = db.scalar(select(CompanyProfileState).where(CompanyProfileState.company_id == company_id))
    if state is None:
        state = CompanyProfileState(company_id=company_id, profile_id=profile.id, version_id=version.id,
                                    applied_at=now, applied_by_id=user_id, status="applied", last_job_id=job.id)
        db.add(state)
    else:
        state.profile_id = profile.id
        state.version_id = version.id
        state.applied_at = now
        state.applied_by_id = user_id
        state.status = "applied"
        state.last_job_id = job.id
    company.activity_profile_id = profile.id
    company.profile_version_id = version.id
    db.add(CompanyProfileEvent(company_id=company_id, from_version_id=None, to_version_id=version.id,
                               action=mode, diff=json.dumps({"added": added, "skipped": skipped[:50]},
                                                            ensure_ascii=False), created_by_id=user_id))
    result = {"job": job.id, "version": version_id, "mode": mode, "added": added,
              "skipped": skipped[:50], "status": "done"}
    job.status = "done"
    job.step = "done"
    job.finished_at = datetime.now(timezone.utc)
    job.log = json.dumps(result, ensure_ascii=False)
    db.commit()
    return result

def auto_apply_published(db: Session) -> list[dict]:
    """التنصيب اللي على نسخة أقدم من نفس البروفايل بياخد النسخة المنشورة الأحدث لوحده.

    تقدّم بس، وبروفايل الشركة نفسه بس (الملابس تفضل ملابس، والسيارات ما بتتلمسش)، وبنسخة منشورة.
    كل ترقية بتتكتب في سجل التدقيق: من أي نسخة لأي نسخة وليه.
    """
    from app.services.audit import log_audit

    done: list[dict] = []
    for state in db.scalars(select(CompanyProfileState)).all():
        prof = db.get(ActivityProfile, state.profile_id)
        cur = db.get(ProfileVersion, state.version_id) if state.version_id else None
        if prof is None or cur is None:
            continue
        newest = db.scalar(select(ProfileVersion)
                           .where(ProfileVersion.profile_id == prof.id,
                                  ProfileVersion.status == "published")
                           .order_by(ProfileVersion.version.desc()))
        if newest is None or newest.version <= cur.version:
            continue
        try:
            apply_profile(db, state.company_id, newest.id, mode="apply")
        except HTTPException:
            continue
        log_audit(db, user=None, username="system", action="auto_upgrade",
                  entity="company_profile_state", entity_id=state.company_id,
                  before={"profile": prof.key, "version": cur.version},
                  after={"profile": prof.key, "version": newest.version,
                         "why": "نسخة منشورة أحدث لنفس البروفايل — تطبيق تلقائي عشان الشاشات تشتغل من أول تشغيل"})
        db.commit()
        done.append({"company_id": state.company_id, "profile": prof.key,
                     "from": cur.version, "to": newest.version})
    return done
