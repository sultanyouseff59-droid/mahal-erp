"""Phase 2A catalog: categories, sizes, colors, products, product_variants.

ADDITIVE ONLY: creates the five catalog tables; touches nothing existing. Hand-written to
mirror app/models/catalog.py exactly (constraint names follow the naming convention in
app/models/base.py). The combo uniqueness on variants is a functional unique index
(COALESCE(size_id,0), COALESCE(color_id,0)) so NULL size/color cannot duplicate a combo.

Revision ID: 0004_products
Revises: 0003_brand_ohc_to_otto
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_products"
down_revision: Union[str, None] = "0003_brand_ohc_to_otto"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _id():
    return sa.Column("id", PK, autoincrement=True, nullable=False)


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _active():
    return sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)


def _master(name, extra_cols, extra_constraints):
    op.create_table(
        name, _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        *extra_cols, *_timestamps(), _active(),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f(f"fk_{name}_company_id_companies")),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{name}")),
        sa.UniqueConstraint("company_id", "code", name=op.f(f"uq_{name}_company_id_code")),
        *extra_constraints,
    )
    op.create_index(op.f(f"ix_{name}_company_id"), name, ["company_id"])


def upgrade() -> None:
    _master("categories",
            [sa.Column("parent_id", PK, nullable=True)],
            [sa.ForeignKeyConstraint(["parent_id"], ["categories.id"], name=op.f("fk_categories_parent_id_categories"))])
    _master("sizes",
            [sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False)], [])
    _master("colors",
            [sa.Column("hex_code", sa.String(7), nullable=True)], [])

    op.create_table(
        "products", _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("brand_id", PK, nullable=False),
        sa.Column("category_id", PK, nullable=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.String(2000), nullable=True),
        *_timestamps(), _active(),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_products_company_id_companies")),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], name=op.f("fk_products_brand_id_brands")),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], name=op.f("fk_products_category_id_categories")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint("company_id", "code", name=op.f("uq_products_company_id_code")),
    )
    op.create_index(op.f("ix_products_company_id"), "products", ["company_id"])
    op.create_index(op.f("ix_products_brand_id"), "products", ["brand_id"])
    op.create_index(op.f("ix_products_category_id"), "products", ["category_id"])

    op.create_table(
        "product_variants", _id(),
        sa.Column("product_id", PK, nullable=False),
        sa.Column("size_id", PK, nullable=True),
        sa.Column("color_id", PK, nullable=True),
        sa.Column("sku", sa.String(40), nullable=False),
        sa.Column("barcode", sa.String(64), nullable=True),
        sa.Column("retail_price", sa.Numeric(12, 2), server_default="0", nullable=False),
        *_timestamps(), _active(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_product_variants_product_id_products")),
        sa.ForeignKeyConstraint(["size_id"], ["sizes.id"], name=op.f("fk_product_variants_size_id_sizes")),
        sa.ForeignKeyConstraint(["color_id"], ["colors.id"], name=op.f("fk_product_variants_color_id_colors")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_variants")),
        sa.UniqueConstraint("sku", name=op.f("uq_product_variants_sku")),
        sa.UniqueConstraint("barcode", name=op.f("uq_product_variants_barcode")),
        sa.CheckConstraint("retail_price >= 0", name=op.f("ck_product_variants_price_nonnegative")),
    )
    op.create_index(op.f("ix_product_variants_product_id"), "product_variants", ["product_id"])
    op.create_index("uq_product_variants_combo", "product_variants",
                    ["product_id", sa.text("COALESCE(size_id, 0)"), sa.text("COALESCE(color_id, 0)")],
                    unique=True)


def downgrade() -> None:
    op.drop_table("product_variants")
    op.drop_table("products")
    op.drop_table("colors")
    op.drop_table("sizes")
    op.drop_table("categories")
