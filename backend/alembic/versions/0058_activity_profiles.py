"""Activity profiles: catalog, company state, tenant settings, provisioning jobs, custom field values.

Additive only: new tables and two nullable columns on companies. Nothing existing changes.
"""
import sqlalchemy as sa
from alembic import op

revision = "0058_activity_profiles"
down_revision = "0057_free_text_labels"
branch_labels = None
depends_on = None


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if "activity_profile_id" not in _cols("companies"):
        op.add_column("companies", sa.Column("activity_profile_id", sa.Integer, nullable=True))
    if "profile_version_id" not in _cols("companies"):
        op.add_column("companies", sa.Column("profile_version_id", sa.Integer, nullable=True))

    t = _tables()
    if "activity_profiles" not in t:
        op.create_table("activity_profiles",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("key", sa.String(40), nullable=False, unique=True),
            sa.Column("name_ar", sa.String(120), nullable=False), sa.Column("name_en", sa.String(120), nullable=False),
            sa.Column("kind", sa.String(10), server_default="base"),
            sa.Column("parent_key", sa.String(40)),
            sa.Column("current_version_id", sa.Integer),
            sa.Column("is_active", sa.Boolean, server_default="1"),
            sa.Column("sort", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "profile_versions" not in t:
        op.create_table("profile_versions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("profile_id", sa.Integer, sa.ForeignKey("activity_profiles.id"), nullable=False, index=True),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("status", sa.String(12), server_default="draft", index=True),
            sa.Column("changelog_ar", sa.Text),
            sa.Column("published_at", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("profile_id", "version", name="uq_profile_version"))
    for name, cols in {
        "profile_features": [("key", sa.String(60)), ("enabled", sa.Boolean), ("config", sa.Text)],
        "profile_terms": [("key", sa.String(60)), ("ar", sa.String(120)), ("en", sa.String(120))],
        "profile_report_sets": [("key", sa.String(60)), ("label_ar", sa.String(120)), ("label_en", sa.String(120)),
                                ("href", sa.String(200)), ("sort", sa.Integer)],
        "profile_valuation_rules": [("item_kind", sa.String(30)), ("method", sa.String(30)), ("config", sa.Text)],
    }.items():
        if name not in t:
            op.create_table(name,
                sa.Column("id", sa.Integer, primary_key=True),
                sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False, index=True),
                *[sa.Column(c, k) for c, k in cols],
                sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
                sa.Column("updated_at", sa.DateTime(timezone=True)),
                sa.UniqueConstraint("version_id", cols[0][0], name=f"uq_{name}_key"))
    if "profile_coa_templates" not in t:
        op.create_table("profile_coa_templates",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False, index=True),
            sa.Column("code", sa.String(20), nullable=False), sa.Column("name_ar", sa.String(200), nullable=False),
            sa.Column("name_en", sa.String(200), nullable=False), sa.Column("type", sa.String(20), nullable=False),
            sa.Column("normal_side", sa.String(6), server_default="debit"), sa.Column("parent_code", sa.String(20)),
            sa.Column("is_cash_like", sa.Boolean, server_default="0"), sa.Column("mapping_key", sa.String(40)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("version_id", "code", name="uq_profile_coa"))
    if "profile_custom_fields" not in t:
        op.create_table("profile_custom_fields",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False, index=True),
            sa.Column("entity", sa.String(20), nullable=False), sa.Column("key", sa.String(60), nullable=False),
            sa.Column("label_ar", sa.String(120), nullable=False), sa.Column("label_en", sa.String(120), nullable=False),
            sa.Column("field_type", sa.String(20), nullable=False), sa.Column("options", sa.Text),
            sa.Column("required", sa.Boolean, server_default="0"), sa.Column("visible_in", sa.Text),
            sa.Column("validation", sa.Text), sa.Column("visible_if", sa.Text), sa.Column("required_if", sa.Text),
            sa.Column("section", sa.String(60)), sa.Column("sort", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("version_id", "entity", "key", name="uq_profile_field"))
    if "profile_menus" not in t:
        op.create_table("profile_menus",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False, index=True),
            sa.Column("parent_key", sa.String(60)), sa.Column("key", sa.String(60), nullable=False),
            sa.Column("label_ar", sa.String(120), nullable=False), sa.Column("label_en", sa.String(120), nullable=False),
            sa.Column("href", sa.String(200), nullable=False), sa.Column("icon", sa.String(40)),
            sa.Column("perm", sa.String(60)), sa.Column("sort", sa.Integer, server_default="0"),
            sa.Column("visible", sa.Boolean, server_default="1"), sa.Column("badge_source", sa.String(60)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("version_id", "key", name="uq_profile_menu"))
    if "profile_dashboards" not in t:
        op.create_table("profile_dashboards",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False, index=True),
            sa.Column("key", sa.String(60), nullable=False), sa.Column("label_ar", sa.String(120), nullable=False),
            sa.Column("label_en", sa.String(120), nullable=False), sa.Column("metric", sa.Text),
            sa.Column("card_type", sa.String(20), server_default="count"), sa.Column("href", sa.String(200)),
            sa.Column("sort", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("version_id", "key", name="uq_profile_dashboard"))
    if "profile_seed_data" not in t:
        op.create_table("profile_seed_data",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False, index=True),
            sa.Column("kind", sa.String(40), nullable=False), sa.Column("payload", sa.Text, nullable=False),
            sa.Column("sort", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "company_profile_state" not in t:
        op.create_table("company_profile_state",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, unique=True, index=True),
            sa.Column("profile_id", sa.Integer, sa.ForeignKey("activity_profiles.id"), nullable=False),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False),
            sa.Column("applied_at", sa.DateTime(timezone=True)),
            sa.Column("applied_by_id", sa.Integer, sa.ForeignKey("users.id")),
            sa.Column("status", sa.String(12), server_default="applied"),
            sa.Column("last_job_id", sa.Integer), sa.Column("pending_version_id", sa.Integer),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "company_profile_events" not in t:
        op.create_table("company_profile_events",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("from_version_id", sa.Integer), sa.Column("to_version_id", sa.Integer),
            sa.Column("action", sa.String(20), index=True), sa.Column("diff", sa.Text),
            sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "tenant_settings" not in t:
        op.create_table("tenant_settings",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("branch_id", sa.Integer, sa.ForeignKey("branches.id"), index=True),
            sa.Column("scope", sa.String(20), nullable=False, index=True),
            sa.Column("key", sa.String(60), nullable=False), sa.Column("value", sa.Text),
            sa.Column("source", sa.String(10), server_default="profile"),
            sa.Column("profile_hash", sa.String(64)), sa.Column("locked", sa.Boolean, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
        op.create_index("ix_tenant_settings_lookup", "tenant_settings", ["company_id", "branch_id", "scope", "key"],
                        unique=True)
    if "provisioning_jobs" not in t:
        op.create_table("provisioning_jobs",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("version_id", sa.Integer, sa.ForeignKey("profile_versions.id"), nullable=False),
            sa.Column("status", sa.String(12), server_default="running", index=True),
            sa.Column("step", sa.String(40)), sa.Column("log", sa.Text),
            sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("finished_at", sa.DateTime(timezone=True)),
            sa.Column("idempotency_key", sa.String(80), nullable=False, unique=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "custom_field_values" not in t:
        op.create_table("custom_field_values",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("entity", sa.String(20), nullable=False, index=True),
            sa.Column("entity_id", sa.Integer, nullable=False, index=True),
            sa.Column("field_key", sa.String(60), nullable=False),
            sa.Column("value_text", sa.Text), sa.Column("value_number", sa.Numeric(18, 4)),
            sa.Column("value_date", sa.Date), sa.Column("value_bool", sa.Boolean), sa.Column("value_json", sa.Text),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("company_id", "entity", "entity_id", "field_key", name="uq_cfv"))


def downgrade() -> None:
    pass
