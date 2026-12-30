from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import model_validator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import ORM, Code, Name, PatchModel

Sku = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40,
                                       pattern=r"^[A-Za-z0-9_-]+$")]
Barcode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{8,14}$")]
HexCode = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Price = Annotated[Decimal, Field(ge=0, le=9999999999.99)]


class CategoryCreate(BaseModel):
    code: Code | None = None  # auto: CT1, CT2, ... when omitted
    name: Name
    parent_id: int | None = None


class CategoryUpdate(PatchModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"parent_id"})
    name: Name | None = None
    parent_id: int | None = None
    is_active: bool | None = None


class CategoryOut(ORM):
    id: int
    code: str
    name: str
    parent_id: int | None
    is_active: bool


class SizeCreate(BaseModel):
    code: Code | None = None  # auto: SZ1, SZ2, ... when omitted
    name: Name
    sort_order: int = 0


class SizeUpdate(PatchModel):
    name: Name | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class SizeOut(ORM):
    id: int
    code: str
    name: str
    sort_order: int
    is_active: bool


class ColorCreate(BaseModel):
    code: Code | None = None  # auto: CL1, CL2, ... when omitted
    name: Name
    hex_code: HexCode | None = None


class ColorUpdate(PatchModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"hex_code"})
    name: Name | None = None
    hex_code: HexCode | None = None
    is_active: bool | None = None


class ColorOut(ORM):
    id: int
    code: str
    name: str
    hex_code: str | None
    is_active: bool


class ProductCreate(BaseModel):
    brand_id: int
    category_id: int | None = None
    category_name: Name | None = None  # typed category: reused (any case) or created
    code: Code | None = None  # auto: <BRAND>-001, <BRAND>-002, ... when omitted
    name: Name
    description: str | None = None


class VariantBarcodeIn(BaseModel):
    """A manufacturer barcode typed or scanned for one size/colour combination."""
    size_name: str | None = None
    color_name: str | None = None
    barcode: Barcode


class QuickAddCreate(BaseModel):
    """One-shot simple entry: product + size/color variant matrix with auto code/SKU/barcode."""
    brand_id: int | None = None
    # A typed brand name (matched case-insensitively, created with an auto code if new).
    brand_name: Name | None = None
    name: Name
    style_code: str | None = Field(default=None, min_length=1, max_length=20)  # typed style code; generated when empty
    category_id: int | None = None
    category_name: Name | None = None
    description: str | None = None
    retail_price: Price = Decimal(0)
    min_price: Price | None = None
    wholesale_price: Price | None = None
    variant_barcodes: list[VariantBarcodeIn] = []
    size_ids: list[int] = []
    color_ids: list[int] = []
    # Free-name picks (standard sizes, typed colors): matched case-insensitively to existing
    # master rows or created with auto codes on first use.
    size_names: list[Name] = []
    color_names: list[Name] = []

    @model_validator(mode="after")
    def _brand_given(self):
        if self.brand_id is None and not self.brand_name:
            raise ValueError("brand_id or brand_name is required")
        return self




class ProductUpdate(PatchModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({
        "category_id", "description", "season", "unit_of_sale", "needs_prescription", "simple_size",
        "imei", "device_condition", "battery_health", "installation", "parts_warranty_months",
        "material", "finish"})
    name: Name | None = None
    category_id: int | None = None
    category_name: Name | None = None
    description: str | None = None
    is_active: bool | None = None
    # per-type fields (see the product model): shown only for the types that are switched on
    season: str | None = None
    unit_of_sale: str | None = None
    needs_prescription: bool | None = None
    simple_size: str | None = None
    imei: str | None = None
    device_condition: str | None = None
    battery_health: str | None = None
    installation: bool | None = None
    parts_warranty_months: int | None = None
    material: str | None = None
    finish: str | None = None


class ProductOut(ORM):
    id: int
    brand_id: int
    category_id: int | None
    code: str
    name: str
    description: str | None
    is_active: bool
    has_image: bool = False
    has_original: bool = False
    season: str | None = None
    unit_of_sale: str | None = None
    needs_prescription: bool | None = None
    simple_size: str | None = None
    imei: str | None = None
    device_condition: str | None = None
    battery_health: str | None = None
    installation: bool | None = None
    parts_warranty_months: int | None = None
    material: str | None = None
    finish: str | None = None


class ProductImageIn(BaseModel):
    original: str | None = None  # the photo as uploaded, kept when `image` is a processed version of it
    revert: bool = False         # put the kept original back as the product photo
    image: str | None = None   # data:image/(jpeg|png|webp);base64,... or null to remove


class VariantCreate(BaseModel):
    size_id: int | None = None
    color_id: int | None = None
    sku: Sku | None = None           # auto: PRODUCT-SIZE-COLOR, suffixed on collision
    barcode: Barcode | None = None   # auto: internal EAN-13
    retail_price: Price = Decimal(0)
    min_price: Price | None = None


class VariantUpdate(PatchModel):
    """sku is immutable once created: labels and scan history point at it."""
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"size_id", "color_id", "barcode", "min_stock"})
    size_id: int | None = None
    color_id: int | None = None
    barcode: Barcode | None = None
    retail_price: Price | None = None
    min_price: Price | None = None
    min_stock: Price | None = None
    is_active: bool | None = None


class VariantOut(ORM):
    id: int
    product_id: int
    size_id: int | None
    color_id: int | None
    sku: str
    barcode: str | None
    retail_price: Decimal
    min_price: Decimal | None = None
    is_active: bool


class LookupOut(BaseModel):
    variant: VariantOut
    product: ProductOut


class QuickAddOut(BaseModel):
    product: ProductOut
    variants: list[VariantOut]

