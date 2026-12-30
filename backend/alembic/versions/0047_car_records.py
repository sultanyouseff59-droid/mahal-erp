"""Car reservations, per-car expenses, ownership documents and trade-ins."""
import sqlalchemy as sa
from alembic import op

revision = "0047_car_records"
down_revision = "0046_user_ui_mode"
branch_labels = None
depends_on = None


def _has(table: str) -> bool:
    from sqlalchemy import inspect
    return table in inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _has("car_reservations"):
        op.create_table(
            "car_reservations",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("customer_name", sa.String(120), nullable=False),
            sa.Column("customer_phone", sa.String(40)),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("until_date", sa.Date),
            sa.Column("note", sa.String(300)),
            sa.Column("status", sa.String(10), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.CheckConstraint("status IN ('active', 'released', 'done')", name="car_reservation_status_valid"),
        )
    if not _has("car_expenses"):
        op.create_table(
            "car_expenses",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("kind", sa.String(20), nullable=False, server_default="other"),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("spent_on", sa.Date),
            sa.Column("note", sa.String(300)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    if not _has("car_documents"):
        op.create_table(
            "car_documents",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("kind", sa.String(24), nullable=False, server_default="licence"),
            sa.Column("number", sa.String(80)),
            sa.Column("issued_on", sa.Date),
            sa.Column("expires_on", sa.Date),
            sa.Column("note", sa.String(300)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    if not _has("car_tradeins"):
        op.create_table(
            "car_tradeins",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("sale_invoice_id", sa.Integer, sa.ForeignKey("sales_invoices.id"), index=True),
            sa.Column("tradein_product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("sold_product_id", sa.Integer, sa.ForeignKey("products.id"), index=True),
            sa.Column("customer_name", sa.String(120)),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("note", sa.String(300)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )

    if not _has("car_stocktakes"):
        op.create_table(
            "car_stocktakes",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("note", sa.String(300)),
            sa.Column("closed_at", sa.Date),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    if not _has("car_stocktake_lines"):
        op.create_table(
            "car_stocktake_lines",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("stocktake_id", sa.Integer, sa.ForeignKey("car_stocktakes.id"), nullable=False, index=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("by_code", sa.String(60)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("stocktake_id", "product_id", name="car_stocktake_line_once"),
        )


def downgrade() -> None:
    for t in ("car_stocktake_lines", "car_stocktakes", "car_tradeins", "car_documents", "car_expenses", "car_reservations"):
        if _has(t):
            op.drop_table(t)
