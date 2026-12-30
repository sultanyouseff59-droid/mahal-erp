from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.catalog import Barcode
from app.schemas.common import ORM


class MoveCreate(BaseModel):
    """One stock move. The variant is given by id or scanned by barcode (exactly one).
    receive/issue take a positive qty (direction comes from the kind); adjust takes a
    signed qty (negative counts down)."""
    warehouse_id: int
    variant_id: int | None = None
    barcode: Barcode | None = None
    kind: Literal["receive", "issue", "adjust"]
    qty: Decimal = Field(le=999999999.99)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _one_variant_ref(self):
        if (self.variant_id is None) == (self.barcode is None):
            raise ValueError("pass exactly one of variant_id or barcode")
        if self.qty == 0:
            raise ValueError("qty cannot be zero")
        if self.kind in ("receive", "issue") and self.qty < 0:
            raise ValueError("receive/issue take a positive qty")
        if Decimal(self.qty) != Decimal(self.qty).to_integral_value():
            raise ValueError("qty must be a whole number")
        return self


class MoveOut(ORM):
    id: int
    warehouse_id: int
    variant_id: int
    kind: str
    qty: Decimal  # signed as stored in the ledger
    note: str | None
    created_by_id: int
    created_at: datetime


class MoveResult(BaseModel):
    move: MoveOut
    on_hand: Decimal


class StockRow(BaseModel):
    variant_id: int
    sku: str
    barcode: str | None
    product_code: str
    product_name: str
    brand_id: int
    brand_name: str | None = None
    size_name: str | None
    color_name: str | None
    on_hand: Decimal


class TransferLineIn(BaseModel):
    """One transferred variant, by id or scanned barcode (exactly one). qty is positive."""
    variant_id: int | None = None
    barcode: Barcode | None = None
    qty: Decimal = Field(gt=0, le=999999999.99)

    @model_validator(mode="after")
    def _one_ref(self):
        if (self.variant_id is None) == (self.barcode is None):
            raise ValueError("pass exactly one of variant_id or barcode")
        if Decimal(self.qty) != Decimal(self.qty).to_integral_value():
            raise ValueError("qty must be a whole number")
        return self


class TransferCreate(BaseModel):
    from_warehouse_id: int
    to_warehouse_id: int
    note: str | None = Field(default=None, max_length=500)
    lines: list[TransferLineIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _valid(self):
        if self.from_warehouse_id == self.to_warehouse_id:
            raise ValueError("from and to warehouses must differ")
        return self


class TransferLineOut(ORM):
    id: int
    variant_id: int
    qty: Decimal
    out_move_id: int
    in_move_id: int | None = None


class TransferOut(ORM):
    id: int
    from_warehouse_id: int
    to_warehouse_id: int
    note: str | None
    created_by_id: int
    created_at: datetime
    # in_transit -> received (the destination confirms) or cancelled (goods came back)
    status: str = "in_transit"
    received_at: datetime | None = None
    received_by_id: int | None = None
    cancelled_at: datetime | None = None
    from_warehouse: str | None = None
    to_warehouse: str | None = None
    lines: list[TransferLineOut] = []


class StocktakeLineIn(BaseModel):
    """One counted variant, by id or scanned barcode (exactly one). counted_qty >= 0."""
    variant_id: int | None = None
    barcode: Barcode | None = None
    counted_qty: Decimal = Field(ge=0, le=999999999.99)

    @model_validator(mode="after")
    def _one_ref(self):
        if (self.variant_id is None) == (self.barcode is None):
            raise ValueError("pass exactly one of variant_id or barcode")
        if Decimal(self.counted_qty) != Decimal(self.counted_qty).to_integral_value():
            raise ValueError("qty must be a whole number")
        return self


class StocktakeCreate(BaseModel):
    warehouse_id: int
    note: str | None = Field(default=None, max_length=500)
    lines: list[StocktakeLineIn] = Field(min_length=1, max_length=500)


class StocktakeLineOut(ORM):
    id: int
    variant_id: int
    counted_qty: Decimal
    system_qty: Decimal
    delta: Decimal
    move_id: int | None


class StocktakeOut(ORM):
    id: int
    warehouse_id: int
    note: str | None
    created_by_id: int
    created_at: datetime
    lines: list[StocktakeLineOut] = []
