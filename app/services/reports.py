from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Category, Transaction, TxDirection
from app.schemas import ReportOut
from app.services.recurring import detect_recurring


def _parse_period(period: str, period_type: str) -> tuple[date, date, str]:
    period_type = (period_type or "month").lower()
    if period_type == "year":
        year = int(period[:4])
        return date(year, 1, 1), date(year, 12, 31), f"{year}"
    if period_type == "quarter":
        # Accept 2026-Q1 or 2026-01 style (maps month to quarter)
        if "Q" in period.upper():
            year_s, q_s = period.upper().replace(" ", "").split("Q")
            year, q = int(year_s.strip("-")), int(q_s)
        else:
            year, mon = map(int, period.split("-")[:2])
            q = (mon - 1) // 3 + 1
        start_month = 3 * (q - 1) + 1
        end_month = start_month + 2
        end_day = calendar.monthrange(year, end_month)[1]
        return date(year, start_month, 1), date(year, end_month, end_day), f"{year}-Q{q}"
    # month
    year, mon = map(int, period.split("-")[:2])
    end_day = calendar.monthrange(year, mon)[1]
    return date(year, mon, 1), date(year, mon, end_day), f"{year:04d}-{mon:02d}"


def build_report(db: Session, owner_id: int, period: str, period_type: str = "month") -> ReportOut:
    start, end, label = _parse_period(period, period_type)
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.owner_id == owner_id,
            Transaction.tx_date >= start,
            Transaction.tx_date <= end,
            Transaction.skipped.is_(False),
        )
        .all()
    )
    income = Decimal("0")
    spending = Decimal("0")
    by_cat: dict[int | None, Decimal] = defaultdict(lambda: Decimal("0"))
    categoriser_share: dict[str, int] = defaultdict(int)
    for tx in txs:
        categoriser_share[tx.categoriser.value] += 1
        if tx.is_transfer:
            continue
        if tx.direction == TxDirection.CREDIT:
            income += tx.amount
        else:
            spending += tx.amount
            by_cat[tx.category_id] += tx.amount

    categories = {c.id: c.name for c in db.query(Category).filter(Category.owner_id == owner_id).all()}
    by_category = [
        {"category_id": cid, "category": categories.get(cid, "UNCATEGORISED"), "amount": float(amount)}
        for cid, amount in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
    ]
    share = [
        {"categoriser": name, "count": count}
        for name, count in sorted(categoriser_share.items(), key=lambda kv: kv[1], reverse=True)
    ]

    # Simple category trends: last 3 months ending at period end
    trends = []
    y, m = end.year, end.month
    for _ in range(3):
        m_start = date(y, m, 1)
        m_end = date(y, m, calendar.monthrange(y, m)[1])
        month_spend = Decimal("0")
        month_income = Decimal("0")
        for tx in (
            db.query(Transaction)
            .filter(
                Transaction.owner_id == owner_id,
                Transaction.tx_date >= m_start,
                Transaction.tx_date <= m_end,
                Transaction.skipped.is_(False),
                Transaction.is_transfer.is_(False),
            )
            .all()
        ):
            if tx.direction == TxDirection.DEBIT:
                month_spend += tx.amount
            else:
                month_income += tx.amount
        trends.append(
            {
                "month": f"{y:04d}-{m:02d}",
                "spending": float(month_spend),
                "income": float(month_income),
            }
        )
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    trends.reverse()

    return ReportOut(
        period=label,
        period_type=period_type,
        income=income,
        spending=spending,
        savings=income - spending,
        by_category=by_category,
        categoriser_share=share,
        recurring=detect_recurring(db, owner_id),
        trends=trends,
    )
