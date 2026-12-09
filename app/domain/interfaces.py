from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass
class ParsedTransaction:
    tx_date: date
    description: str
    amount: Decimal
    direction: str  # DEBIT / CREDIT
    balance_after: Decimal | None = None
    merchant: str | None = None


@dataclass
class CategorisationResult:
    category_id: int | None
    categoriser: str
    confidence: float
    reason: str
    needs_review: bool


class IStatementParser(ABC):
    @abstractmethod
    def parse(self, path: Path, password: str | None = None) -> list[ParsedTransaction]:
        raise NotImplementedError


class ICategoriser(ABC):
    @abstractmethod
    def categorise(self, description: str, merchant: str | None, amount: Decimal) -> CategorisationResult | None:
        raise NotImplementedError


class INotificationService(ABC):
    @abstractmethod
    def notify(self, owner_id: int, ntype: str, title: str, message: str) -> None:
        raise NotImplementedError
