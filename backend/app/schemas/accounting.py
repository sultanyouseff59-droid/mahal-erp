from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class ExpenseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    amount: Decimal = Field(gt=0, le=999999999.99)
    note: str | None = Field(default=None, max_length=500)
    payment_method_code: str = Field(default="cash", min_length=1, max_length=30)
    wallet_id: int | None = None
    beneficiary: str | None = Field(default=None, max_length=150)
    kind: str = Field(default="operational", pattern="^(administrative|operational|staff|other)$")
    pay_status: str = Field(default="paid", pattern="^(paid|approved|pending)$")
    branch_id: int | None = None
    brand_id: int | None = None
    tax_rate: Decimal = Field(default=Decimal(0), ge=0, le=100)
    due_date: date | None = None


class ExpenseOut(ORM):
    id: int
    title: str
    category: str | None
    amount: Decimal
    note: str | None
    created_by_id: int
    created_at: datetime
    status: str = "posted"
    code: str | None = None
    beneficiary: str | None = None
    kind: str = "operational"
    pay_status: str = "paid"
    branch_id: int | None = None
    brand_id: int | None = None
    tax_rate: Decimal = Decimal(0)
    due_date: date | None = None
    void_reason: str | None = None
    payment_method_code: str | None = None
    wallet_id: int | None = None
    decision_note: str | None = None
    decided_by_id: int | None = None
    decided_at: datetime | None = None
    requester_name: str | None = None
    decider_name: str | None = None
    staff_user_id: int | None = None
    staff_name: str | None = None


class ExpenseCategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: str = Field(default="operational", pattern="^(administrative|operational|staff|other)$")
    parent_id: int | None = None


class ExpenseCategoryOut(ORM):
    id: int
    name: str
    kind: str
    parent_id: int | None = None
    is_active: bool = True


class PnlOut(BaseModel):
    """Live P&L. Revenue = posted sales invoice totals (net of discount). COGS = sold qty
    at weighted-average purchase cost per variant. Sold units with no purchase history
    are costed at 0 and surfaced separately (uncosted_units / uncosted_revenue)."""
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal
    expenses: Decimal
    net_profit: Decimal
    # استرجاع عربية: عكس الإيراد في سطر لوحده، وإيراد الاسترجاع في سطر تاني —
    # مستخدم عايز يشوف الاتنين مش رقم واحد مدموج.
    buyback_returns: Decimal = Decimal(0)
    buyback_income: Decimal = Decimal(0)
    uncosted_units: Decimal
    uncosted_revenue: Decimal


class StockValuationLine(BaseModel):
    variant_id: int
    sku: str
    on_hand: Decimal
    costed_qty: Decimal  # units with a cost basis; on_hand - costed_qty is uncosted
    avg_cost: Decimal
    value: Decimal


class StockValuationOut(BaseModel):
    """Perpetual moving-average valuation of the costed pool per variant (company-wide).
    Units that arrived without a purchase cost (receives, adjustments, opening balances)
    never enter the pool: they stay valued at 0 and their quantity is reported in
    uncosted_units."""
    lines: list[StockValuationLine]
    total_value: Decimal
    uncosted_units: Decimal
