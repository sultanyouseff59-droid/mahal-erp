"""Per-type product fields (pharmacy, mobiles, appliances, home goods, furniture, clothing season).

Additive only: every column is nullable, so an existing product keeps everything it had and a
type that is switched off only stops being shown - its values stay in the row.
"""
import sqlalchemy as sa
from alembic import op

revision = "0048_product_type_fields"
down_revision = "0047_car_records"
branch_labels = None
depends_on = None

COLUMNS = [
    ("season", sa.String(10)),
    ("unit_of_sale", sa.String(20)),
    ("needs_prescription", sa.Boolean),
    ("simple_size", sa.String(40)),
    ("imei", sa.String(40)),
    ("device_condition", sa.String(10)),
    ("battery_health", sa.String(20)),
    ("installation", sa.Boolean),
    ("parts_warranty_months", sa.Integer),
    ("material", sa.String(60)),
    ("finish", sa.String(60)),
]


def _cols() -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns("products")}


def upgrade() -> None:
    have = _cols()
    for name, kind in COLUMNS:
        if name not in have:
            op.add_column("products", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    have = _cols()
    for name, _kind in COLUMNS:
        if name in have:
            op.drop_column("products", name)
