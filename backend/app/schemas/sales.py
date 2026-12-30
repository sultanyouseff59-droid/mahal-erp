from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.catalog import Barcode
from app.schemas.common import ORM


class SaleLineIn(BaseModel):
    """One sold variant, by id or scanned barcode (exactly one). qty > 0, price >= 0."""
    variant_id: int | None = None
    barcode: Barcode | None = None
    qty: Decimal = Field(gt=0, le=999999999.99)
    unit_price: Decimal = Field(ge=0, le=999999999.99)  # the price charged (after any line discount)
    list_price: Decimal | None = Field(default=None, ge=0, le=999999999.99)  # price before the line discount
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100)  # set when the discount was entered as a percent
    type_fields: dict | None = None  # which batch/serial/car went out, recorded with the line

    @model_validator(mode="after")
    def _one_ref(self):
        if (self.variant_id is None) == (self.barcode is None):
            raise ValueError("pass exactly one of variant_id or barcode")
        return self

    @field_validator("qty")
    @classmethod
    def _whole_pieces(cls, v: Decimal) -> Decimal:
        """A clothes shop sells whole pieces: half a shirt is not a sale."""
        if Decimal(v) != Decimal(v).to_integral_value():
            raise ValueError("qty must be a whole number")
        return v


class TenderIn(BaseModel):
    """One payment on an invoice, by payment-method code (cash, vodafone_cash, bank_transfer, card, other)."""
    method_code: str = Field(min_length=1, max_length=30)
    amount: Decimal = Field(gt=0, le=999999999.99)
    wallet_id: int | None = None  # Vodafone Cash number it was received on / paid from


class TenderOut(ORM):
    method_id: int
    amount: Decimal
    wallet_id: int | None = None


class InvoiceCreate(BaseModel):
    warehouse_id: int
    customer_id: int | None = None
    # Omitted payments = paid in full in cash. Payments below the total leave the rest on the
    # customer's account (customer_id required).
    payments: list[TenderIn] | None = Field(default=None, max_length=10)
    customer_name: str | None = Field(default=None, max_length=200)
    discount: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100)  # invoice discount entered as a percent
    due_date: date | None = None  # credit: when the rest is due
    remind_every_days: int | None = Field(default=None, ge=1, le=365)
    note: str | None = Field(default=None, max_length=500)
    # A held sale: the pieces are reserved for this customer but nothing is posted, no money is
    # taken and no stock moves until the sale is completed.
    hold: bool = False
    # البيع بخسارة: العميل شاف التحذير وأكّد. الخسارة بتتسجل وتظهر في تقارير الربح.
    confirm_loss: bool = False
    # البياع: لو محدد صراحة في شاشة البيع يكسب، وإلا المستخدم اللي داخل
    salesperson_id: int | None = None
    salesperson_name: str | None = Field(default=None, max_length=200)
    lines: list[SaleLineIn] = Field(min_length=1, max_length=200)


class SaleLineOut(ORM):
    id: int
    variant_id: int
    qty: Decimal
    unit_price: Decimal
    unit_cost: Decimal | None  # moving-average cost basis captured at posting; None = uncosted
    costed_qty: Decimal  # how many units drew from the costed pool; the rest is uncosted
    line_total: Decimal
    move_id: int | None  # NULL while the sale is still held
    list_price: Decimal | None = None
    discount_amount: Decimal = Decimal(0)
    discount_pct: Decimal | None = None


class InvoiceOut(ORM):
    id: int
    number: str
    warehouse_id: int
    customer_name: str | None
    customer_id: int | None = None
    payments: list[TenderOut] = []
    amount_paid: Decimal = Decimal(0)
    balance_due: Decimal = Decimal(0)
    # قيمة عربية العميل اللي اتقفلت بيها الفاتورة (سداد باستبدال) — بتقلل المتبقي زي أي دفعة
    tradein_settled: Decimal = Decimal(0)
    refunded: Decimal = Decimal(0)   # إجمالي المرتجع على الفاتورة — الفاتورة المرتجعة مش «مدفوعة»
    status: str
    discount: Decimal
    discount_pct: Decimal | None = None
    due_date: date | None = None
    remind_every_days: int | None = None
    total: Decimal
    note: str | None
    created_by_id: int
    created_at: datetime
    # who rang it up (the invoices screen shows the cashier)
    sold_by_name: str | None = None
    sold_by_role: str | None = None
    # الموظف المسؤول عن البيعة (الفلتر والتقارير والورق المطبوع)
    salesperson_id: int | None = None
    salesperson_name: str | None = None
    # true when this exact cart was already saved (a repeated submit), not a second sale
    already_saved: bool = False
    # things the cashier should be told about this sale (a price under the minimum, ...)
    warnings: list[str] = []
    lines: list[SaleLineOut] = []


class ScanLookup(BaseModel):
    """POS scan result: what the barcode points at, its default price, and what the
    selected warehouse currently holds (0 when never stocked)."""
    variant_id: int
    sku: str
    barcode: str
    product_name: str
    size_name: str | None
    color_name: str | None
    retail_price: Decimal
    on_hand: Decimal


class CatalogVariant(BaseModel):
    variant_id: int
    sku: str
    barcode: str | None
    size_name: str | None
    color_name: str | None
    retail_price: Decimal
    min_price: Decimal | None = None
    wholesale_price: Decimal | None = None   # only for people allowed to see costs
    on_hand: Decimal


class CatalogProduct(BaseModel):
    """POS product card: one product with its active variants and what the selected
    warehouse holds. Only what the sales screen needs (no costs)."""
    product_id: int
    code: str = ""
    name: str
    brand_id: int
    brand_name: str
    category_id: int | None
    category_name: str | None
    image: str | None = None
    variants: list[CatalogVariant]
