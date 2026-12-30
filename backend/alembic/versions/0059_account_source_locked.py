"""accounts: source و locked — أي حساب جاي من بروفايل يبقى نقطة بداية، وأول ما المستخدم يعدّله يقفل.

Revision ID: 0059_account_source_locked
Revises: 0058_activity_profiles
"""
import sqlalchemy as sa
from alembic import op

revision = "0059_account_source_locked"
down_revision = "0058_activity_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("source", sa.String(10), nullable=False, server_default="seed"))
    op.add_column("accounts", sa.Column("locked", sa.String(10), nullable=False, server_default="none"))


def downgrade() -> None:
    op.drop_column("accounts", "locked")
    op.drop_column("accounts", "source")
