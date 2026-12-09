from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Category, User
from app.schemas import BudgetOut, BudgetUpsert
from app.security import data_owner_id, get_current_user, require_holder
from app.services.audit import write_audit
from app.services.budgets import emit_budget_alerts, list_budgets, upsert_budget

router = APIRouter(prefix="/api", tags=["budgets"])


@router.get("/budgets", response_model=list[BudgetOut])
def get_budgets(
    month: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BudgetOut]:
    owner_id = data_owner_id(user)
    month = month or date.today().strftime("%Y-%m")
    return list_budgets(db, owner_id, month)


@router.put("/budgets/{category_id}", response_model=BudgetOut)
def put_budget(
    category_id: int,
    payload: BudgetUpsert,
    month: str | None = None,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> BudgetOut:
    category = db.get(Category, category_id)
    if category is None or category.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Category not found")
    month = month or date.today().strftime("%Y-%m")
    budget = upsert_budget(db, user.id, category_id, month, payload.amount)
    write_audit(db, user.id, "BUDGET_UPSERT", "budget", str(budget.id), f"{month}:{payload.amount}")
    emit_budget_alerts(db, user.id, month)
    db.commit()
    rows = list_budgets(db, user.id, month)
    return next(r for r in rows if r.category_id == category_id)
