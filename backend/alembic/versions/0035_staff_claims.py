"""staff expense claims: an ordinary expense marked with the employee and its paper

Revision ID: 0035_staff_claims
Revises: 0034_employee_custody
"""
from alembic import op
import sqlalchemy as sa

revision = "0035_staff_claims"
down_revision = "0034_employee_custody"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("expenses") as b:
        b.add_column(sa.Column("staff_user_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("attachment_filename", sa.String(255), nullable=True))
        b.add_column(sa.Column("attachment_mime", sa.String(100), nullable=True))
        b.add_column(sa.Column("attachment_size", sa.Integer(), nullable=True))
        b.add_column(sa.Column("attachment_stored_name", sa.String(100), nullable=True))
        b.create_index("ix_expenses_staff_user_id", ["staff_user_id"])


def downgrade() -> None:
    with op.batch_alter_table("expenses") as b:
        b.drop_index("ix_expenses_staff_user_id")
        b.drop_column("attachment_stored_name")
        b.drop_column("attachment_size")
        b.drop_column("attachment_mime")
        b.drop_column("attachment_filename")
        b.drop_column("staff_user_id")
