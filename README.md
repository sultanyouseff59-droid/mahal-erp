# Mahal ERP — محل لإدارة الأعمال

**Developed by Mahmoud Hagag — جميع الحقوق محفوظة © 2027**

---

## العربية

«محل» نظام إدارة أعمال (ERP) عربي كامل، بيشتغل على ويندوز كبرنامج مثبّت على الجهاز.
الشغل كله محلي: البرنامج وقاعدة البيانات على نفس الجهاز، ومش محتاج إنترنت غير للتحديثات.

### اللي جواه

- **بيع ومشتريات:** نقطة بيع بالباركود، فاتورة بيع وشراء، مرتجعات، عروض أسعار، دفع مقسّم
  (كاش / فودافون كاش / بطاقة)، آجل وأقساط.
- **مخزون:** أصناف بموديل واحد × ألوان × مقاسات، باركود لكل مقاس/لون، تحويل بين مخازن،
  جرد يدوي وجرد بالماسح، حد أدنى للمخزون لكل مقاس.
- **حسابات:** خزينة وبنوك ومحافظ، دفتر يومية، دليل حسابات، قيود، تقارير مالية،
  قائمة دخل، تكلفة مبيعات، أرصدة افتتاحية، شجرة مراكز تكلفة.
- **مصروفات:** تسجيل واعتماد، فئات، موازنات، مصروفات متكررة، عهد موظفين، مطالبات موردين.
- **موارد بشرية:** موظفين، حضور وانصراف، مرتبات، سلف.
- **سيارات:** معرض عربيات كامل — شراء، فحص، مستندات بصلاحية، حجز بعربون، بيع بالتقسيط،
  استبدال (trade-in)، مرتجع، عمولات سماسرة، ضمانات، جرد عربيات، عقد بيع مطبوع.
- **وحدات أنشطة:** ملابس، سيارات، إلكترونيات، مطاعم، أثاث، وأكثر — بتتفعّل من الإعدادات
  على نفس النواة، وإقفال وحدة مابيمسحش بياناتها.
- **الرئيسية والمساعد:** لوحة إحصائيات قابلة للتخصيص، مساعد ذكي بيرد على أسئلة الشغل،
  سكانر موبايل (الموبايل يمسح والصنف ينزل على اللابتوب على نفس الواي فاي).

### هيكل المشروع

| المجلد | إيه اللي جواه |
| --- | --- |
| `src/` | الواجهة — Next.js 14 (App Router) + TypeScript + Tailwind، عربي RTL وإنجليزي |
| `backend/` | الباك إند — FastAPI + SQLAlchemy + Alembic، وقاعدة PostgreSQL (أو SQLite في نسخة الديسكتوب) |
| `desktop-shell/` | شل الإلكترون اللي بيفتح البرنامج كنافذة على ويندوز |
| `sale-kit/` | سكربتات البناء والتغليف وفحص الإصدار |
| `update-package/` | سكربت التحديث اللي بيشتغل على جهاز العميل |
| `public/` | الصور والخطوط والأيقونات |
| `scripts/` | أدوات مساعدة للبناء |

### التشغيل

```bash
# 1) الإعدادات — انسخ الملف واملا القيم بتاعتك
cp .env.example .env

# 2) الباك إند
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3) الواجهة (في تيرمنال تاني، من جذر المشروع)
npm ci
npm run dev            # http://127.0.0.1:3000

# فحوص الجودة
npx tsc --noEmit       # لازم يعدي من غير أخطاء
npm run build
cd backend && pytest
```

أول تشغيل على قاعدة فاضية بيعمل حساب المدير من `FIRST_ADMIN_USERNAME` / `FIRST_ADMIN_PASSWORD`
في `.env` — غيّر كلمة السر بعد أول دخول.

### ملاحظات مهمة

- **مفيش أي بيانات حقيقية في الريبو.** كل السكربتات اللي بتضيف بيانات (`backend/seed_r*.py`،
  `backend/check_*.py`) بتشتغل على قاعدة مؤقتة وبتحط بيانات تجربة وهمية.
- `.env` وملفات القواعد والنسخ الاحتياطية واللوجات مستثناة في `.gitignore`.
- المشروع ده مابيستخدمش قاعدة بيانات جاهزة: أي تشغيل بيبدأ من قاعدة فاضية وبعدين تعمل حسابك.

---

## English

Mahal is a full Arabic-first ERP for shops and showrooms. It runs as a desktop app on
Windows: the app and the database live on the same machine, and no internet is needed
except for updates.

### What it does

- **Sales & purchasing** — barcode POS, sales and purchase invoices, returns, quotations,
  split payments (cash / Vodafone Cash / card), credit and instalments.
- **Inventory** — one model code with colours × sizes, a barcode per size/colour,
  transfers between warehouses, manual and scanner stock counts, per-size minimum stock.
- **Accounting** — treasury, banks and wallets, journal entries, chart of accounts,
  financial statements, P&L, COGS, opening balances.
- **Expenses** — register and approvals, categories, budgets, recurring expenses,
  staff custody, supplier claims.
- **HR** — employees, attendance, payroll, advances.
- **Cars** — full showroom flow: purchase, inspection, documents with expiry, reservations
  with deposits, instalment sales, trade-in, returns, broker commissions, warranties,
  car stock count, printed sale contract.
- **Activity modules** — clothing, cars, electronics, restaurants, furniture and more,
  switched on per company on top of one shared core. Turning a module off never deletes
  its data.
- **Home & assistant** — a customisable dashboard, a built-in assistant that answers
  questions about the shop's own numbers, and a phone scanner (the phone scans, the item
  lands on the laptop over the same Wi-Fi).

### Layout

| Folder | Contents |
| --- | --- |
| `src/` | Frontend — Next.js 14 (App Router), TypeScript, Tailwind; Arabic RTL and English |
| `backend/` | Backend — FastAPI, SQLAlchemy, Alembic; PostgreSQL (SQLite in the desktop build) |
| `desktop-shell/` | Electron shell that opens the app as a Windows window |
| `sale-kit/` | Build, packaging and release-check scripts |
| `update-package/` | The updater that runs on a customer machine |
| `public/` | Images, fonts, icons |
| `scripts/` | Build helpers |

### Running it

```bash
cp .env.example .env          # then fill in your own values

cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# in a second terminal, from the repo root
npm ci
npm run dev                   # http://127.0.0.1:3000

npx tsc --noEmit              # must pass with no errors
npm run build
cd backend && pytest
```

On a fresh database the first run creates the admin account from
`FIRST_ADMIN_USERNAME` / `FIRST_ADMIN_PASSWORD` in `.env`. Change that password after the
first login.

### Notes

- **No real business data is in this repository.** Every data script (`backend/seed_r*.py`,
  `backend/check_*.py`) builds a throwaway database and inserts made-up sample records.
- `.env`, database files, backups and logs are all excluded by `.gitignore`.
- There is no prebuilt database: every run starts empty and you create your own account.

---

Developed by **Mahmoud Hagag**. All rights reserved © 2027.
