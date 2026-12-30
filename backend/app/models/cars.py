"""The cars module: the details a car carries that a shirt does not.

The car is a normal product/variant (so sales, purchases, stock and accounting already work).
This table hangs the vehicle facts on that product — chassis, engine, year, odometer, plate,
inspection — and never duplicates a stock or sales row.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class CarDetail(IdMixin, TimestampMixin, Base):
    __tablename__ = "car_details"
    # status is free text on purpose: the four known values are suggestions, and a shop may type
    # its own («في المعرض»، «عند السمكري»). Reports count the known ones and group the rest.
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), unique=True, index=True)
    chassis_no: Mapped[str | None] = mapped_column(String(60), index=True)
    engine_no: Mapped[str | None] = mapped_column(String(60))
    model_year: Mapped[int | None] = mapped_column()
    odometer_km: Mapped[float | None] = mapped_column(Numeric(12, 1))
    plate_no: Mapped[str | None] = mapped_column(String(40))
    inspection_due: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(60), default="available", server_default="available")
    # الحالة اللي كانت قبل ما مرتجع المورد يسحب العربية من المخزن — بترجع زي ما كانت لو المرتجع
    # اتلغى أو المخزون رجع تاني.
    status_before_return: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(String(500))
    # عمولة السمسار/البائع: بتتخصم من ربح العربية، والاسم نص حر
    commission_amount: Mapped[float | None] = mapped_column(Numeric(14, 2))
    commission_to: Mapped[str | None] = mapped_column(String(120))
    # ---- ملف المعرض: كل خانة نص حر بيكتبها هو، والقوايم اقتراحات من اللي اتكتب قبل كده
    brand_text: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120))
    trim: Mapped[str | None] = mapped_column(String(120))
    color_text: Mapped[str | None] = mapped_column(String(60))
    fuel: Mapped[str | None] = mapped_column(String(40))
    gearbox: Mapped[str | None] = mapped_column(String(40))
    engine_cc: Mapped[int | None] = mapped_column(Integer)
    branch: Mapped[str | None] = mapped_column(String(80))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    # سعر الشراء اللي كتبه وقت التسجيل. لو العربية اتسجلت بفاتورة توريد، الفاتورة هي المرجع.
    purchase_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    # سعر البيع المطلوب — نسخة من سعر البيع على الفاريانت، عشان الملف يفضل مقروء لو الفاريانت اتغيّر
    asking_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    # ---- الاستحواذ: مين باع، والفحص، والورق. بتتكتب مرة واحدة وقت الشراء وبتفضل على الملف.
    car_kind: Mapped[str | None] = mapped_column(String(10), default="used")   # new / used
    # نوع العربية (ملاكي، ميكروباص، نصف نقل…) — نص حر بقتراحات، زي باقي البرنامج: مفيش قايمة مقفولة
    car_type: Mapped[str | None] = mapped_column(String(60))
    seller_kind: Mapped[str | None] = mapped_column(String(20))      # owner / dealer / broker / company
    seller_name: Mapped[str | None] = mapped_column(String(200))
    seller_phone: Mapped[str | None] = mapped_column(String(50))
    seller_national_id: Mapped[str | None] = mapped_column(String(40))
    seller_address: Mapped[str | None] = mapped_column(String(300))
    seller_source: Mapped[str | None] = mapped_column(String(60))
    broker_id: Mapped[int | None] = mapped_column(ForeignKey("car_brokers.id"))
    inspection_score: Mapped[int | None] = mapped_column(Integer)     # من 10
    inspection_json: Mapped[str | None] = mapped_column(Text)         # بنود الفحص: {motor: ok, ...}
    inspected_on: Mapped[date | None] = mapped_column(Date)


class CarPhoto(IdMixin, TimestampMixin, Base):
    """A photo of the car, stored as a small data URL like the product photo.

    Photos are the one thing a showroom sells on before anybody drives over: several angles,
    one of them the main photo the list and the card show.
    """
    __tablename__ = "car_photos"
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    image: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class CarReservation(IdMixin, TimestampMixin, Base):
    """A real reservation: who reserved the car, for how much, until when.

    The car itself keeps `status = reserved`; this row is the record behind it, so a name, a deposit
    and an expiry date exist somewhere instead of living in the seller's head.
    """
    __tablename__ = "car_reservations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'released', 'done')", name="car_reservation_status_valid"),
    )
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_phone: Mapped[str | None] = mapped_column(String(40))
    # العميل المسجل صاحب الحجز — من غيره العربون ورسوم الإلغاء مش بيبانوا في ملفه ولا في كشفه
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    until_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")


class CarExpense(IdMixin, TimestampMixin, Base):
    """Money spent on one car — transport, registration, repairs — so the profit is the real one."""
    __tablename__ = "car_expenses"
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="other", server_default="other")
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    spent_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    # التكلفة الحقيقية للعربية: المصروف بيتضاف على تكلفتها (مخزون) بدل ما يتحسب مصروف في الأرباح
    capitalised: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    paid_from: Mapped[str] = mapped_column(String(20), default="1000", server_default="1000")
    journal_id: Mapped[int | None] = mapped_column(Integer)


class CarDocument(IdMixin, TimestampMixin, Base):
    """Ownership papers and the licence/renewal dates that expire on a car."""
    __tablename__ = "car_documents"
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="licence", server_default="licence")
    number: Mapped[str | None] = mapped_column(String(80))
    issued_on: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))


class CarTradeIn(IdMixin, TimestampMixin, Base):
    """A car taken in part payment against a sale: which sale, which car, and for how much."""
    __tablename__ = "car_tradeins"
    sale_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("sales_invoices.id"), index=True)
    tradein_product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    sold_product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(120))
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    note: Mapped[str | None] = mapped_column(String(300))


class CarStocktake(IdMixin, TimestampMixin, Base):
    """A vehicle count: cars are single units, so a count is a list of cars marked present."""
    __tablename__ = "car_stocktakes"
    # نفس السبب: جرد العربيات لازم يعرف هو بتاع أنهي شركة عشان تصفير شركة ما يمسحوش بالغلط
    company_id: Mapped[int | None] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    note: Mapped[str | None] = mapped_column(String(300))
    closed_at: Mapped[date | None] = mapped_column(Date)
    # مين قفل الجرد وامتى، وقيمة العجز اللي اترحلت — أثر دائم مش كلام في الشاشة
    closed_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    closed_by_name: Mapped[str | None] = mapped_column(String(120))
    shortage_value: Mapped[float | None] = mapped_column(Numeric(14, 2))


class CarStocktakeLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "car_stocktake_lines"
    stocktake_id: Mapped[int] = mapped_column(PK, ForeignKey("car_stocktakes.id"), index=True)
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    by_code: Mapped[str | None] = mapped_column(String(60))

class CarInstallmentPlan(IdMixin, TimestampMixin, Base):
    """خطة تقسيط: المقدم والباقي على أقساط/شيكات مؤجلة.

    الخطة بقت تخدم مصدرين: بيع عربية (product_id) أو فاتورة مبيعات عادية (invoice_id).
    نفس الجدولين، نفس التحصيل — عشان قسم التقسيط يبقى واحد مش نظامين."""
    __tablename__ = "car_installment_plans"
    # الصنف المباع: عربية في خطة العقد، أو أول صنف في الفاتورة لخطة المبيعات.
    # العمود NOT NULL في قواعد البيانات القديمة، وSQLite مش بيفكّها بأمان — فبنسجّل الصنف الحقيقي
    # اللي اتباع بدل ما نسيبها فاضية.
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    # مصدر الخطة: car = بيع عربية، invoice = فاتورة مبيعات عادية بالتقسيط
    source: Mapped[str | None] = mapped_column(String(10), default="car", server_default="car")
    invoice_id: Mapped[int | None] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True, nullable=True)
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_phone: Mapped[str | None] = mapped_column(String(40))
    total: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    down_payment: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    months: Mapped[int] = mapped_column(default=1, server_default="1")
    starts_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    # فايدة التقسيط (اختياري): نسبة أو مبلغ، على الباقي كله أو سنوي. الفايدة إيراد لوحده
    # ومش بتتحسب في ربح العربية.
    interest_mode: Mapped[str | None] = mapped_column(String(8), default="none", server_default="none")
    interest_value: Mapped[float | None] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    interest_basis: Mapped[str | None] = mapped_column(String(8), default="total", server_default="total")
    interest_amount: Mapped[float | None] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    financed_total: Mapped[float | None] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    total_payable: Mapped[float | None] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    # تذكير قبل الاستحقاق بكام يوم — بيتظبط لكل عقد، والفاضي = 3 أيام
    reminder_days: Mapped[int | None] = mapped_column(Integer)
    journal_id: Mapped[int | None] = mapped_column(Integer)
    # مين عمل العقد: عشان تقارير الموظفين والعمولات تبقى مظبوطة. العقود القديمة فاضية (NULL) —
    # مش بننسبها لحد بالغلط.
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"), nullable=True)


class CarInstallmentPart(IdMixin, TimestampMixin, Base):
    """قسط أو شيك مؤجل: تاريخ استحقاق ومبلغ، ويتعلّم مدفوع بتاريخ."""
    __tablename__ = "car_installment_parts"
    plan_id: Mapped[int] = mapped_column(PK, ForeignKey("car_installment_plans.id"), index=True)
    due_on: Mapped[date] = mapped_column(Date)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    kind: Mapped[str] = mapped_column(String(12), default="installment", server_default="installment")
    principal: Mapped[float | None] = mapped_column(Numeric(14, 2))
    interest: Mapped[float | None] = mapped_column(Numeric(14, 2))
    cheque_no: Mapped[str | None] = mapped_column(String(40))
    bank: Mapped[str | None] = mapped_column(String(80))
    paid_on: Mapped[date | None] = mapped_column(Date)


class CarJob(IdMixin, TimestampMixin, Base):
    """فحص أو أمر شغل على عربية: مين عملها، امتى، وكل بند بتكلفته.

    التكلفة نفسها بتترحّل كـCarExpense مرسملة على العربية — الجدول ده بيسجل الشغل نفسه،
    والفلوس بتمشي على نفس مسار المصاريف الموجود.
    """
    __tablename__ = "car_jobs"
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="work", server_default="work")  # inspection | work
    title: Mapped[str] = mapped_column(String(200))
    vendor: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(12), default="open", server_default="open")
    opened_on: Mapped[date | None] = mapped_column(Date)
    closed_on: Mapped[date | None] = mapped_column(Date)
    odometer_km: Mapped[float | None] = mapped_column(Numeric(12, 1))
    notes: Mapped[str | None] = mapped_column(String(500))


class CarJobLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "car_job_lines"
    job_id: Mapped[int] = mapped_column(PK, ForeignKey("car_jobs.id"), index=True)
    description: Mapped[str] = mapped_column(String(200))
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    expense_id: Mapped[int | None] = mapped_column(PK, ForeignKey("car_expenses.id"))


class CarFollowup(IdMixin, TimestampMixin, Base):
    """متابعة مع عميل: مكالمة بعد البيع، تجديد رخصة، صيانة دورية، وعد بدفعة.

    الاسم والتليفون نص حر زي باقي شاشات المعرض، وممكن يتربط بعميل مسجل أو بعربية معينة.
    """
    __tablename__ = "car_followups"
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"), index=True)
    product_id: Mapped[int | None] = mapped_column(PK, ForeignKey("products.id"), index=True)
    customer_name: Mapped[str] = mapped_column(String(200), index=True)
    phone: Mapped[str | None] = mapped_column(String(50))
    kind: Mapped[str] = mapped_column(String(40), default="call", server_default="call")
    due_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))
    done_on: Mapped[date | None] = mapped_column(Date)
    done_note: Mapped[str | None] = mapped_column(String(500))


class CarStocktakeExtra(IdMixin, TimestampMixin, Base):
    """عربية موجودة في المعرض فعلاً ومش مسجلة في الدفاتر (زيادة جرد): بتتسجل بكودها،
    وبتتراجع بعد الجرد — مفيش حذف ولا تسجيل تلقائي لعربية مش متأكد من بياناتها."""
    __tablename__ = "car_stocktake_extras"
    stocktake_id: Mapped[int] = mapped_column(PK, ForeignKey("car_stocktakes.id"), index=True)
    code: Mapped[str] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(String(300))


class CarSaleContract(IdMixin, TimestampMixin, Base):
    """عقد بيع العربية: المستند اللي البيع بيتسجل عليه وبيتطبع.

    الفلوس زي ما هي: الفاتورة والقيد ما اتغيروش. العقد بيحمل بيانات المشتري والعربية
    والشروط وأي خانات زيادة يكتبها صاحب المعرض (مفيش قوايم ثابتة).
    """
    __tablename__ = "car_sale_contracts"
    number: Mapped[str | None] = mapped_column(String(40), index=True)
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    sale_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("sales_invoices.id"), index=True)
    plan_id: Mapped[int | None] = mapped_column(Integer)          # خطة الأقساط لو البيع بالتقسيط
    issued_on: Mapped[date] = mapped_column(Date, default=date.today)
    buyer_name: Mapped[str | None] = mapped_column(String(120))
    buyer_national_id: Mapped[str | None] = mapped_column(String(40))
    buyer_address: Mapped[str | None] = mapped_column(String(300))
    buyer_phone: Mapped[str | None] = mapped_column(String(40))
    car_make: Mapped[str | None] = mapped_column(String(80))
    car_model: Mapped[str | None] = mapped_column(String(80))
    car_year: Mapped[int | None] = mapped_column(Integer)
    car_color: Mapped[str | None] = mapped_column(String(60))
    car_chassis: Mapped[str | None] = mapped_column(String(60))
    car_engine: Mapped[str | None] = mapped_column(String(60))
    car_plate: Mapped[str | None] = mapped_column(String(40))
    car_code: Mapped[str | None] = mapped_column(String(60))
    price: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    deposit: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    tradein_value: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    method_code: Mapped[str | None] = mapped_column(String(30))
    months: Mapped[int | None] = mapped_column(Integer)
    interest_amount: Mapped[float | None] = mapped_column(Numeric(14, 2))
    total_payable: Mapped[float | None] = mapped_column(Numeric(14, 2))
    terms_text: Mapped[str | None] = mapped_column(Text)   # سطور شروط العقد — JSON list، قابلة للتعديل
    extras: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(String(500))
    status_before: Mapped[str | None] = mapped_column(String(30))   # حالة العربية قبل البيع (للإلغاء)
    voided_on: Mapped[date | None] = mapped_column(Date)            # تاريخ إلغاء البيع
    created_by_id: Mapped[int | None] = mapped_column(Integer)


class CarDeal(IdMixin, TimestampMixin, Base):
    """صفقة بيع عربية بمراحلها: مسودة ← اعتماد ← فاتورة ← تسليم.

    الفلوس والقيود بتترحّل من نفس مسار البيع الموجود (sell_car للكاش وmake_contract للتقسيط)؛
    الجدول ده بيمسك اللي مش موجود هناك: الخصم وسببه، العمولات، حالة الصفقة والدفع والتسليم،
    والاعتمادات (سعر تحت الحد الأدنى، وتقييم الاستبدال).
    """
    __tablename__ = "car_deals"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(200))
    customer_phone: Mapped[str | None] = mapped_column(String(50))
    customer_phone2: Mapped[str | None] = mapped_column(String(50))
    customer_national_id: Mapped[str | None] = mapped_column(String(40))
    customer_address: Mapped[str | None] = mapped_column(String(300))
    customer_email: Mapped[str | None] = mapped_column(String(120))
    customer_kind: Mapped[str | None] = mapped_column(String(20))      # فرد / شركة
    customer_source: Mapped[str | None] = mapped_column(String(60))    # مصدر العميل
    salesperson: Mapped[str | None] = mapped_column(String(120))       # الموظف المسؤول (اسم وقت البيع)
    salesperson_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"), index=True)  # نفس الموظف بحسابه
    car_kind: Mapped[str] = mapped_column(String(10), default="used", server_default="used")
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid", server_default="unpaid")
    delivery_status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    asking_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    agreed_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    discount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    discount_reason: Mapped[str | None] = mapped_column(String(200))
    extra_fees: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    broker_commission: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    salesperson_commission: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    min_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    price_before: Mapped[float | None] = mapped_column(Numeric(14, 2))
    price_after: Mapped[float | None] = mapped_column(Numeric(14, 2))
    below_min: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    approved_by_id: Mapped[int | None] = mapped_column(Integer)
    approved_at: Mapped[object | None] = mapped_column(DateTime)
    tradein_value: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    tradein_fair: Mapped[float | None] = mapped_column(Numeric(14, 2))
    tradein_approved_by_id: Mapped[int | None] = mapped_column(Integer)
    tradein_approved_at: Mapped[object | None] = mapped_column(DateTime)
    tradein_json: Mapped[str | None] = mapped_column(Text)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("sales_invoices.id"), index=True)
    plan_id: Mapped[int | None] = mapped_column(Integer)
    sale_contract_id: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int | None] = mapped_column(Integer)
    broker_id: Mapped[int | None] = mapped_column(ForeignKey("car_brokers.id"), index=True)
    # استرجاع العربية بعد البيع: السعر اللي دفعناه واليوم اللي رجعت فيه
    buyback_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    bought_back_on: Mapped[date | None] = mapped_column(Date)


class CarDealPayment(IdMixin, TimestampMixin, Base):
    """سطر دفع داخل الصفقة: طريقة + مبلغ + بياناتها.

    الخزينة بتتحدث بالمدفوع فعلاً بس (collected=1)؛ الشيك والتمويل البنكي بيتسجلوا مستحقين
    لحد التحصيل، والتقسيط بيتحول لخطة أقساط على مسار العقد الموجود.
    """
    __tablename__ = "car_deal_payments"
    deal_id: Mapped[int] = mapped_column(PK, ForeignKey("car_deals.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="cash", server_default="cash")
    method_code: Mapped[str | None] = mapped_column(String(30))
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    bank_name: Mapped[str | None] = mapped_column(String(120))
    reference: Mapped[str | None] = mapped_column(String(120))
    cheque_no: Mapped[str | None] = mapped_column(String(60))
    cheque_bank: Mapped[str | None] = mapped_column(String(120))
    cheque_due_on: Mapped[date | None] = mapped_column(Date)
    card_ref: Mapped[str | None] = mapped_column(String(120))
    finance_entity: Mapped[str | None] = mapped_column(String(120))
    finance_ref: Mapped[str | None] = mapped_column(String(120))
    instalment_months: Mapped[int | None] = mapped_column(Integer)
    instalment_first_due: Mapped[date | None] = mapped_column(Date)
    interest: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    instalment_amount: Mapped[float | None] = mapped_column(Numeric(14, 2))
    collected: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    collected_on: Mapped[date | None] = mapped_column(Date)


class CarDelivery(IdMixin, TimestampMixin, Base):
    """محضر تسليم العربية: التسليم خطوة مستقلة بعد البيع، وبعدها بس الحالة تبقى «تم التسليم»."""
    __tablename__ = "car_deliveries"
    deal_id: Mapped[int] = mapped_column(PK, ForeignKey("car_deals.id"), unique=True, index=True)
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    receiver_name: Mapped[str | None] = mapped_column(String(200))
    delivered_at: Mapped[object | None] = mapped_column(DateTime)
    odometer_km: Mapped[float | None] = mapped_column(Numeric(12, 1))
    car_condition: Mapped[str | None] = mapped_column(String(300))
    keys_count: Mapped[int | None] = mapped_column(Integer)
    documents: Mapped[str | None] = mapped_column(Text)
    accessories: Mapped[str | None] = mapped_column(Text)
    photos: Mapped[str | None] = mapped_column(Text)
    customer_signature: Mapped[str | None] = mapped_column(String(200))
    staff_signature: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int | None] = mapped_column(Integer)


class BrokerCommissionPayment(IdMixin, TimestampMixin, Base):
    """دفعة عمولة سمسرة: كل دفعة قيدها (مدين 2300 عمولات مستحقة / دائن الخزينة اللي دفعت).

    العمولة المستحقة نفسها مش مخزّنة هنا: بتتحسب من صفقات البيع (CarDeal.broker_commission)،
    فمافيش رقمين يتضاربوا. الجدول ده سجل الدفعات بس."""
    __tablename__ = "broker_commission_payments"
    __table_args__ = (CheckConstraint("amount > 0", name="broker_commission_amount_positive"),
                      CheckConstraint("status IN ('posted','voided')", name="broker_commission_status_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    broker_id: Mapped[int] = mapped_column(PK, ForeignKey("car_brokers.id"), index=True)
    deal_id: Mapped[int | None] = mapped_column(PK, ForeignKey("car_deals.id"), index=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    paid_on: Mapped[date] = mapped_column(Date)
    account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"))  # الخزينة اللي دفعت
    note: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="posted", server_default="posted")
    entry_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_entries.id"))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))


class CarWarranty(IdMixin, TimestampMixin, Base):
    """ضمان العربية بعد البيع: بيبدأ بتاريخ، لمدة شهور أو مسافة كيلومترات، ومين اللي مسؤول عنه."""
    __tablename__ = "car_warranties"
    __table_args__ = (CheckConstraint("months > 0", name="car_warranty_months_positive"),
                      CheckConstraint("status IN ('active','expired','voided')", name="car_warranty_status_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    deal_id: Mapped[int | None] = mapped_column(PK, ForeignKey("car_deals.id"), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(160))
    starts_on: Mapped[date] = mapped_column(Date)
    months: Mapped[int] = mapped_column(Integer, default=12, server_default="12")
    km_limit: Mapped[float | None] = mapped_column(Numeric(14, 2))
    provider: Mapped[str | None] = mapped_column(String(160))
    note: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    created_by_id: Mapped[int | None] = mapped_column(Integer)


class CarBroker(IdMixin, TimestampMixin, Base):
    """سمسار/وسيط: ملف بعمولته. العمولة إما مبلغ ثابت، أو نسبة من سعر البيع، أو نسبة من الربح."""
    __tablename__ = "car_brokers"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(50))
    phone2: Mapped[str | None] = mapped_column(String(50))
    national_id: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(300))
    note: Mapped[str | None] = mapped_column(String(500))
    commission_kind: Mapped[str] = mapped_column(String(20), default="fixed", server_default="fixed")
    commission_value: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class CarQuote(IdMixin, TimestampMixin, Base):
    """عرض سعر لعربية قبل البيع: بيتحول لصفقة بضغطة، ومش بيرحّل أي فلوس أو مخزون."""
    __tablename__ = "car_quotes"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str | None] = mapped_column(String(40), index=True)
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(200))
    customer_phone: Mapped[str | None] = mapped_column(String(50))
    customer_national_id: Mapped[str | None] = mapped_column(String(40))
    customer_address: Mapped[str | None] = mapped_column(String(300))
    broker_id: Mapped[int | None] = mapped_column(ForeignKey("car_brokers.id"), index=True)
    asking_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    agreed_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    discount: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    extra_fees: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    net_total: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    valid_until: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    note: Mapped[str | None] = mapped_column(String(500))
    converted_deal_id: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[int | None] = mapped_column(Integer)


class CarBatch(IdMixin, TimestampMixin, Base):
    """دفعة عربيات دخلت المعرض مرة واحدة: نوع واحد للدفعة كلها (جديدة أو مستعملة).

    الدفعة مستند تجميعي بس: كل عربية بتفضل كارت عربي عادي في المعرض، والدفعة بتحتفظ
    بصفوفها ومنهم نقدر نرجع للعربيات اللي دخلت مع بعض ومن مين وبكام.
    """
    __tablename__ = "car_batches"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(30))
    kind: Mapped[str] = mapped_column(String(10), default="used")     # new / used — نوع واحد للدفعة
    supplier_name: Mapped[str | None] = mapped_column(String(200))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    received_on: Mapped[date] = mapped_column(Date, default=date.today)
    total_cost: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    cars_count: Mapped[int] = mapped_column(Integer, default=0)
    purchase_order_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_orders.id"))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class CarBatchLine(IdMixin, TimestampMixin, Base):
    """صف في الدفعة: العربية زي ما اتكتبت، والتكلفة اللي اتخصصت لها.

    التكلفة = سعر الوحدة لو مكتوب، وإلا نصيبها من الباقي بالتساوي — والقيمة دي هي
    اللي راحت لملف العربية كسعر شراء، فمفيش رقمين مختلفين.
    """
    __tablename__ = "car_batch_lines"
    batch_id: Mapped[int] = mapped_column(PK, ForeignKey("car_batches.id"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    variant_id: Mapped[int | None] = mapped_column(ForeignKey("product_variants.id"))
    brand: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120))
    trim: Mapped[str | None] = mapped_column(String(120))
    model_year: Mapped[int | None] = mapped_column(Integer)
    color: Mapped[str | None] = mapped_column(String(60))
    plate_no: Mapped[str | None] = mapped_column(String(40))
    chassis_no: Mapped[str | None] = mapped_column(String(60))
    engine_no: Mapped[str | None] = mapped_column(String(60))
    unit_price: Mapped[float | None] = mapped_column(Numeric(14, 2))     # المكتوب، لو فيه
    asking_price: Mapped[float | None] = mapped_column(Numeric(14, 2))   # سعر البيع اللي هيتعرض بيه
    asking_price_max: Mapped[float | None] = mapped_column(Numeric(14, 2))  # آخر المدى (اختياري)
    cost: Mapped[float] = mapped_column(Numeric(14, 2), default=0)       # اللي اتحسب فعلاً


class CarExchangeDeal(IdMixin, TimestampMixin, Base):
    """صفقة استبدال سيارة — بيانات الصفقة نفسها.

    المرحلة ١ و٢ بس في الباكدج ده: العميل وعربيته. الصفقة بتفضل «مسودة» لحد ما التقييم
    والاعتماد والإتمام يتبنوا، ومفيش أي حركة مخزون ولا قيد محاسبي بيتولد من الصفقة هنا.
    """
    __tablename__ = "car_exchange_deals"
    __table_args__ = (UniqueConstraint("company_id", "number"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft", index=True)
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(120))
    customer_phone: Mapped[str | None] = mapped_column(String(50))
    # عربية العميل (اللي داخلة في الاستبدال)
    car_brand: Mapped[str | None] = mapped_column(String(60))
    car_model: Mapped[str | None] = mapped_column(String(60))
    car_year: Mapped[int | None] = mapped_column(Integer)
    car_color: Mapped[str | None] = mapped_column(String(40))
    chassis_no: Mapped[str | None] = mapped_column(String(60))
    engine_no: Mapped[str | None] = mapped_column(String(60))
    plate_no: Mapped[str | None] = mapped_column(String(40))
    odometer_km: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    licence_status: Mapped[str | None] = mapped_column(String(20))       # valid / expired
    licence_expires_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    # ── المرحلة ٣-٤: تقييم عربية العميل واختيار عربية المعرض وحساب الفرق ──
    # كلها بيانات بس: مفيش حركة مخزون ولا قيد لحد ما الصفقة تتكمل.
    showroom_product_id: Mapped[int | None] = mapped_column(PK, ForeignKey("products.id"), index=True)
    valuation_json: Mapped[str | None] = mapped_column(Text)          # بنود الفحص زي فحص المشتريات
    requested_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))   # اللي العميل طالبه
    valuation_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))   # تقييم المعرض
    repair_estimate: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))   # تقدير مصاريف الإصلاح
    approved_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))    # سعر الشراء المعتمد
    approved_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CarExchangePhoto(IdMixin, TimestampMixin, Base):
    __tablename__ = "car_exchange_photos"
    deal_id: Mapped[int] = mapped_column(PK, ForeignKey("car_exchange_deals.id"), index=True)
    image: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class CarExchangeDocument(IdMixin, TimestampMixin, Base):
    __tablename__ = "car_exchange_documents"
    deal_id: Mapped[int] = mapped_column(PK, ForeignKey("car_exchange_deals.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))          # licence / registration / contract / other
    number: Mapped[str | None] = mapped_column(String(60))
    image: Mapped[str | None] = mapped_column(Text)


class CarRefund(IdMixin, TimestampMixin, Base):
    """طلب رد أموال لاسترجاع عربية مباعة: طلب → اعتماد → تنفيذ. التنفيذ بيعمل مرتجع بيع حقيقي."""
    __tablename__ = "car_refunds"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20), default="car_return")
    status: Mapped[str] = mapped_column(String(20), default="pending_review")
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("sales_invoices.id"))
    invoice_line_id: Mapped[int | None] = mapped_column(ForeignKey("sales_invoice_lines.id"))
    # إلغاء حجز: الطلب مربوط بالحجز نفسه، والعربون هو المبلغ المستحق رده
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("car_reservations.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    cash_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    credit_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    paid_on_invoice: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    # إلغاء حجز: الجزء اللي المعرض حتفظ به من العربون (رسوم إلغاء) = العربون − المردود
    forfeited_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    reason: Mapped[str | None] = mapped_column(String(300))
    car_condition: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(String(500))
    method_code: Mapped[str | None] = mapped_column(String(30))
    return_number: Mapped[str | None] = mapped_column(String(20))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_by_name: Mapped[str | None] = mapped_column(String(100))
    reviewed_by_name: Mapped[str | None] = mapped_column(String(100))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_name: Mapped[str | None] = mapped_column(String(100))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_by_name: Mapped[str | None] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("company_id", "number", name="uq_car_refund_number"),)
