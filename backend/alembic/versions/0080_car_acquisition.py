"""ملف الاستحواذ: البائع والفحص والمستندات على ملف العربية.

Revision ID: 0080_car_acquisition
Revises: 0079_car_buyback
"""
import sqlalchemy as sa
from alembic import op

revision = "0080_car_acquisition"
down_revision = "0079_car_buyback"
branch_labels = None
depends_on = None

COLS = [
    ("seller_kind", sa.String(20)),
    ("seller_name", sa.String(200)),
    ("seller_phone", sa.String(50)),
    ("seller_national_id", sa.String(40)),
    ("seller_address", sa.String(300)),
    ("seller_source", sa.String(60)),
    ("broker_id", sa.Integer()),
    ("inspection_score", sa.Integer()),
    ("inspection_json", sa.Text()),
    ("inspected_on", sa.Date()),
]


def _cols(t: str) -> set:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    have = _cols("car_details")
    for name, typ in COLS:
        if name not in have:
            op.add_column("car_details", sa.Column(name, typ, nullable=True))


def downgrade() -> None:
    have = _cols("car_details")
    for name, _ in COLS:
        if name in have:
            op.drop_column("car_details", name)
