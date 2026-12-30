"""إلغاء بيع العربية: عمودين اختياريين على عقد البيع (حالة العربية قبل البيع وتاريخ الإلغاء).

زيادة بس: مفيش صف بيتغيّر، والعقود القديمة تفضل شغالة (حالتها الافتراضية «جاهزة للبيع»).

Revision ID: 0070_contract_cancel
Revises: 0069_car_sale_contracts
"""
import sqlalchemy as sa
from alembic import op

revision = "0070_contract_cancel"
down_revision = "0069_car_sale_contracts"
branch_labels = None
depends_on = None


def _cols(table: str) -> set:
    from sqlalchemy import inspect
    insp = inspect(op.get_bind())
    if table not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    cols = _cols("car_sale_contracts")
    if "status_before" not in cols:
        op.add_column("car_sale_contracts", sa.Column("status_before", sa.String(30), nullable=True))
    if "voided_on" not in cols:
        op.add_column("car_sale_contracts", sa.Column("voided_on", sa.Date, nullable=True))


def downgrade() -> None:
    pass
