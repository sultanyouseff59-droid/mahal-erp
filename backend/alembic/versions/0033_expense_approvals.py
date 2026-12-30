"""expense approvals: one step, pending -> approved, or rejected with the reason kept

Revision ID: 0033_expense_approvals
Revises: 0032_supplier_claims
"""
from alembic import op
import sqlalchemy as sa

revision = "0033_expense_approvals"
down_revision = "0032_supplier_claims"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("expenses") as b:
        b.add_column(sa.Column("decision_note", sa.String(300), nullable=True))
        b.add_column(sa.Column("decided_by_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("expenses") as b:
        b.drop_column("decided_at")
        b.drop_column("decided_by_id")
        b.drop_column("decision_note")
