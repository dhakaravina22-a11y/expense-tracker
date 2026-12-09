from __future__ import annotations

import shutil
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import BankAccount, CategoriserName, Transaction, User, UserRule
from app.schemas import CategoryUpdateRequest, ImportResult, RuleCreate, RuleOut, TransactionOut
from app.security import data_owner_id, get_current_user, require_holder
from app.services.audit import write_audit
from app.services.categorisation import remember_merchant
from app.services.importing import import_statement
from app.services.notifications import UiNotificationService

router = APIRouter(prefix="/api", tags=["transactions"])


@router.post("/accounts/{account_id}/import", response_model=ImportResult)
async def import_account_statement(
    account_id: int,
    file: UploadFile = File(...),
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> ImportResult:
    account = db.get(BankAccount, account_id)
    if account is None or account.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Account not found")
    settings = get_settings()
    suffix = Path(file.filename or "statement.csv").suffix
    dest = settings.upload_dir / f"{user.id}_{account_id}_{date.today().isoformat()}{suffix}"
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    batch = import_statement(db, account, user.id, dest, file.filename or dest.name)
    db.commit()
    return ImportResult(
        import_id=batch.id,
        imported_count=batch.imported_count,
        skipped_count=batch.skipped_count,
        status=batch.status,
        message=batch.message,
    )


@router.get("/transactions/review", response_model=list[TransactionOut])
def review_queue(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Transaction]:
    owner_id = data_owner_id(user)
    settings = get_settings()
    stale_before = date.today() - timedelta(days=settings.review_reminder_days)
    items = (
        db.query(Transaction)
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.needs_review.is_(True),
            Transaction.skipped.is_(False),
        )
        .order_by(Transaction.tx_date.desc())
        .limit(200)
        .all()
    )
    stale = [t for t in items if t.created_at.date() <= stale_before]
    if stale and user.role.value == "ACCOUNT_HOLDER":
        UiNotificationService(db).notify(
            owner_id,
            "REVIEW_REMINDER",
            "Review queue reminder",
            f"{len(stale)} transactions pending review for {settings.review_reminder_days}+ days",
        )
        db.commit()
    return items


@router.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    limit: int = 100,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Transaction]:
    owner_id = data_owner_id(user)
    return (
        db.query(Transaction)
        .filter(Transaction.owner_id == owner_id)
        .order_by(Transaction.tx_date.desc(), Transaction.id.desc())
        .limit(min(limit, 500))
        .all()
    )


@router.put("/transactions/{transaction_id}/category", response_model=TransactionOut)
def update_category(
    transaction_id: int,
    payload: CategoryUpdateRequest,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> Transaction:
    tx = db.get(Transaction, transaction_id)
    if tx is None or tx.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if payload.skip:
        tx.skipped = True
        tx.needs_review = False
        write_audit(db, user.id, "TX_SKIP", "transaction", str(tx.id), tx.description)
    else:
        tx.category_id = payload.category_id
        tx.categoriser = CategoriserName.MANUAL
        tx.confidence = 1.0
        tx.reason = "Manual review"
        tx.needs_review = False
        if payload.remember_merchant and payload.category_id:
            remember_merchant(db, user.id, tx.description, tx.merchant, payload.category_id)
        if payload.create_rule_pattern and payload.category_id:
            db.add(
                UserRule(
                    owner_id=user.id,
                    category_id=payload.category_id,
                    pattern=payload.create_rule_pattern,
                    match_field="description",
                    priority=10,
                )
            )
        write_audit(db, user.id, "TX_CATEGORISE", "transaction", str(tx.id), str(payload.category_id))
    db.commit()
    db.refresh(tx)
    return tx


@router.post("/rules", response_model=RuleOut)
def create_rule(
    payload: RuleCreate,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> UserRule:
    rule = UserRule(owner_id=user.id, **payload.model_dump())
    db.add(rule)
    db.flush()
    write_audit(db, user.id, "RULE_CREATE", "rule", str(rule.id), rule.pattern)
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/rules", response_model=list[RuleOut])
def list_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[UserRule]:
    owner_id = data_owner_id(user)
    return db.query(UserRule).filter(UserRule.owner_id == owner_id).order_by(UserRule.priority).all()
