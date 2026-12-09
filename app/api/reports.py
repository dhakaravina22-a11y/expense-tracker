from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ImportBatch, Transaction, TxDirection, User
from app.schemas import DashboardOut, NotificationOut, ReportOut
from app.security import data_owner_id, get_current_user, require_holder
from app.services.budgets import list_budgets
from app.services.notifications import list_notifications, mark_read
from app.services.recurring import detect_recurring
from app.services.reports import build_report

router = APIRouter(prefix="/api", tags=["reports"])


@router.get("/reports", response_model=ReportOut)
def reports(
    period: str | None = None,
    period_type: str = "month",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    owner_id = data_owner_id(user)
    period = period or date.today().strftime("%Y-%m")
    return build_report(db, owner_id, period, period_type)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> DashboardOut:
    owner_id = data_owner_id(user)
    month = date.today().strftime("%Y-%m")
    budgets = list_budgets(db, owner_id, month)
    total_budget = sum((b.budget for b in budgets), Decimal("0"))
    start = date.today().replace(day=1)
    spent = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.direction == TxDirection.DEBIT,
            Transaction.is_transfer.is_(False),
            Transaction.skipped.is_(False),
            Transaction.tx_date >= start,
        )
        .scalar()
    )
    income = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.direction == TxDirection.CREDIT,
            Transaction.is_transfer.is_(False),
            Transaction.skipped.is_(False),
            Transaction.tx_date >= start,
        )
        .scalar()
    )
    review_count = (
        db.query(func.count(Transaction.id))
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.needs_review.is_(True),
            Transaction.skipped.is_(False),
        )
        .scalar()
    )
    imports = (
        db.query(ImportBatch)
        .filter(ImportBatch.owner_id == owner_id)
        .order_by(ImportBatch.created_at.desc())
        .limit(10)
        .all()
    )
    last_imports = [
        {
            "id": i.id,
            "account_id": i.account_id,
            "filename": i.filename,
            "status": i.status,
            "imported_count": i.imported_count,
            "skipped_count": i.skipped_count,
            "created_at": i.created_at.isoformat() if i.created_at else None,
            "message": i.message,
        }
        for i in imports
    ]
    notes = list_notifications(db, owner_id)
    return DashboardOut(
        month=month,
        total_spent=Decimal(spent),
        total_income=Decimal(income),
        total_budget=total_budget,
        budgets=budgets,
        review_count=int(review_count or 0),
        recurring=detect_recurring(db, owner_id)[:10],
        last_imports=last_imports,
        notifications=[NotificationOut.model_validate(n) for n in notes],
    )


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owner_id = data_owner_id(user)
    return list_notifications(db, owner_id)


@router.post("/notifications/read")
def read_notifications(
    notification_id: int | None = None,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
):
    count = mark_read(db, user.id, notification_id)
    db.commit()
    return {"marked": count}
