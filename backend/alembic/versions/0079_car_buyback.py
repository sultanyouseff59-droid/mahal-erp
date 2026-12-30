"""استرجاع العربية بعد البيع: السعر والتاريخ على الصفقة.

Revision ID: 0079_car_buyback
Revises: 0078_car_warranties
"""
import sqlalchemy as sa
from alembic import op

revision = "0079_car_buyback"
down_revision = "0078_car_warranties"
branch_labels = None
depends_on = None


def _cols(t: str) -> set:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if "buyback_price" not in _cols("car_deals"):
        op.add_column("car_deals", sa.Column("buyback_price", sa.Numeric(14, 2), nullable=True))
    if "bought_back_on" not in _cols("car_deals"):
        op.add_column("car_deals", sa.Column("bought_back_on", sa.Date(), nullable=True))


def downgrade() -> None:
    if "buyback_price" in _cols("car_deals"):
        op.drop_column("car_deals", "buyback_price")
    if "bought_back_on" in _cols("car_deals"):
        op.drop_column("car_deals", "bought_back_on")
