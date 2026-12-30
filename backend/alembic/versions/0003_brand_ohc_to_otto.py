"""Rename brand OHC -> Otto IN PLACE (same row id, so every relationship is preserved).

Forward DATA migration. It never deletes or re-creates a brand, and it only touches rows whose
code is exactly 'OHC'. Safety rules:
  * conflict check: if the same company already has a brand coded 'OTTO' the migration ABORTS
    (nothing is changed) and asks for a manual merge;
  * no OHC row (fresh install, or already renamed) -> no-op, so re-running is harmless;
  * each rename is recorded in audit_logs (action 'migration'); history rows are never rewritten;
  * branch_brands, user_roles, branches, audit_logs keep pointing at the same brand id.
downgrade() reverses it with the same checks.

Revision ID: 0003_brand_ohc_to_otto
Revises: 0002_audit_append_only
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_brand_ohc_to_otto"
down_revision: Union[str, None] = "0002_audit_append_only"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

brands = sa.table(
    "brands",
    sa.column("id", sa.BigInteger), sa.column("code", sa.String), sa.column("name", sa.String),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)
audit_logs = sa.table(
    "audit_logs",
    sa.column("username", sa.String), sa.column("action", sa.String), sa.column("entity", sa.String),
    sa.column("entity_id", sa.String), sa.column("before", JSON_TYPE), sa.column("after", JSON_TYPE),
    sa.column("brand_id", sa.BigInteger),
)


def _rename(old_code: str, old_name: str, new_code: str, new_name: str) -> None:
    bind = op.get_bind()
    conflicts = bind.execute(sa.text(
        "SELECT o.id, o.company_id FROM brands o "
        "JOIN brands t ON t.company_id = o.company_id AND t.code = :new_code "
        "WHERE o.code = :old_code"), {"new_code": new_code, "old_code": old_code}).fetchall()
    if conflicts:
        raise RuntimeError(
            f"Cannot rename brand {old_code} -> {new_code}: both already exist for company id(s) "
            f"{sorted({c.company_id for c in conflicts})}. Nothing was changed. Merge or rename one "
            f"of them manually, then run the migration again.")
    rows = bind.execute(sa.text("SELECT id, code, name FROM brands WHERE code = :old_code ORDER BY id"),
                        {"old_code": old_code}).fetchall()
    for r in rows:
        bind.execute(sa.update(brands).where(brands.c.id == r.id)
                     .values(code=new_code, name=new_name, updated_at=sa.func.now()))
        bind.execute(sa.insert(audit_logs).values(
            username="migration:0003", action="migration", entity="brands", entity_id=str(r.id),
            before={"id": r.id, "code": r.code, "name": r.name},
            after={"id": r.id, "code": new_code, "name": new_name}, brand_id=r.id))


def upgrade() -> None:
    _rename("OHC", "OHC", "OTTO", "Otto")


def downgrade() -> None:
    _rename("OTTO", "Otto", "OHC", "OHC")
