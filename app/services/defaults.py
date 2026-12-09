from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Category, KeywordRule

DEFAULT_CATEGORIES = [
    "FOOD",
    "TRAVEL",
    "RENT",
    "CASH",
    "SHOPPING",
    "BILLS",
    "ANONYMOUS",
    "INCOME",
    "TRANSFER",
]

DEFAULT_KEYWORDS: list[tuple[str, str]] = [
    ("FOOD", "UBER EATS"),
    ("FOOD", "DOORDASH"),
    ("FOOD", "STARBUCKS"),
    ("FOOD", "MCDONALD"),
    ("FOOD", "GROCERY"),
    ("FOOD", "WHOLE FOODS"),
    ("TRAVEL", "UBER"),
    ("TRAVEL", "LYFT"),
    ("TRAVEL", "AIRLINE"),
    ("TRAVEL", "DELTA"),
    ("TRAVEL", "HOTEL"),
    ("RENT", "RENT"),
    ("RENT", "LANDLORD"),
    ("CASH", "ATM"),
    ("CASH", "WITHDRAWAL"),
    ("SHOPPING", "AMAZON"),
    ("SHOPPING", "TARGET"),
    ("SHOPPING", "WALMART"),
    ("BILLS", "ELECTRIC"),
    ("BILLS", "INTERNET"),
    ("BILLS", "VERIZON"),
    ("BILLS", "INSURANCE"),
    ("INCOME", "PAYROLL"),
    ("INCOME", "DIRECT DEP"),
    ("INCOME", "SALARY"),
]


def ensure_default_categories(db: Session, owner_id: int) -> dict[str, Category]:
    existing = {
        c.name.upper(): c
        for c in db.query(Category).filter(Category.owner_id == owner_id).all()
    }
    for name in DEFAULT_CATEGORIES:
        if name not in existing:
            cat = Category(owner_id=owner_id, name=name, is_default=True)
            db.add(cat)
            db.flush()
            existing[name] = cat
    if not db.query(KeywordRule).filter(KeywordRule.owner_id == owner_id).first():
        for category_name, pattern in DEFAULT_KEYWORDS:
            category = existing.get(category_name)
            if category is None:
                continue
            db.add(
                KeywordRule(
                    owner_id=owner_id,
                    category_id=category.id,
                    pattern=pattern,
                    priority=100,
                )
            )
    db.flush()
    return existing
