from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class AssetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    purchase_date: date
    cost: Decimal = Field(ge=0, le=999999999.99)
    salvage_value: Decimal = Field(default=0, ge=0, le=999999999.99)
    useful_life_months: int = Field(gt=0, le=1200)
    notes: str | None = Field(default=None, max_length=300)


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    salvage_value: Decimal | None = Field(default=None, ge=0, le=999999999.99)
    useful_life_months: int | None = Field(default=None, gt=0, le=1200)
    notes: str | None = Field(default=None, max_length=300)


class AssetOut(ORM):
    id: int
    code: str
    name: str
    category: str | None
    purchase_date: date
    cost: Decimal
    salvage_value: Decimal
    useful_life_months: int
    status: str
    disposed_at: date | None
    disposal_proceeds: Decimal | None
    notes: str | None
    created_at: datetime
    book_value: Decimal
    accumulated_depreciation: Decimal


class DisposeIn(BaseModel):
    disposed_at: date
    proceeds: Decimal = Field(default=0, ge=0, le=999999999.99)
