"""HR department and position masters

Adds hr_departments / hr_positions and two NULLABLE employee links. Nothing is backfilled or rewritten:
existing employees keep their free-text department and job title and have no master link until a user sets one.

Revision ID: 0017_hr_masters
Revises: 0016_company_branding
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0017_hr_masters'
down_revision: Union[str, None] = '0016_company_branding'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _master(name: str) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "name"),
    )
    op.create_index(f"ix_{name}_company_id", name, ["company_id"])


def upgrade() -> None:
    _master("hr_departments")
    _master("hr_positions")
    with op.batch_alter_table("employees") as b:
        b.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("position_id", sa.Integer(), nullable=True))
        b.create_foreign_key("fk_employees_department", "hr_departments", ["department_id"], ["id"])
        b.create_foreign_key("fk_employees_position", "hr_positions", ["position_id"], ["id"])
        b.create_index("ix_employees_department_id", ["department_id"])
        b.create_index("ix_employees_position_id", ["position_id"])


def downgrade() -> None:
    with op.batch_alter_table("employees") as b:
        b.drop_index("ix_employees_position_id")
        b.drop_index("ix_employees_department_id")
        b.drop_constraint("fk_employees_position", type_="foreignkey")
        b.drop_constraint("fk_employees_department", type_="foreignkey")
        b.drop_column("position_id")
        b.drop_column("department_id")
    op.drop_table("hr_positions")
    op.drop_table("hr_departments")
