"""Backend event-driven notifications & unread counts service."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.models import Driver, Notification, User


def emit_notification(
    db: Session,
    *,
    target_role: str,
    category: str,
    title: str,
    message: str,
    severity: str = "info",
    driver_id: Optional[int] = None,
    route_id: Optional[int] = None,
    deduplicate_unread: bool = False,
) -> Optional[Notification]:
    """Create a real backend-event notification, optionally deduplicating identical unread alerts."""
    if deduplicate_unread:
        q = db.query(Notification).filter(
            Notification.target_role == target_role,
            Notification.category == category,
            Notification.title == title,
            Notification.is_read == False,
        )
        if driver_id is not None:
            q = q.filter(Notification.driver_id == driver_id)
        existing = q.first()
        if existing:
            return None

    notif = Notification(
        target_role=target_role,
        driver_id=driver_id,
        category=category,
        route_id=route_id,
        title=title,
        message=message,
        severity=severity,
        is_read=False,
    )
    db.add(notif)
    return notif


def _scope_query(db: Session, user: User):
    if user.role in ("admin", "dispatcher"):
        return db.query(Notification).filter(Notification.target_role.in_(["admin", "dispatcher"]))
    if user.role == "driver":
        driver = db.query(Driver).filter(Driver.user_id == user.id).first()
        if driver:
            return db.query(Notification).filter(
                Notification.target_role == "driver",
                (Notification.driver_id == driver.id) | (Notification.driver_id.is_(None)),
            )
        return db.query(Notification).filter(
            Notification.target_role == "driver",
            Notification.driver_id.is_(None),
        )
    # Passenger / viewer
    return db.query(Notification).filter(Notification.target_role == "passenger")


def serialize_notification(n: Notification) -> Dict[str, Any]:
    return {
        "id": n.id,
        "target_role": n.target_role,
        "driver_id": n.driver_id,
        "category": n.category,
        "route_id": n.route_id,
        "title": n.title,
        "message": n.message,
        "severity": n.severity,
        "is_read": n.is_read,
        "created_at": n.created_at.isoformat(),
    }


def list_role_notifications(db: Session, user: User, limit: int = 50) -> Dict[str, Any]:
    base_q = _scope_query(db, user)
    unread_count = base_q.filter(Notification.is_read == False).count()
    items = base_q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit).all()

    by_category: Dict[str, int] = {}
    for item in items:
        if not item.is_read:
            by_category[item.category] = by_category.get(item.category, 0) + 1

    return {
        "items": [serialize_notification(n) for n in items],
        "unread_count": unread_count,
        "total_count": base_q.count(),
        "by_category": by_category,
    }


def mark_role_notification_read(db: Session, user: User, notif_id: int) -> Optional[int]:
    notif = _scope_query(db, user).filter(Notification.id == notif_id).first()
    if not notif:
        return None
    notif.is_read = True
    db.commit()
    return _scope_query(db, user).filter(Notification.is_read == False).count()


def mark_all_role_notifications_read(db: Session, user: User) -> int:
    unread_rows = _scope_query(db, user).filter(Notification.is_read == False).all()
    count = len(unread_rows)
    for n in unread_rows:
        n.is_read = True
    db.commit()
    return count
