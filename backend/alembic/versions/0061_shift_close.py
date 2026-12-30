"""shift_close: وردية الكاشير — جداول جديدة وأعمدة إضافية بس

Revision ID: 0061_shift_close
Revises: 0060_stocktake_close

إضافي بالكامل: 4 جداول جديدة + عمود shift_id (nullable) على الفواتير والمرتجعات والمصروفات.
مفيش أي تعديل هدّام على بيانات موجودة، والصفوف القديمة بتفضل shift_id = NULL زي ما هي.
"""
import sqlalchemy as sa
from alembic import op

revision = "0061_shift_close"
down_revision = "0060_stocktake_close"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shifts",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column("company_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("companies.id"), nullable=False, index=True),
        sa.Column("branch_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("branches.id"), nullable=True, index=True),
        sa.Column("register_key", sa.String(40), nullable=False, server_default=""),
        sa.Column("cashier_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="open", index=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opening_cash", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("expected_json", sa.Text(), nullable=True),
        sa.Column("counted_json", sa.Text(), nullable=True),
        sa.Column("variance_json", sa.Text(), nullable=True),
        sa.Column("handed_cash", sa.Numeric(14, 2), nullable=True),
        sa.Column("float_next", sa.Numeric(14, 2), nullable=True),
        sa.Column("closed_by_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_by_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("users.id"), nullable=True),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('open','closed','reopened')", name="shift_status_valid"),
        sa.CheckConstraint("opening_cash >= 0", name="shift_opening_cash_nonneg"),
    )
    # وردية مفتوحة واحدة لكل كاشير على نفس الصندوق
    op.create_index("ix_shifts_one_open", "shifts", ["company_id", "cashier_id", "register_key"],
                    unique=True, sqlite_where=sa.text("status = 'open'"),
                    postgresql_where=sa.text("status = 'open'"))

    op.create_table(
        "shift_counts",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column("shift_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("shifts.id"), nullable=False, index=True),
        sa.Column("method_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("payment_methods.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(12), nullable=False, server_default="total"),
        sa.Column("denomination", sa.Numeric(14, 2), nullable=True),
        sa.Column("qty", sa.Integer(), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount >= 0", name="shift_count_amount_nonneg"),
    )

    op.create_table(
        "shift_movements",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column("shift_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("shifts.id"), nullable=False, index=True),
        sa.Column("direction", sa.String(3), nullable=False),
        sa.Column("method_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("payment_methods.id"), nullable=False, index=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("account_code", sa.String(20), nullable=True),
        sa.Column("created_by_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("users.id"), nullable=True),
        sa.Column("journal_entry_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("journal_entries.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("direction IN ('in','out')", name="shift_movement_direction_valid"),
        sa.CheckConstraint("amount > 0", name="shift_movement_amount_positive"),
    )

    op.create_table(
        "shift_settings",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True),
        sa.Column("company_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
                  sa.ForeignKey("companies.id"), nullable=False, index=True, unique=True),
        sa.Column("reason_required_above", sa.Numeric(14, 2), nullable=False, server_default="50"),
        sa.Column("approve_above", sa.Numeric(14, 2), nullable=False, server_default="500"),
        sa.Column("next_float_default", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # أعمدة إضافية بس — الصفوف القديمة تفضل NULL
    op.add_column("sales_invoices", sa.Column("shift_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
    op.add_column("sales_returns", sa.Column("shift_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
    op.add_column("expenses", sa.Column("shift_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
    op.create_index("ix_sales_invoices_shift_id", "sales_invoices", ["shift_id"])
    op.create_index("ix_sales_returns_shift_id", "sales_returns", ["shift_id"])
    op.create_index("ix_expenses_shift_id", "expenses", ["shift_id"])
    # الكاشير صاحب الدرج على سطور القيود (مستخدم، مش موظف HR)
    op.add_column("journal_lines", sa.Column("cashier_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
    op.create_index("ix_journal_lines_cashier_id", "journal_lines", ["cashier_id"])


def downgrade() -> None:
    op.drop_index("ix_journal_lines_cashier_id", table_name="journal_lines")
    op.drop_column("journal_lines", "cashier_id")
    op.drop_index("ix_expenses_shift_id", table_name="expenses")
    op.drop_index("ix_sales_returns_shift_id", table_name="sales_returns")
    op.drop_index("ix_sales_invoices_shift_id", table_name="sales_invoices")
    op.drop_column("expenses", "shift_id")
    op.drop_column("sales_returns", "shift_id")
    op.drop_column("sales_invoices", "shift_id")
    op.drop_table("shift_settings")
    op.drop_table("shift_movements")
    op.drop_table("shift_counts")
    op.drop_index("ix_shifts_one_open", table_name="shifts")
    op.drop_table("shifts")
