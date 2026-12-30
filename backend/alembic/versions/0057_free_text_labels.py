"""Free text next to the fixed choices: whatever the user types is kept and shown.

The accounting value itself stays on its known set, so reports and postings never change meaning;
the typed word travels with the row and is what the screen shows.
"""
import sqlalchemy as sa
from alembic import op

revision = "0057_free_text_labels"
down_revision = "0056_tax_bank"
branch_labels = None
depends_on = None


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if "type_label" not in _cols("accounts"):
        op.add_column("accounts", sa.Column("type_label", sa.String(60), nullable=True))
    if "normal_side_label" not in _cols("accounts"):
        op.add_column("accounts", sa.Column("normal_side_label", sa.String(60), nullable=True))
    if "status_label" not in _cols("journal_entries"):
        op.add_column("journal_entries", sa.Column("status_label", sa.String(60), nullable=True))
    if "status_label" not in _cols("cheques"):
        op.add_column("cheques", sa.Column("status_label", sa.String(60), nullable=True))


def downgrade() -> None:
    pass
