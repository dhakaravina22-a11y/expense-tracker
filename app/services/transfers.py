from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Transaction, TxDirection


def detect_own_account_transfers(db: Session, owner_id: int, new_tx_ids: list[int] | None = None) -> int:
    """Mark matching opposite-direction amounts across own accounts as transfers."""
    settings = get_settings()
    window = timedelta(days=settings.transfer_window_days)
    q = db.query(Transaction).filter(
        Transaction.owner_id == owner_id,
        Transaction.is_transfer.is_(False),
        Transaction.skipped.is_(False),
    )
    txs = q.order_by(Transaction.tx_date.asc(), Transaction.id.asc()).all()
    if new_tx_ids:
        focus = set(new_tx_ids)
    else:
        focus = {t.id for t in txs}

    unpaired = [t for t in txs if t.id in focus or not t.is_transfer]
    marked = 0
    used: set[int] = set()
    for tx in unpaired:
        if tx.id in used or tx.is_transfer:
            continue
        for other in unpaired:
            if other.id == tx.id or other.id in used or other.is_transfer:
                continue
            if other.account_id == tx.account_id:
                continue
            if other.direction == tx.direction:
                continue
            if other.amount != tx.amount:
                continue
            if abs((other.tx_date - tx.tx_date).days) > window.days:
                continue
            tx.is_transfer = True
            other.is_transfer = True
            tx.transfer_pair_id = other.id
            other.transfer_pair_id = tx.id
            used.add(tx.id)
            used.add(other.id)
            marked += 2
            break
    return marked
