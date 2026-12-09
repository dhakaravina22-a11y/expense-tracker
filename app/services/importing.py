from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import BankAccount, CategoriserName, ImportBatch, Transaction, TxDirection
from app.parsers import build_parser_registry
from app.parsers.base import guess_merchant
from app.services.audit import write_audit
from app.services.categorisation import build_chain
from app.services.notifications import UiNotificationService
from app.services.recurring import recurring_hints_for_owner
from app.services.transfers import detect_own_account_transfers


def file_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def transaction_hash(account_id: int, tx_date, description: str, amount, direction: str) -> str:
    raw = f"{account_id}|{tx_date.isoformat()}|{description.strip().upper()}|{amount}|{direction}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def import_statement(
    db: Session,
    account: BankAccount,
    owner_id: int,
    path: Path,
    original_filename: str,
) -> ImportBatch:
    notifier = UiNotificationService(db)
    fingerprint = file_fingerprint(path)
    existing = (
        db.query(ImportBatch)
        .filter(
            ImportBatch.account_id == account.id,
            ImportBatch.file_fingerprint == fingerprint,
            ImportBatch.status == "SUCCESS",
        )
        .first()
    )
    if existing:
        batch = ImportBatch(
            account_id=account.id,
            owner_id=owner_id,
            filename=original_filename,
            file_fingerprint=fingerprint,
            status="SUCCESS",
            message="Duplicate file fingerprint; no new rows imported",
            imported_count=0,
            skipped_count=existing.imported_count,
        )
        db.add(batch)
        db.flush()
        write_audit(db, owner_id, "IMPORT_SKIPPED_DUP_FILE", "import", str(batch.id), original_filename)
        return batch

    registry = build_parser_registry()
    try:
        parser = registry.get(account.statement_format.value)
        rows = parser.parse(path, password=account.pdf_password)
    except Exception as exc:  # noqa: BLE001
        batch = ImportBatch(
            account_id=account.id,
            owner_id=owner_id,
            filename=original_filename,
            file_fingerprint=fingerprint,
            status="FAILED",
            message=str(exc),
            imported_count=0,
            skipped_count=0,
        )
        db.add(batch)
        db.flush()
        notifier.notify(owner_id, "IMPORT_FAILURE", "Import failed", str(exc))
        write_audit(db, owner_id, "IMPORT_FAILED", "import", str(batch.id), str(exc))
        return batch

    chain = build_chain(db, owner_id, recurring_hints_for_owner(db, owner_id))
    imported = 0
    skipped = 0
    new_ids: list[int] = []
    batch = ImportBatch(
        account_id=account.id,
        owner_id=owner_id,
        filename=original_filename,
        file_fingerprint=fingerprint,
        status="SUCCESS",
        imported_count=0,
        skipped_count=0,
    )
    db.add(batch)
    db.flush()

    for row in rows:
        direction = TxDirection(row.direction)
        tx_hash = transaction_hash(account.id, row.tx_date, row.description, row.amount, direction.value)
        exists = (
            db.query(Transaction.id)
            .filter(Transaction.account_id == account.id, Transaction.tx_hash == tx_hash)
            .first()
        )
        if exists:
            skipped += 1
            continue
        decision = chain.categorise(row.description, row.merchant, row.amount)
        tx = Transaction(
            account_id=account.id,
            owner_id=owner_id,
            import_batch_id=batch.id,
            tx_date=row.tx_date,
            description=row.description,
            merchant=row.merchant or guess_merchant(row.description),
            amount=row.amount,
            direction=direction,
            balance_after=row.balance_after,
            tx_hash=tx_hash,
            category_id=decision.category_id,
            categoriser=CategoriserName(decision.categoriser),
            confidence=decision.confidence,
            reason=decision.reason,
            needs_review=decision.needs_review or decision.category_id is None,
        )
        db.add(tx)
        db.flush()
        new_ids.append(tx.id)
        imported += 1

    detect_own_account_transfers(db, owner_id, new_ids)
    batch.imported_count = imported
    batch.skipped_count = skipped
    batch.message = f"Imported {imported}, skipped {skipped}"
    notifier.notify(
        owner_id,
        "IMPORT_SUCCESS",
        "Import complete",
        f"{original_filename}: {imported} new, {skipped} duplicates",
    )
    write_audit(
        db,
        owner_id,
        "IMPORT_SUCCESS",
        "import",
        str(batch.id),
        batch.message,
    )
    return batch
