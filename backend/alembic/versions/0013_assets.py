"""assets register

Revision ID: 0013_assets
Revises: 0012_hr
"""
from typing import Sequence, Union

import sqlalchemy as sa

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
from alembic import op

revision: str = "0013_assets"
down_revision: Union[str, None] = "0012_hr"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", PK, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("salvage_value", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("useful_life_months", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("disposed_at", sa.Date(), nullable=True),
        sa.Column("disposal_proceeds", sa.Numeric(12, 2), nullable=True),
        sa.Column("notes", sa.String(300), nullable=True),
        sa.Column("created_by_id", PK, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("cost >= 0", name="ck_assets_cost_nonneg"),
        sa.CheckConstraint("salvage_value >= 0", name="ck_assets_salvage_nonneg"),
        sa.CheckConstraint("useful_life_months > 0", name="ck_assets_life_positive"),
        sa.CheckConstraint("status IN ('active','disposed')", name="ck_assets_status"),
    )
    op.create_index("ix_assets_company_id", "assets", ["company_id"])
    op.create_index("ix_assets_code", "assets", ["code"])


def downgrade() -> None:
    op.drop_index("ix_assets_code", table_name="assets")
    op.drop_index("ix_assets_company_id", table_name="assets")
    op.drop_table("assets")
