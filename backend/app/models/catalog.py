"""Phase 2A catalog: categories, sizes, colors, products and variants.

Products belong to a brand (brand-scoped data); categories/sizes/colors are company-level
master data. Master data is never hard-deleted: it is deactivated (ActiveMixin)."""
from decimal import Decimal

from sqlalchemy import (Boolean, Text, CheckConstraint, ForeignKey, Index, Integer, Numeric, String,
                        UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, ActiveMixin, Base, IdMixin, TimestampMixin


class Category(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(PK, ForeignKey("categories.id"))
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))


class Size(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "sizes"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Color(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "colors"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    hex_code: Mapped[str | None] = mapped_column(String(7))  # "#RRGGBB"


class Product(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    brand_id: Mapped[int] = mapped_column(PK, ForeignKey("brands.id"), index=True)
    category_id: Mapped[int | None] = mapped_column(PK, ForeignKey("categories.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))  # base code; variant SKUs derive from it
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(2000))
    season: Mapped[str | None] = mapped_column(String(10))  # clothing module: summer/winter/all; NULL = not set
    # Per-type product fields. They live on the product itself and are only SHOWN for the types
    # that are switched on: turning a type off hides its fields, it never deletes them, and they
    # come back untouched when the type is switched on again.
    unit_of_sale: Mapped[str | None] = mapped_column(String(20))          # pharmacy: box / strip / bottle
    needs_prescription: Mapped[bool | None] = mapped_column(Boolean)      # pharmacy
    simple_size: Mapped[str | None] = mapped_column(String(40))           # home goods: free-text size
    imei: Mapped[str | None] = mapped_column(String(40))                  # mobiles
    device_condition: Mapped[str | None] = mapped_column(String(10))      # mobiles: new / used
    battery_health: Mapped[str | None] = mapped_column(String(20))        # mobiles: e.g. 92%
    installation: Mapped[bool | None] = mapped_column(Boolean)            # appliances
    parts_warranty_months: Mapped[int | None] = mapped_column(Integer)    # appliances: compressor/parts
    material: Mapped[str | None] = mapped_column(String(60))              # furniture
    finish: Mapped[str | None] = mapped_column(String(60))                # furniture
    image: Mapped[str | None] = mapped_column(Text)  # photo as a small data URL, set by the user

    image_original: Mapped[str | None] = mapped_column(Text)  # the uploaded photo kept when a cut-out replaced it

    @property
    def has_original(self) -> bool:
        return bool(self.image_original)

    @property
    def has_image(self) -> bool:
        return bool(self.image)


class ProductVariant(IdMixin, TimestampMixin, ActiveMixin, Base):
    """One sellable unit of a product: a size/color combination with its own SKU and barcode.
    The combo index uses COALESCE so NULL size/color cannot create duplicate combos."""
    __tablename__ = "product_variants"
    __table_args__ = (
        Index("uq_product_variants_combo", "product_id",
              text("COALESCE(size_id, 0)"), text("COALESCE(color_id, 0)"), unique=True),
        CheckConstraint("retail_price >= 0", name="price_nonnegative"),
    )
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    size_id: Mapped[int | None] = mapped_column(PK, ForeignKey("sizes.id"))
    color_id: Mapped[int | None] = mapped_column(PK, ForeignKey("colors.id"))
    sku: Mapped[str] = mapped_column(String(40), unique=True)
    barcode: Mapped[str | None] = mapped_column(String(64), unique=True)
    retail_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    # سعر البيع ممكن يكون مدى: من retail_price إلى retail_price_max (اختياري). لو فاضي يبقى سعر واحد.
    retail_price_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Lowest normal selling price (the sale screen warns below it) and the last wholesale price paid.
    min_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    wholesale_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # The configured minimum for this size/colour. NULL means none was set: the inventory screen
    # then never calls it low, and says «الحد الأدنى غير محدد» instead of guessing a number.
    min_stock: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
