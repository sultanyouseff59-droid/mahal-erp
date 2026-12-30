"""A configured minimum per size/colour, so «قرب يخلص» means something.

NULL means nobody configured one: the screen then judges the item by its actual stock alone and
says so, instead of inventing a threshold. That is the manager's rule, not a default.
"""
import sqlalchemy as sa
from alembic import op

revision = "0039_variant_min_stock"
down_revision = "0038_held_sales_reservations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    cols = {c["name"] for c in inspect(op.get_bind()).get_columns("product_variants")}
    if "min_stock" in cols:
        return  # already there from an earlier partial run
    with op.batch_alter_table("product_variants") as b:
        b.add_column(sa.Column("min_stock", sa.Numeric(12, 2), nullable=True))
        b.create_check_constraint("ck_product_variants_min_stock_nonneg", "min_stock IS NULL OR min_stock >= 0")


def downgrade() -> None:
    with op.batch_alter_table("product_variants") as b:
        b.drop_constraint("ck_product_variants_min_stock_nonneg", type_="check")
        b.drop_column("min_stock")
