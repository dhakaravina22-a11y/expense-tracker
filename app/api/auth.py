from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User, UserRole
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services.audit import write_audit
from app.services.defaults import ensure_default_categories

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    household_id = None
    role = payload.role
    if role == UserRole.HOUSEHOLD_VIEWER:
        if not payload.household_owner_email:
            raise HTTPException(status_code=400, detail="household_owner_email required for viewer")
        owner = db.query(User).filter(User.email == payload.household_owner_email.lower()).first()
        if owner is None or owner.role != UserRole.ACCOUNT_HOLDER:
            raise HTTPException(status_code=400, detail="Account Holder not found")
        household_id = owner.id

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=role,
        household_id=household_id,
    )
    db.add(user)
    db.flush()
    if user.role == UserRole.ACCOUNT_HOLDER:
        ensure_default_categories(db, user.id)
    write_audit(db, user.id, "REGISTER", "user", str(user.id), user.email)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
