"""Furniture details for the furniture module.

One new table keyed by the product; nothing else changes.
"""
import sqlalchemy as sa
from alembic import op

revision = "0045_furniture"
down_revision = "0044_restaurants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    if "furniture_details" in set(inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "furniture_details",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False, unique=True, index=True),
        sa.Column("material", sa.String(80), nullable=True),
        sa.Column("finish", sa.String(80), nullable=True),
        sa.Column("made_to_order", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("lead_days", sa.Integer(), nullable=True),
        sa.Column("delivery_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("install_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delivery_address", sa.String(300), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("furniture_details")
