from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.catalog import Barcode
from app.schemas.common import ORM
from app.schemas.sales import TenderIn, TenderOut


class PurchaseLineIn(BaseModel):
    """One purchased variant, by id or scanned barcode (exactly one). qty > 0, cost >= 0."""
    variant_id: int | None = None
    barcode: Barcode | None = None
    qty: Decimal = Field(gt=0, le=999999999.99)

    @field_validator("qty")
    @classmethod
    def _whole_pieces(cls, v: Decimal) -> Decimal:
        """A clothes shop buys whole pieces; half a shirt is not a purchase."""
        if Decimal(v) != Decimal(v).to_integral_value():
            raise ValueError("qty must be a whole number")
        return v
    unit_cost: Decimal = Field(ge=0, le=999999999.99)
    # Type fields for this line (chassis/engine/plate, size/colour, IMEI, batch/expiry). Stored as
    # given; hidden when the type is off, never dropped.
    type_fields: dict | None = None
    # Optional: set the item's selling prices at the same time as the purchase.
    retail_price: Decimal | None = Field(default=None, ge=0, le=999999999.99)
    min_price: Decimal | None = Field(default=None, ge=0, le=999999999.99)

    @model_validator(mode="after")
    def _one_ref(self):
        if (self.variant_id is None) == (self.barcode is None):
            raise ValueError("pass exactly one of variant_id or barcode")
        return self


class PurchaseCreate(BaseModel):
    warehouse_id: int
    supplier_id: int | None = None
    # Omitted payments = paid in full in cash. Less than the total leaves the rest payable to the supplier.
    payments: list[TenderIn] | None = Field(default=None, max_length=10)
    supplier_name: str | None = Field(default=None, max_length=200)
    due_date: date | None = None  # credit: when the rest is due
    remind_every_days: int | None = Field(default=None, ge=1, le=365)
    note: str | None = Field(default=None, max_length=500)
    comment: str | None = Field(default=None, max_length=500)
    tax_rate: Decimal = Field(default=Decimal(0), ge=0, le=100)  # percent, 0 = no tax
    lines: list[PurchaseLineIn] = Field(min_length=1, max_length=200)


class PurchaseLineOut(ORM):
    id: int
    variant_id: int
    # اسم الصنف: الشاشات (زي مرتجع المشتريات) كانت بتعرض «#1» لأن السطر مش جايبه
    product_name: str | None = None
    qty: Decimal
    unit_cost: Decimal
    line_total: Decimal
    move_id: int


class PurchaseOut(ORM):
    id: int
    number: str
    warehouse_id: int
    supplier_name: str | None
    supplier_id: int | None = None
    payments: list[TenderOut] = []
    amount_paid: Decimal = Decimal(0)
    returns_total: Decimal = Decimal(0)
    balance_due: Decimal = Decimal(0)
    # paid / part_paid / unpaid / part_return / returned — الحالة المقروءة اللي الشاشة بتعرضها
    payment_status: str | None = None
    status: str
    due_date: date | None = None
    remind_every_days: int | None = None
    total: Decimal
    tax_rate: Decimal = Decimal(0)
    tax_amount: Decimal = Decimal(0)
    note: str | None
    comment: str | None = None
    created_by_id: int
    created_at: datetime
    lines: list[PurchaseLineOut] = []
