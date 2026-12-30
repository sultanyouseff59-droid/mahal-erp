from typing import Annotated, ClassVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints

from app.schemas.common import ORM, Code, Name, PatchModel

CurrencyCode = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
    StringConstraints(pattern=r"^[A-Z]{3}$"),
]
WarehouseType = Annotated[str, StringConstraints(pattern="^(main|branch|transit)$")]


class CompanyOut(ORM):
    id: int
    code: str
    name: str
    display_name: str | None = None
    currency_code: str


class CompanyUpdate(PatchModel):
    """Only name and currency can change; unknown fields (e.g. `code`) are rejected, not ignored."""
    model_config = ConfigDict(extra="forbid")
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"display_name"})
    name: Name | None = None
    currency_code: CurrencyCode | None = None
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None = None


class BrandCreate(BaseModel):
    code: Code
    name: Name


class BrandUpdate(PatchModel):
    name: Name | None = None
    is_active: bool | None = None


class BrandOut(ORM):
    id: int
    code: str
    name: str
    is_active: bool


class BranchCreate(BrandCreate):
    address: str | None = None
    phone: str | None = None
    is_headquarters: bool = False
    brand_ids: list[int] = []


class BranchUpdate(BrandUpdate):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"address", "phone"})
    address: str | None = None
    phone: str | None = None
    is_headquarters: bool | None = None
    brand_ids: list[int] | None = None


class BranchOut(BrandOut):
    address: str | None
    phone: str | None
    is_headquarters: bool
    brand_ids: list[int]


class WarehouseCreate(BrandCreate):
    branch_id: int | None = None
    warehouse_type: WarehouseType = "main"


class WarehouseUpdate(BrandUpdate):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"branch_id"})
    branch_id: int | None = None
    warehouse_type: WarehouseType | None = None


class WarehouseOut(BrandOut):
    branch_id: int | None
    warehouse_type: str
