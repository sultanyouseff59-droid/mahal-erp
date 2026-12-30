"""The module catalog and per-company activation.

Two new tables only. No existing table is touched, so an older database keeps every row it has
and simply gains the module layer on top.
"""
import sqlalchemy as sa
from alembic import op

revision = "0040_modules"
down_revision = "0039_variant_min_stock"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    insp = inspect(op.get_bind())
    tables = set(insp.get_table_names())
    if "modules" not in tables:
        op.create_table(
            "modules",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("key", sa.String(40), nullable=False, unique=True),
            sa.Column("name_ar", sa.String(120), nullable=False),
            sa.Column("name_en", sa.String(120), nullable=False),
            sa.Column("description_ar", sa.String(400), nullable=True),
            sa.Column("icon", sa.String(40), nullable=True),
            sa.Column("functions", sa.JSON(), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "company_modules" not in tables:
        op.create_table(
            "company_modules",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("module_key", sa.String(40), nullable=False, index=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("enabled_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("company_id", "module_key", name="uq_company_module"),
        )


def downgrade() -> None:
    op.drop_table("company_modules")
    op.drop_table("modules")
