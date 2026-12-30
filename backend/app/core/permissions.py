"""Permission catalog. Codes look like '<module>.<action>'. Synced to the DB by the seed."""

CRUD = ("view", "create", "update", "delete")

MODULES: dict[str, tuple[str, ...]] = {
    "dashboard": ("view",),
    "sales": CRUD + ("approve", "refund", "sell_below_min"),
    # إقفال الوردية: صلاحيات مستقلة لأن اللي بيعدّ الفلوس مش بالضرورة اللي بيبيع
    "shift": ("view", "open", "close", "close_on_behalf", "approve_variance", "view_all"),
    "inventory": CRUD + ("adjust", "transfer"),
    "warehouses": CRUD,
    "products": CRUD,
    "purchases": CRUD + ("approve", "refund"),
    "suppliers": CRUD,
    "customers": CRUD,
    "accounting": CRUD + ("post", "close_period"),
    "expenses": CRUD + ("approve",),
    "assets": CRUD,
    "pnl": ("view",),
    "financial_statements": ("view", "export"),
    "cogs": ("view",),
    "hr": CRUD,
    "employees": CRUD,
    "attendance": CRUD,
    "payroll": CRUD + ("approve", "pay"),
    "loans": CRUD + ("approve",),
    "leave": CRUD + ("approve",),
    "performance": ("view", "create"),
    "users": CRUD,
    "roles": CRUD,
    "reports": ("view", "export"),
    "audit": ("view",),
    "settings": ("view", "update"),
    # The phone links hand out access to the whole system, so they are their own permission.
    "phone": ("view", "manage"),
    "organization": CRUD,
    "wallets": ("view", "create", "update"),
    "modules": ("view", "update"),
    "clothing": ("view", "update"),
    "cars": ("view", "update", "approve"),
    "electronics": ("view", "update"),
    "restaurants": ("view", "update"),
    "furniture": ("view", "update"),
}


def all_permission_codes() -> list[str]:
    return [f"{m}.{a}" for m, actions in MODULES.items() for a in actions]
