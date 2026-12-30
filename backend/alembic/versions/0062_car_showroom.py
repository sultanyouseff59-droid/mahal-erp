"""Car showroom layer: the fields a showroom owner types, and the car's photos.

Additive only. Every new column is nullable, so every car already in the system keeps its
data and simply shows empty in the new boxes until somebody fills them. Nothing is renamed
and nothing is deleted.

VIN: a partial unique index on car_details.chassis_no (only where a chassis number is
actually typed) so the same car can never be registered twice. If an existing database
already holds a repeated chassis number, the index is skipped instead of failing the
upgrade — the API still refuses a new duplicate, and no row loses its value.

Revision ID: 0062_car_showroom
Revises: 0061_shift_close
"""
import sqlalchemy as sa
from alembic import op

revision = "0062_car_showroom"
down_revision = "0061_shift_close"
branch_labels = None
depends_on = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")

NEW_COLUMNS = [
    ("brand_text", sa.String(120)),      # العلامة كما كتبها (اقتراح من الماركات المسجلة)
    ("model", sa.String(120)),           # الموديل
    ("trim", sa.String(120)),            # الفئة/الحالة: «مستعملة — ممتازة»
    ("color_text", sa.String(60)),       # اللون
    ("fuel", sa.String(40)),             # الوقود
    ("gearbox", sa.String(40)),          # الفتيس
    ("engine_cc", sa.Integer()),         # سعة الموتور
    ("branch", sa.String(80)),           # الفرع/المعرض
    ("purchase_date", sa.Date()),
    ("purchase_price", sa.Numeric(14, 2)),
    ("asking_price", sa.Numeric(14, 2)),
]


def _cols(table: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(table)}


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def _duplicate_chassis() -> int:
    """How many chassis numbers are already repeated (normalised). 0 = the unique index is safe."""
    conn = op.get_bind()
    row = conn.execute(sa.text(
        "SELECT COUNT(*) FROM (SELECT UPPER(REPLACE(REPLACE(TRIM(chassis_no), ' ', ''), '-', '')) AS k "
        "FROM car_details WHERE chassis_no IS NOT NULL AND TRIM(chassis_no) <> '' "
        "GROUP BY k HAVING COUNT(*) > 1) d")).scalar()
    return int(row or 0)


def upgrade() -> None:
    have = _cols("car_details")
    for name, typ in NEW_COLUMNS:
        if name not in have:
            op.add_column("car_details", sa.Column(name, typ, nullable=True))

    if "car_photos" not in _tables():
        op.create_table(
            "car_photos",
            sa.Column("id", PK, primary_key=True),
            sa.Column("product_id", PK, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("image", sa.Text(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

    # لوحة/شاسيه: مفيش عربيتين بنفس رقم الشاسيه. فريد جزئي — الأرقام الفاضية مش بتتحسب.
    existing = {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("car_details")}
    if "uq_car_details_chassis" not in existing and _duplicate_chassis() == 0:
        op.create_index("uq_car_details_chassis", "car_details", ["chassis_no"], unique=True,
                        sqlite_where=sa.text("chassis_no IS NOT NULL AND chassis_no <> ''"),
                        postgresql_where=sa.text("chassis_no IS NOT NULL AND chassis_no <> ''"))


def downgrade() -> None:
    pass
