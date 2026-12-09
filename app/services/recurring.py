from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from statistics import mean

from sqlalchemy.orm import Session

from app.models import Transaction, TxDirection
from app.parsers.base import guess_merchant
from app.services.categorisation import merchant_key


def _intervals(dates: list[date]) -> list[int]:
    ordered = sorted(dates)
    return [(b - a).days for a, b in zip(ordered, ordered[1:]) if (b - a).days > 0]


def detect_recurring(db: Session, owner_id: int) -> list[dict]:
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.direction == TxDirection.DEBIT,
            Transaction.is_transfer.is_(False),
            Transaction.skipped.is_(False),
        )
        .all()
    )
    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for tx in txs:
        key = merchant_key(tx.description, tx.merchant)
        by_merchant[key].append(tx)

    results: list[dict] = []
    for key, items in by_merchant.items():
        if len(items) < 3:
            continue
        amounts = [float(t.amount) for t in items]
        avg_amount = mean(amounts)
        if avg_amount <= 0:
            continue
        if max(abs(a - avg_amount) / avg_amount for a in amounts) > 0.2:
            continue
        intervals = _intervals([t.tx_date for t in items])
        if len(intervals) < 2:
            continue
        avg_interval = mean(intervals)
        if avg_interval < 5 or avg_interval > 40:
            # Keep monthly-ish and weekly-ish only for MVP light detection
            if not (25 <= avg_interval <= 35 or 6 <= avg_interval <= 9):
                continue
        if max(abs(i - avg_interval) for i in intervals) > max(5, avg_interval * 0.35):
            continue
        annual = Decimal(str(round(avg_amount * (365 / avg_interval), 2)))
        category_id = next((t.category_id for t in items if t.category_id), None)
        results.append(
            {
                "merchant": key.title(),
                "typical_amount": round(avg_amount, 2),
                "interval_days": round(avg_interval, 1),
                "occurrences": len(items),
                "annualised_cost": float(annual),
                "category_id": category_id,
            }
        )
    results.sort(key=lambda r: r["annualised_cost"], reverse=True)
    return results


def recurring_hints_for_owner(db: Session, owner_id: int) -> dict[str, tuple[int, float]]:
    hints: dict[str, tuple[int, float]] = {}
    for item in detect_recurring(db, owner_id):
        if item.get("category_id"):
            hints[item["merchant"].upper()] = (item["category_id"], float(item["typical_amount"]))
    return hints
