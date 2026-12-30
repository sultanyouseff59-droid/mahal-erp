"""per-user screen arrangement for «تخصيص» (F1)

Revision ID: 0036_user_ui_layouts
Revises: 0035_staff_claims
"""
from alembic import op
import sqlalchemy as sa

revision = "0036_user_ui_layouts"
down_revision = "0035_staff_claims"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    if "user_ui_layouts" in inspect(op.get_bind()).get_table_names():
        return  # a previous run created it but never stamped: nothing to do
    op.create_table(
        "user_ui_layouts",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("data", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("user_ui_layouts")
