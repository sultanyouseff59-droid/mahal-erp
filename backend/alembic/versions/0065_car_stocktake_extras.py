"""زيادة الجرد: عربية موجودة في المعرض ومش مسجلة — بتتسجل بكودها وملاحظة، مفيش تسجيل تلقائي.

Revision ID: 0065_car_stocktake_extras
Revises: 0064_car_followups
"""
import sqlalchemy as sa
from alembic import op

revision = "0065_car_stocktake_extras"
down_revision = "0064_car_followups"
branch_labels = None
depends_on = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "car_stocktake_extras" in _tables():
        return
    op.create_table(
        "car_stocktake_extras",
        sa.Column("id", PK, primary_key=True),
        sa.Column("stocktake_id", PK, sa.ForeignKey("car_stocktakes.id"), nullable=False, index=True),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    if "car_stocktake_extras" in _tables():
        op.drop_table("car_stocktake_extras")
