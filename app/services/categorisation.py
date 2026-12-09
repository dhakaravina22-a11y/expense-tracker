from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.domain.interfaces import CategorisationResult, ICategoriser
from app.models import CategoriserName, KeywordRule, MerchantMemory, UserRule
from app.parsers.base import guess_merchant


def merchant_key(description: str, merchant: str | None) -> str:
    return (merchant or guess_merchant(description)).strip().upper()


class UserRuleCategoriser(ICategoriser):
    def __init__(self, db: Session, owner_id: int) -> None:
        self.rules = (
            db.query(UserRule)
            .filter(UserRule.owner_id == owner_id)
            .order_by(UserRule.priority.asc(), UserRule.id.asc())
            .all()
        )

    def categorise(self, description: str, merchant: str | None, amount: Decimal) -> CategorisationResult | None:
        haystacks = {
            "description": description.upper(),
            "merchant": (merchant or guess_merchant(description)).upper(),
        }
        for rule in self.rules:
            text = haystacks.get(rule.match_field, haystacks["description"])
            if rule.pattern.upper() in text:
                return CategorisationResult(
                    category_id=rule.category_id,
                    categoriser=CategoriserName.USER_RULE.value,
                    confidence=0.95,
                    reason=f"Matched user rule '{rule.pattern}'",
                    needs_review=False,
                )
        return None


class MerchantMemoryCategoriser(ICategoriser):
    def __init__(self, db: Session, owner_id: int) -> None:
        self.memory = {
            m.merchant_key.upper(): m
            for m in db.query(MerchantMemory).filter(MerchantMemory.owner_id == owner_id).all()
        }

    def categorise(self, description: str, merchant: str | None, amount: Decimal) -> CategorisationResult | None:
        key = merchant_key(description, merchant)
        hit = self.memory.get(key)
        if not hit:
            return None
        return CategorisationResult(
            category_id=hit.category_id,
            categoriser=CategoriserName.MERCHANT_MEMORY.value,
            confidence=0.9,
            reason=f"Remembered merchant '{key}'",
            needs_review=False,
        )


class KeywordCategoriser(ICategoriser):
    def __init__(self, db: Session, owner_id: int) -> None:
        self.rules = (
            db.query(KeywordRule)
            .filter(KeywordRule.owner_id == owner_id)
            .order_by(KeywordRule.priority.asc(), KeywordRule.id.asc())
            .all()
        )

    def categorise(self, description: str, merchant: str | None, amount: Decimal) -> CategorisationResult | None:
        text = f"{description} {merchant or ''}".upper()
        for rule in self.rules:
            if rule.pattern.upper() in text:
                return CategorisationResult(
                    category_id=rule.category_id,
                    categoriser=CategoriserName.KEYWORD.value,
                    confidence=0.75,
                    reason=f"Keyword '{rule.pattern}'",
                    needs_review=False,
                )
        return None


class RecurringPatternCategoriser(ICategoriser):
    """Light heuristic: same merchant + similar amount seen often."""

    def __init__(self, known: dict[str, tuple[int, float]]) -> None:
        self.known = known

    def categorise(self, description: str, merchant: str | None, amount: Decimal) -> CategorisationResult | None:
        key = merchant_key(description, merchant)
        hit = self.known.get(key)
        if not hit:
            return None
        category_id, typical = hit
        if typical <= 0:
            return None
        if abs(float(amount) - typical) / typical > 0.15:
            return None
        return CategorisationResult(
            category_id=category_id,
            categoriser=CategoriserName.RECURRING_PATTERN.value,
            confidence=0.65,
            reason=f"Recurring pattern for '{key}'",
            needs_review=True,
        )


class CategoriserChain:
    def __init__(self, steps: list[ICategoriser]) -> None:
        self.steps = steps

    def categorise(self, description: str, merchant: str | None, amount: Decimal) -> CategorisationResult:
        for step in self.steps:
            result = step.categorise(description, merchant, amount)
            if result is not None:
                return result
        return CategorisationResult(
            category_id=None,
            categoriser=CategoriserName.UNRESOLVED.value,
            confidence=0.0,
            reason="No rule matched",
            needs_review=True,
        )


def build_chain(db: Session, owner_id: int, recurring_hints: dict[str, tuple[int, float]] | None = None) -> CategoriserChain:
    steps: list[ICategoriser] = [
        UserRuleCategoriser(db, owner_id),
        MerchantMemoryCategoriser(db, owner_id),
        KeywordCategoriser(db, owner_id),
    ]
    if recurring_hints:
        steps.append(RecurringPatternCategoriser(recurring_hints))
    return CategoriserChain(steps)


def remember_merchant(db: Session, owner_id: int, description: str, merchant: str | None, category_id: int) -> None:
    key = merchant_key(description, merchant)
    existing = (
        db.query(MerchantMemory)
        .filter(MerchantMemory.owner_id == owner_id, MerchantMemory.merchant_key == key)
        .first()
    )
    if existing:
        existing.category_id = category_id
        existing.hit_count += 1
    else:
        db.add(
            MerchantMemory(
                owner_id=owner_id,
                merchant_key=key,
                category_id=category_id,
                hit_count=1,
            )
        )
