"""Per-type fields on invoice lines (purchase and sale).

Additive and nullable: a line recorded before this change keeps working, and switching the
business type only stops showing the fields — it never rewrites or deletes a line.
"""
import sqlalchemy as sa
from alembic import op

revision = "0049_line_type_fields"
down_revision = "0048_product_type_fields"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    for table in ("purchase_invoice_lines", "sales_invoice_lines"):
        if "type_fields" not in _cols(table):
            op.add_column(table, sa.Column("type_fields", sa.Text, nullable=True))


def downgrade() -> None:
    for table in ("purchase_invoice_lines", "sales_invoice_lines"):
        if "type_fields" in _cols(table):
            op.drop_column(table, "type_fields")
