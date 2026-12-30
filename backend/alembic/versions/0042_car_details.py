"""Vehicle details for the cars module.

One new table, keyed by the product. No existing table changes, so a shop that never turns the
cars module on sees no difference at all.
"""
import sqlalchemy as sa
from alembic import op

revision = "0042_car_details"
down_revision = "0041_product_season"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    if "car_details" in set(inspect(op.get_bind()).get_table_names()):
        return
    op.create_table(
        "car_details",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False, unique=True, index=True),
        sa.Column("chassis_no", sa.String(60), nullable=True, index=True),
        sa.Column("engine_no", sa.String(60), nullable=True),
        sa.Column("model_year", sa.Integer(), nullable=True),
        sa.Column("odometer_km", sa.Numeric(12, 1), nullable=True),
        sa.Column("plate_no", sa.String(40), nullable=True),
        sa.Column("inspection_due", sa.Date(), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="available"),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('available', 'reserved', 'sold', 'service')", name="car_status_valid"),
    )


def downgrade() -> None:
    op.drop_table("car_details")
