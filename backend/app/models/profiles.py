"""Activity profiles: the configuration package a company gets at signup.

One code base, one schema. A profile is data: features, chart of accounts, custom fields, menus,
dashboards, terms, seed data, report sets and valuation rules. Applying it to a company is
additive only — nothing the owner has edited is ever overwritten.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String,
                        Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin

PROFILE_KINDS = ("base", "addon")
VERSION_STATUS = ("draft", "published", "retired")
FIELD_TYPES = ("text", "number", "decimal", "date", "datetime", "select", "multiselect", "bool",
               "image", "barcode", "json")
VALUATION_METHODS = ("weighted_average", "specific_identification", "fifo", "fefo")


class ActivityProfile(IdMixin, TimestampMixin, Base):
    __tablename__ = "activity_profiles"
    __table_args__ = (UniqueConstraint("key"),)
    key: Mapped[str] = mapped_column(String(40))
    name_ar: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(10), default="base", server_default="base")
    parent_key: Mapped[str | None] = mapped_column(String(40))
    current_version_id: Mapped[int | None] = mapped_column(PK, ForeignKey("profile_versions.id", use_alter=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProfileVersion(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_versions"
    __table_args__ = (UniqueConstraint("profile_id", "version"),)
    profile_id: Mapped[int] = mapped_column(PK, ForeignKey("activity_profiles.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="draft", server_default="draft", index=True)
    changelog_ar: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProfileFeature(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_features"
    __table_args__ = (UniqueConstraint("version_id", "key"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    config: Mapped[str | None] = mapped_column(Text)   # JSON


class ProfileCoaTemplate(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_coa_templates"
    __table_args__ = (UniqueConstraint("version_id", "code"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name_ar: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(20))
    normal_side: Mapped[str] = mapped_column(String(6), default="debit", server_default="debit")
    parent_code: Mapped[str | None] = mapped_column(String(20))
    is_cash_like: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    mapping_key: Mapped[str | None] = mapped_column(String(40))


class ProfileCustomField(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_custom_fields"
    __table_args__ = (UniqueConstraint("version_id", "entity", "key"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    entity: Mapped[str] = mapped_column(String(20))
    key: Mapped[str] = mapped_column(String(60))
    label_ar: Mapped[str] = mapped_column(String(120))
    label_en: Mapped[str] = mapped_column(String(120))
    field_type: Mapped[str] = mapped_column(String(20))
    options: Mapped[str | None] = mapped_column(Text)      # JSON list
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    visible_in: Mapped[str | None] = mapped_column(Text)   # JSON list
    validation: Mapped[str | None] = mapped_column(Text)   # JSON
    visible_if: Mapped[str | None] = mapped_column(Text)   # JSON
    required_if: Mapped[str | None] = mapped_column(Text)  # JSON
    section: Mapped[str | None] = mapped_column(String(60))
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProfileMenu(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_menus"
    __table_args__ = (UniqueConstraint("version_id", "key"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    parent_key: Mapped[str | None] = mapped_column(String(60))
    key: Mapped[str] = mapped_column(String(60))
    label_ar: Mapped[str] = mapped_column(String(120))
    label_en: Mapped[str] = mapped_column(String(120))
    href: Mapped[str] = mapped_column(String(200))
    icon: Mapped[str | None] = mapped_column(String(40))
    perm: Mapped[str | None] = mapped_column(String(60))
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    visible: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    badge_source: Mapped[str | None] = mapped_column(String(60))


class ProfileDashboard(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_dashboards"
    __table_args__ = (UniqueConstraint("version_id", "key"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    label_ar: Mapped[str] = mapped_column(String(120))
    label_en: Mapped[str] = mapped_column(String(120))
    metric: Mapped[str | None] = mapped_column(Text)       # JSON {source, name, args}
    card_type: Mapped[str] = mapped_column(String(20), default="count", server_default="count")
    href: Mapped[str | None] = mapped_column(String(200))
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProfileTerm(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_terms"
    __table_args__ = (UniqueConstraint("version_id", "key"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    ar: Mapped[str] = mapped_column(String(120))
    en: Mapped[str] = mapped_column(String(120))


class ProfileSeedData(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_seed_data"
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[str] = mapped_column(Text)             # JSON
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProfileReportSet(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_report_sets"
    __table_args__ = (UniqueConstraint("version_id", "key"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    label_ar: Mapped[str] = mapped_column(String(120))
    label_en: Mapped[str] = mapped_column(String(120))
    href: Mapped[str] = mapped_column(String(200))
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProfileValuationRule(IdMixin, TimestampMixin, Base):
    __tablename__ = "profile_valuation_rules"
    __table_args__ = (UniqueConstraint("version_id", "item_kind"),)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"), index=True)
    item_kind: Mapped[str] = mapped_column(String(30))     # '*' = default
    method: Mapped[str] = mapped_column(String(30))
    config: Mapped[str | None] = mapped_column(Text)


class CompanyProfileState(IdMixin, TimestampMixin, Base):
    __tablename__ = "company_profile_state"
    __table_args__ = (UniqueConstraint("company_id"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    profile_id: Mapped[int] = mapped_column(PK, ForeignKey("activity_profiles.id"))
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(12), default="applied", server_default="applied")
    last_job_id: Mapped[int | None] = mapped_column(PK)
    pending_version_id: Mapped[int | None] = mapped_column(PK, ForeignKey("profile_versions.id"))


class CompanyProfileEvent(IdMixin, TimestampMixin, Base):
    __tablename__ = "company_profile_events"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    from_version_id: Mapped[int | None] = mapped_column(PK)
    to_version_id: Mapped[int | None] = mapped_column(PK)
    action: Mapped[str] = mapped_column(String(20), index=True)
    diff: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))


class TenantSetting(IdMixin, TimestampMixin, Base):
    """The values the screen actually reads. One row per (company, branch, scope, key)."""
    __tablename__ = "tenant_settings"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"), index=True)
    scope: Mapped[str] = mapped_column(String(20), index=True)
    key: Mapped[str] = mapped_column(String(60))
    value: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), default="profile", server_default="profile")
    profile_hash: Mapped[str | None] = mapped_column(String(64))
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class ProvisioningJob(IdMixin, TimestampMixin, Base):
    __tablename__ = "provisioning_jobs"
    __table_args__ = (UniqueConstraint("idempotency_key"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    version_id: Mapped[int] = mapped_column(PK, ForeignKey("profile_versions.id"))
    status: Mapped[str] = mapped_column(String(12), default="running", server_default="running", index=True)
    step: Mapped[str | None] = mapped_column(String(40))
    log: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(80))


class CustomFieldValue(IdMixin, TimestampMixin, Base):
    __tablename__ = "custom_field_values"
    __table_args__ = (UniqueConstraint("company_id", "entity", "entity_id", "field_key"),
                      CheckConstraint("entity <> '' AND field_key <> ''", name="cfv_keys_not_empty"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    entity: Mapped[str] = mapped_column(String(20), index=True)
    entity_id: Mapped[int] = mapped_column(PK, index=True)
    field_key: Mapped[str] = mapped_column(String(60))
    value_text: Mapped[str | None] = mapped_column(Text)
    value_number: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    value_date: Mapped[date | None] = mapped_column(Date)
    value_bool: Mapped[bool | None] = mapped_column(Boolean)
    value_json: Mapped[str | None] = mapped_column(Text)
