"""A product can belong to a season. Clothes shops plan by season; nothing else uses the field.

NULL means nobody set one — the screen then shows «مش محدد» instead of inventing a season.
"""
import sqlalchemy as sa
from alembic import op

revision = "0041_product_season"
down_revision = "0040_modules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    cols = {c["name"] for c in inspect(op.get_bind()).get_columns("products")}
    if "season" in cols:
        return
    with op.batch_alter_table("products") as b:
        b.add_column(sa.Column("season", sa.String(10), nullable=True))
        b.create_check_constraint("ck_products_season", "season IS NULL OR season IN ('summer', 'winter', 'all')")


def downgrade() -> None:
    with op.batch_alter_table("products") as b:
        b.drop_constraint("ck_products_season", type_="check")
        b.drop_column("season")
