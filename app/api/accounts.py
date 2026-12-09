from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import BankAccount, Category, User
from app.schemas import AccountCreate, AccountOut, AccountUpdate, CategoryCreate, CategoryOut
from app.security import data_owner_id, get_current_user, require_holder
from app.services.audit import write_audit
from app.services.defaults import ensure_default_categories

router = APIRouter(prefix="/api", tags=["accounts"])


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[BankAccount]:
    owner_id = data_owner_id(user)
    return db.query(BankAccount).filter(BankAccount.owner_id == owner_id).order_by(BankAccount.id).all()


@router.post("/accounts", response_model=AccountOut)
def create_account(
    payload: AccountCreate,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> BankAccount:
    account = BankAccount(owner_id=user.id, **payload.model_dump())
    db.add(account)
    db.flush()
    write_audit(db, user.id, "ACCOUNT_CREATE", "account", str(account.id), account.name)
    db.commit()
    db.refresh(account)
    return account


@router.put("/accounts/{account_id}", response_model=AccountOut)
def update_account(
    account_id: int,
    payload: AccountUpdate,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> BankAccount:
    account = db.get(BankAccount, account_id)
    if account is None or account.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Account not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, key, value)
    write_audit(db, user.id, "ACCOUNT_UPDATE", "account", str(account.id), account.name)
    db.commit()
    db.refresh(account)
    return account


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Category]:
    owner_id = data_owner_id(user)
    ensure_default_categories(db, owner_id)
    db.commit()
    return db.query(Category).filter(Category.owner_id == owner_id).order_by(Category.name).all()


@router.post("/categories", response_model=CategoryOut)
def create_category(
    payload: CategoryCreate,
    user: User = Depends(require_holder),
    db: Session = Depends(get_db),
) -> Category:
    name = payload.name.strip().upper()
    existing = (
        db.query(Category).filter(Category.owner_id == user.id, Category.name == name).first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists")
    category = Category(owner_id=user.id, name=name, is_default=False)
    db.add(category)
    db.flush()
    write_audit(db, user.id, "CATEGORY_CREATE", "category", str(category.id), name)
    db.commit()
    db.refresh(category)
    return category
