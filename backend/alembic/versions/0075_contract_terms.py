"""شروط العقد قابلة للتعديل: عمود terms_text على car_sale_contracts.

زيادة صافية: عمود نصي اختياري واحد (JSON list من سطور الشروط).

Revision ID: 0075_contract_terms
Revises: 0074_car_quotes_brokers
"""
import sqlalchemy as sa
from alembic import op

revision = "0075_contract_terms"
down_revision = "0074_car_quotes_brokers"
branch_labels = None
depends_on = None


def _cols(t: str) -> set:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if "terms_text" not in _cols("car_sale_contracts"):
        op.add_column("car_sale_contracts", sa.Column("terms_text", sa.Text(), nullable=True))


def downgrade() -> None:
    if "terms_text" in _cols("car_sale_contracts"):
        op.drop_column("car_sale_contracts", "terms_text")
