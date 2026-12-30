"""foundation: organization, auth, audit

Hand-written to mirror app/models exactly (constraint names follow the naming convention in
app/models/base.py). tests/test_migrations.py checks it against the models; `alembic check`
does the same against a real database.

Revision ID: 0001_foundation
Revises:
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_foundation"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _id():
    return sa.Column("id", PK, autoincrement=True, nullable=False)


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _active():
    return sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "companies", _id(),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        *_timestamps(), _active(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_companies")),
        sa.UniqueConstraint("code", name=op.f("uq_companies_code")),
        sa.CheckConstraint("length(currency_code) = 3", name=op.f("ck_companies_currency_code_len")),
    )

    op.create_table(
        "permissions", _id(),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("module", sa.String(50), nullable=False),
        sa.Column("action", sa.String(50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
        sa.UniqueConstraint("code", name=op.f("uq_permissions_code")),
    )
    op.create_index(op.f("ix_permissions_module"), "permissions", ["module"])

    op.create_table(
        "roles", _id(),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("is_system", sa.Boolean(), server_default=sa.false(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("code", name=op.f("uq_roles_code")),
    )

    op.create_table(
        "role_permissions",
        sa.Column("role_id", PK, nullable=False),
        sa.Column("permission_id", PK, nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"],
                                name=op.f("fk_role_permissions_role_id_roles")),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"],
                                name=op.f("fk_role_permissions_permission_id_permissions")),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name=op.f("pk_role_permissions")),
    )

    op.create_table(
        "users", _id(),
        sa.Column("username", sa.String(50), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("is_superuser", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_login_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(), _active(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("username", name=op.f("uq_users_username")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        sa.CheckConstraint("username = lower(username)", name=op.f("ck_users_username_lowercase")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
    )

    op.create_table(
        "brands", _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        *_timestamps(), _active(),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_brands_company_id_companies")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brands")),
        sa.UniqueConstraint("company_id", "code", name=op.f("uq_brands_company_id_code")),
    )
    op.create_index(op.f("ix_brands_company_id"), "brands", ["company_id"])

    op.create_table(
        "branches", _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column("is_headquarters", sa.Boolean(), server_default=sa.false(), nullable=False),
        *_timestamps(), _active(),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_branches_company_id_companies")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_branches")),
        sa.UniqueConstraint("company_id", "code", name=op.f("uq_branches_company_id_code")),
    )
    op.create_index(op.f("ix_branches_company_id"), "branches", ["company_id"])
    op.create_index("uq_branches_one_hq", "branches", ["company_id"], unique=True,
                    postgresql_where=sa.text("is_headquarters"), sqlite_where=sa.text("is_headquarters"))

    op.create_table(
        "branch_brands",
        sa.Column("branch_id", PK, nullable=False),
        sa.Column("brand_id", PK, nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_branch_brands_branch_id_branches")),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], name=op.f("fk_branch_brands_brand_id_brands")),
        sa.PrimaryKeyConstraint("branch_id", "brand_id", name=op.f("pk_branch_brands")),
    )

    op.create_table(
        "warehouses", _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("branch_id", PK, nullable=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("warehouse_type", sa.String(20), server_default="main", nullable=False),
        *_timestamps(), _active(),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_warehouses_company_id_companies")),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_warehouses_branch_id_branches")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_warehouses")),
        sa.UniqueConstraint("company_id", "code", name=op.f("uq_warehouses_company_id_code")),
        sa.CheckConstraint("warehouse_type IN ('main', 'branch', 'transit')",
                           name=op.f("ck_warehouses_type_valid")),
    )
    op.create_index(op.f("ix_warehouses_company_id"), "warehouses", ["company_id"])
    op.create_index(op.f("ix_warehouses_branch_id"), "warehouses", ["branch_id"])

    op.create_table(
        "user_roles", _id(),
        sa.Column("user_id", PK, nullable=False),
        sa.Column("role_id", PK, nullable=False),
        sa.Column("brand_id", PK, nullable=True),
        sa.Column("branch_id", PK, nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users")),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name=op.f("fk_user_roles_role_id_roles")),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], name=op.f("fk_user_roles_brand_id_brands")),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_user_roles_branch_id_branches")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_roles")),
        sa.CheckConstraint("brand_id IS NULL OR branch_id IS NULL", name=op.f("ck_user_roles_single_scope")),
    )
    op.create_index(op.f("ix_user_roles_user_id"), "user_roles", ["user_id"])
    op.create_index(op.f("ix_user_roles_role_id"), "user_roles", ["role_id"])
    op.create_index("uq_user_roles_company_wide", "user_roles", ["user_id", "role_id"], unique=True,
                    postgresql_where=sa.text("brand_id IS NULL AND branch_id IS NULL"),
                    sqlite_where=sa.text("brand_id IS NULL AND branch_id IS NULL"))
    op.create_index("uq_user_roles_brand", "user_roles", ["user_id", "role_id", "brand_id"], unique=True,
                    postgresql_where=sa.text("brand_id IS NOT NULL"),
                    sqlite_where=sa.text("brand_id IS NOT NULL"))
    op.create_index("uq_user_roles_branch", "user_roles", ["user_id", "role_id", "branch_id"], unique=True,
                    postgresql_where=sa.text("branch_id IS NOT NULL"),
                    sqlite_where=sa.text("branch_id IS NOT NULL"))

    op.create_table(
        "audit_logs", _id(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("user_id", PK, nullable=True),
        sa.Column("username", sa.String(50), nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity", sa.String(100), nullable=False),
        sa.Column("entity_id", sa.String(100), nullable=True),
        sa.Column("before", JSON_TYPE, nullable=True),
        sa.Column("after", JSON_TYPE, nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("brand_id", PK, nullable=True),
        sa.Column("branch_id", PK, nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_audit_logs_user_id_users")),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], name=op.f("fk_audit_logs_brand_id_brands")),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_audit_logs_branch_id_branches")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    for col in ("created_at", "user_id", "action", "entity", "brand_id", "branch_id"):
        op.create_index(op.f(f"ix_audit_logs_{col}"), "audit_logs", [col])


def downgrade() -> None:
    for table in ("audit_logs", "user_roles", "warehouses", "branch_brands", "branches", "brands",
                  "users", "role_permissions", "roles", "permissions", "companies"):
        op.drop_table(table)
