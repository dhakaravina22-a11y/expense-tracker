from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Budget, BudgetStatus, Category, Transaction, TxDirection
from app.schemas import BudgetOut
from app.services.notifications import UiNotificationService


def _month_bounds(month: str) -> tuple[date, date, int, int]:
    year, mon = map(int, month.split("-"))
    days = calendar.monthrange(year, mon)[1]
    start = date(year, mon, 1)
    end = date(year, mon, days)
    today = date.today()
    day_of_month = today.day if start <= today <= end else (days if today > end else 1)
    return start, end, day_of_month, days


def category_spend(db: Session, owner_id: int, category_id: int, start: date, end: date) -> Decimal:
    total = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.category_id == category_id,
            Transaction.direction == TxDirection.DEBIT,
            Transaction.is_transfer.is_(False),
            Transaction.skipped.is_(False),
            Transaction.tx_date >= start,
            Transaction.tx_date <= end,
        )
        .scalar()
    )
    return Decimal(total)


def compute_budget_row(db: Session, owner_id: int, budget: Budget, month: str) -> BudgetOut:
    start, end, day_of_month, days_in_month = _month_bounds(month)
    spent = category_spend(db, owner_id, budget.category_id, start, end)
    utilisation = float(spent / budget.amount) if budget.amount else 0.0
    projected = (spent / day_of_month * days_in_month) if day_of_month else spent
    status = BudgetStatus.OK
    if spent >= budget.amount:
        status = BudgetStatus.EXCEEDED
    elif projected > budget.amount:
        status = BudgetStatus.PROJECTED_OVERSPEND
    else:
        for threshold in sorted(get_settings().budget_thresholds, reverse=True):
            if utilisation >= threshold:
                status = BudgetStatus.THRESHOLD
                break
    category = db.get(Category, budget.category_id)
    return BudgetOut(
        category_id=budget.category_id,
        category=category.name if category else str(budget.category_id),
        budget=budget.amount,
        spent=spent,
        remaining=budget.amount - spent,
        utilisation=round(utilisation, 4),
        day_of_month=day_of_month,
        days_in_month=days_in_month,
        projected=Decimal(str(round(float(projected), 2))),
        status=status,
    )


def list_budgets(db: Session, owner_id: int, month: str) -> list[BudgetOut]:
    budgets = db.query(Budget).filter(Budget.owner_id == owner_id, Budget.month == month).all()
    return [compute_budget_row(db, owner_id, b, month) for b in budgets]


def upsert_budget(db: Session, owner_id: int, category_id: int, month: str, amount: Decimal) -> Budget:
    row = (
        db.query(Budget)
        .filter(Budget.owner_id == owner_id, Budget.category_id == category_id, Budget.month == month)
        .first()
    )
    if row:
        row.amount = amount
    else:
        row = Budget(owner_id=owner_id, category_id=category_id, month=month, amount=amount)
        db.add(row)
    db.flush()
    return row


def emit_budget_alerts(db: Session, owner_id: int, month: str) -> None:
    notifier = UiNotificationService(db)
    for row in list_budgets(db, owner_id, month):
        if row.status == BudgetStatus.OK:
            continue
        title = f"Budget {row.status.value}: {row.category}"
        message = (
            f"{row.category}: spent {row.spent} of {row.budget} "
            f"({row.utilisation:.0%}), projected {row.projected}"
        )
        ntype = "PROJECTED_OVERSPEND" if row.status == BudgetStatus.PROJECTED_OVERSPEND else "BUDGET"
        notifier.notify(owner_id, ntype, title, message)
