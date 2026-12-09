from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.interfaces import INotificationService
from app.models import Notification, NotificationType


class UiNotificationService(INotificationService):
    def __init__(self, db: Session) -> None:
        self.db = db

    def notify(self, owner_id: int, ntype: str, title: str, message: str) -> None:
        self.db.add(
            Notification(
                owner_id=owner_id,
                type=NotificationType(ntype),
                title=title,
                message=message,
            )
        )


def list_notifications(db: Session, owner_id: int, unread_only: bool = False) -> list[Notification]:
    q = db.query(Notification).filter(Notification.owner_id == owner_id)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    return q.order_by(Notification.created_at.desc()).limit(50).all()


def mark_read(db: Session, owner_id: int, notification_id: int | None = None) -> int:
    q = db.query(Notification).filter(Notification.owner_id == owner_id, Notification.is_read.is_(False))
    if notification_id is not None:
        q = q.filter(Notification.id == notification_id)
    count = 0
    for item in q.all():
        item.is_read = True
        count += 1
    return count
