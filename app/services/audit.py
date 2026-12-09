from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditLog


def write_audit(
    db: Session,
    owner_id: int,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    detail: str | None = None,
) -> None:
    db.add(
        AuditLog(
            owner_id=owner_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail,
        )
    )
