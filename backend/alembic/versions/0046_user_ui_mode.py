"""The screen mode a user chose (dark or light). NULL keeps the default dark skin."""
import sqlalchemy as sa
from alembic import op

revision = "0046_user_ui_mode"
down_revision = "0045_furniture"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    cols = {c["name"] for c in inspect(op.get_bind()).get_columns("users")}
    if "ui_mode" in cols:
        return
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("ui_mode", sa.String(6), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_column("ui_mode")
