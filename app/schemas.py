from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import (
    AccountType,
    BudgetStatus,
    CategoriserName,
    NotificationType,
    StatementFormat,
    TxDirection,
    UserRole,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str
    password: str = Field(min_length=6)
    role: UserRole = UserRole.ACCOUNT_HOLDER
    household_owner_email: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: UserRole
    household_id: int | None = None


class AccountCreate(BaseModel):
    name: str
    bank_name: str
    account_type: AccountType = AccountType.CHECKING
    statement_format: StatementFormat = StatementFormat.CSV
    pdf_password: str | None = None
    currency: str = "USD"


class AccountUpdate(BaseModel):
    name: str | None = None
    bank_name: str | None = None
    account_type: AccountType | None = None
    statement_format: StatementFormat | None = None
    pdf_password: str | None = None
    currency: str | None = None


class AccountOut(ORMModel):
    id: int
    name: str
    bank_name: str
    account_type: AccountType
    statement_format: StatementFormat
    currency: str
    created_at: datetime


class CategoryCreate(BaseModel):
    name: str


class CategoryOut(ORMModel):
    id: int
    name: str
    is_default: bool


class RuleCreate(BaseModel):
    category_id: int
    pattern: str
    match_field: str = "description"
    priority: int = 10


class RuleOut(ORMModel):
    id: int
    category_id: int
    pattern: str
    match_field: str
    priority: int


class TransactionOut(ORMModel):
    id: int
    account_id: int
    tx_date: date
    description: str
    merchant: str | None
    amount: Decimal
    direction: TxDirection
    category_id: int | None
    categoriser: CategoriserName
    confidence: float
    reason: str | None
    needs_review: bool
    is_transfer: bool
    skipped: bool


class CategoryUpdateRequest(BaseModel):
    category_id: int | None = None
    remember_merchant: bool = True
    create_rule_pattern: str | None = None
    skip: bool = False


class BudgetUpsert(BaseModel):
    amount: Decimal = Field(gt=0)


class BudgetOut(BaseModel):
    category_id: int
    category: str
    budget: Decimal
    spent: Decimal
    remaining: Decimal
    utilisation: float
    day_of_month: int
    days_in_month: int
    projected: Decimal
    status: BudgetStatus


class ImportResult(BaseModel):
    import_id: int
    imported_count: int
    skipped_count: int
    status: str
    message: str | None = None


class NotificationOut(ORMModel):
    id: int
    type: NotificationType
    title: str
    message: str
    is_read: bool
    created_at: datetime


class DashboardOut(BaseModel):
    month: str
    total_spent: Decimal
    total_income: Decimal
    total_budget: Decimal
    budgets: list[BudgetOut]
    review_count: int
    recurring: list[dict[str, Any]]
    last_imports: list[dict[str, Any]]
    notifications: list[NotificationOut]


class ReportOut(BaseModel):
    period: str
    period_type: str
    income: Decimal
    spending: Decimal
    savings: Decimal
    by_category: list[dict[str, Any]]
    categoriser_share: list[dict[str, Any]]
    recurring: list[dict[str, Any]]
    trends: list[dict[str, Any]]
