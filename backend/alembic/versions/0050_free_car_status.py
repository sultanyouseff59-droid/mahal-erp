"""Car status becomes free text: the four known values stay as suggestions, not as a cage.

Existing rows are copied exactly as they are (no renaming, no mapping). The CHECK constraint is
dropped by rebuilding the table on SQLite, which is the only way to remove it there.
"""
import sqlalchemy as sa
from alembic import op

revision = "0050_free_car_status"
down_revision = "0049_line_type_fields"
branch_labels = None
depends_on = None

COLS = ("id", "product_id", "chassis_no", "engine_no", "model_year", "odometer_km", "plate_no",
        "inspection_due", "status", "notes", "created_at", "updated_at")


def _has_check() -> bool:
    from sqlalchemy import inspect
    insp = inspect(op.get_bind())
    for c in insp.get_check_constraints("car_details"):
        if "status" in (c.get("sqltext") or ""):
            return True
    return False


def upgrade() -> None:
    if not _has_check():
        return
    conn = op.get_bind()
    conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
    conn.exec_driver_sql("""
        CREATE TABLE car_details_new (
            id INTEGER PRIMARY KEY,
            product_id INTEGER NOT NULL UNIQUE REFERENCES products(id),
            chassis_no VARCHAR(60), engine_no VARCHAR(60), model_year INTEGER,
            odometer_km NUMERIC(12,1), plate_no VARCHAR(40), inspection_due DATE,
            status VARCHAR(60) NOT NULL DEFAULT 'available', notes VARCHAR(500),
            created_at DATETIME, updated_at DATETIME
        )""")
    conn.exec_driver_sql("INSERT INTO car_details_new (" + ",".join(COLS) + ") SELECT " + ",".join(COLS) + " FROM car_details")
    conn.exec_driver_sql("DROP TABLE car_details")
    conn.exec_driver_sql("ALTER TABLE car_details_new RENAME TO car_details")
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_car_details_product_id ON car_details (product_id)")
    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_car_details_chassis_no ON car_details (chassis_no)")
    conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def downgrade() -> None:
    pass
