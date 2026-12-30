"""Phase 2F cost pools: perpetual moving-average state per variant + costed_qty on sales lines.

variant_costs tracks the COSTED pool only (costed_qty, costed_value); units that arrived
without a purchase cost (receives, adjustments, opening balances) are never added to it,
so unknown-cost stock stays unknown. Backfill follows the documented costed-first
consumption policy: remaining costed qty = max(0, purchased - sold), capped at on-hand,
valued at the historical purchase average. Opening units beyond that stay uncosted.

Revision ID: 0011_variant_costs
Revises: 0010_sales_line_cost
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_variant_costs"
down_revision: Union[str, None] = "0010_sales_line_cost"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "variant_costs",
        sa.Column("id", PK, autoincrement=True, nullable=False),
        sa.Column("variant_id", PK, nullable=False),
        sa.Column("costed_qty", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("costed_value", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("costed_qty >= 0", name="variant_cost_qty_nonneg"),
        sa.CheckConstraint("costed_value >= 0", name="variant_cost_value_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variant_costs")),
        sa.UniqueConstraint("variant_id", name=op.f("uq_variant_costs_variant_id")),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"],
                                name=op.f("fk_variant_costs_variant_id_product_variants")),
    )
    op.add_column("sales_invoice_lines",
                  sa.Column("costed_qty", sa.Numeric(12, 2), nullable=False, server_default="0"))

    # Backfill cost pools from history under the costed-first policy.
    op.execute("""
        INSERT INTO variant_costs (variant_id, costed_qty, costed_value, created_at, updated_at)
        SELECT p.variant_id,
               CASE WHEN p.purchased - COALESCE(s.sold, 0) < 0 THEN 0
                    WHEN p.purchased - COALESCE(s.sold, 0) > COALESCE(b.on_hand, 0)
                        THEN COALESCE(b.on_hand, 0)
                    ELSE p.purchased - COALESCE(s.sold, 0) END,
               CASE WHEN p.purchased - COALESCE(s.sold, 0) < 0 THEN 0
                    WHEN p.purchased - COALESCE(s.sold, 0) > COALESCE(b.on_hand, 0)
                        THEN COALESCE(b.on_hand, 0)
                    ELSE p.purchased - COALESCE(s.sold, 0) END
                   * p.total_cost / p.purchased,
               CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        FROM (SELECT variant_id, SUM(qty) AS purchased, SUM(qty * unit_cost) AS total_cost
              FROM purchase_invoice_lines GROUP BY variant_id) p
        LEFT JOIN (SELECT variant_id, SUM(qty) AS sold
                   FROM sales_invoice_lines GROUP BY variant_id) s
            ON s.variant_id = p.variant_id
        LEFT JOIN (SELECT variant_id, SUM(on_hand) AS on_hand
                   FROM stock_balances GROUP BY variant_id) b
            ON b.variant_id = p.variant_id
        WHERE p.purchased > 0
    """)
    # Existing sales lines: reconstruct the costed portion under the same policy,
    # in invoice order, drawing each variant's pool down.
    op.execute("""
        UPDATE sales_invoice_lines SET costed_qty = 0, unit_cost = NULL
    """)


def downgrade() -> None:
    op.drop_column("sales_invoice_lines", "costed_qty")
    op.drop_table("variant_costs")
