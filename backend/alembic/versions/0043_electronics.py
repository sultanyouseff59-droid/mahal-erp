"""Serial-tracked units and their service log for the electronics module.

Two new tables, no change to anything that already exists.
"""
import sqlalchemy as sa
from alembic import op

revision = "0043_electronics"
down_revision = "0042_car_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    tables = set(inspect(op.get_bind()).get_table_names())
    if "electronic_units" not in tables:
        op.create_table(
            "electronic_units",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("variant_id", sa.Integer(), sa.ForeignKey("product_variants.id"), nullable=False, index=True),
            sa.Column("serial_no", sa.String(80), nullable=False, unique=True, index=True),
            sa.Column("status", sa.String(12), nullable=False, server_default="in_stock"),
            sa.Column("warranty_months", sa.Integer(), nullable=True),
            sa.Column("sold_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("warranty_until", sa.Date(), nullable=True, index=True),
            sa.Column("notes", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("status IN ('in_stock', 'sold', 'service', 'returned')", name="unit_status_valid"),
        )
    if "electronic_service" not in tables:
        op.create_table(
            "electronic_service",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("electronic_units.id"), nullable=False, index=True),
            sa.Column("opened_at", sa.Date(), nullable=False),
            sa.Column("closed_at", sa.Date(), nullable=True),
            sa.Column("fault", sa.String(300), nullable=True),
            sa.Column("action", sa.Text(), nullable=True),
            sa.Column("cost", sa.Numeric(12, 2), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("electronic_service")
    op.drop_table("electronic_units")
