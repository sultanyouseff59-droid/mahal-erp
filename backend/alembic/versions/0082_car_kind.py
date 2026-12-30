"""جديدة ولا استعمال: نوع العربية على ملفها.

Revision ID: 0082_car_kind
Revises: 0081_car_legacy_inspection
"""
import sqlalchemy as sa
from alembic import op

revision = "0082_car_kind"
down_revision = "0081_car_legacy_inspection"
branch_labels = None
depends_on = None


def _cols(t: str) -> set:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if "car_kind" not in _cols("car_details"):
        op.add_column("car_details", sa.Column("car_kind", sa.String(10), nullable=True, server_default="used"))


def downgrade() -> None:
    if "car_kind" in _cols("car_details"):
        op.drop_column("car_details", "car_kind")
