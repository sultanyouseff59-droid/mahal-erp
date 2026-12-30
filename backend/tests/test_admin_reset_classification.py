"""Every table in the schema must be classified, or the reset guard (which fails closed) blocks
backup, restore and the reset itself. This test needs no database: it only reads the metadata.

Run from the repo root:  python3 -m pytest backend/tests/test_admin_reset_classification.py -q
"""
from app import models  # noqa: F401  (imports every model so Base.metadata is complete)
from app.api.admin_reset import CLEAR_TABLES, KEEP_SYSTEM, SPECIAL, unclassified_tables
from app.models.base import Base


def test_no_table_is_unclassified():
    bad = unclassified_tables()
    assert bad == [], f"unclassified tables would block the reset: {bad}"


def test_the_ui_layout_row_is_kept_not_cleared():
    assert "user_ui_layouts" in SPECIAL
    assert "user_ui_layouts" not in CLEAR_TABLES
    assert "user_ui_layouts" not in KEEP_SYSTEM


def test_every_table_is_listed_exactly_once():
    names = [t.name for t in Base.metadata.sorted_tables]
    assert len(names) == len(set(names))
    known = CLEAR_TABLES | set(KEEP_SYSTEM) | SPECIAL
    assert set(names) == known
