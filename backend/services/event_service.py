"""Calendar event management service with conflict detection and user isolation."""

from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from backend.models.event import Event
from backend.schemas.event import EventCreate, EventUpdate
from backend.services.audit_service import record_audit_log


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def list_events(
    db: Session,
    user_id: int,
    *,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Event]:
    """List calendar events belonging to the authenticated user."""
    stmt = select(Event).where(Event.user_id == user_id)
    if start is not None:
        stmt = stmt.where(Event.end_time >= _ensure_aware(start))
    if end is not None:
        stmt = stmt.where(Event.start_time <= _ensure_aware(end))
    if category:
        stmt = stmt.where(Event.category == category)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(Event.title.ilike(pattern), Event.description.ilike(pattern), Event.location.ilike(pattern))
        )

    stmt = stmt.order_by(Event.start_time.asc())
    return list(db.scalars(stmt).all())


def get_event_or_404(db: Session, user_id: int, event_id: int) -> Event:
    """Fetch an event ensuring ownership by user_id."""
    event = db.scalar(select(Event).where(Event.id == event_id, Event.user_id == user_id))
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return event


def find_conflicts(
    db: Session,
    user_id: int,
    start_time: datetime,
    end_time: datetime,
    exclude_event_id: Optional[int] = None,
) -> List[Event]:
    """Return existing events that overlap the proposed [start_time, end_time] window."""
    s = _ensure_aware(start_time)
    e = _ensure_aware(end_time)
    stmt = select(Event).where(
        and_(
            Event.user_id == user_id,
            Event.start_time < e,
            Event.end_time > s,
        )
    )
    if exclude_event_id is not None:
        stmt = stmt.where(Event.id != exclude_event_id)
    return list(db.scalars(stmt.order_by(Event.start_time.asc())).all())


def create_event(
    db: Session, user_id: int, data: EventCreate, source: str = "api"
) -> Tuple[Event, List[Event]]:
    """Create a calendar event and return (event, overlapping_conflicts)."""
    start_aware = _ensure_aware(data.start_time)
    end_aware = _ensure_aware(data.end_time)
    conflicts = find_conflicts(db, user_id, start_aware, end_aware)

    event = Event(
        user_id=user_id,
        title=data.title.strip(),
        description=data.description,
        location=data.location,
        start_time=start_aware,
        end_time=end_aware,
        all_day=data.all_day,
        category=data.category.strip(),
        reminder_minutes=data.reminder_minutes,
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    record_audit_log(
        db,
        user_id=user_id,
        action=f"event.create.{source}",
        resource_type="event",
        resource_id=event.id,
        details={"title": event.title, "conflict_count": len(conflicts)},
    )
    return event, conflicts


def update_event(
    db: Session, user_id: int, event_id: int, data: EventUpdate, source: str = "api"
) -> Tuple[Event, List[Event]]:
    """Update a user's calendar event and return (event, overlapping_conflicts)."""
    event = get_event_or_404(db, user_id, event_id)
    updates = data.model_dump(exclude_unset=True)

    new_start = _ensure_aware(updates["start_time"]) if "start_time" in updates and updates["start_time"] else _ensure_aware(event.start_time)
    new_end = _ensure_aware(updates["end_time"]) if "end_time" in updates and updates["end_time"] else _ensure_aware(event.end_time)
    if new_end < new_start:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end_time must be after start_time")

    for field in ("title", "description", "location", "all_day", "category", "reminder_minutes"):
        if field in updates:
            val = updates[field]
            if isinstance(val, str) and field in ("title", "category"):
                val = val.strip()
            setattr(event, field, val)

    event.start_time = new_start
    event.end_time = new_end
    conflicts = find_conflicts(db, user_id, new_start, new_end, exclude_event_id=event.id)

    db.add(event)
    db.commit()
    db.refresh(event)

    record_audit_log(
        db,
        user_id=user_id,
        action=f"event.update.{source}",
        resource_type="event",
        resource_id=event.id,
        details={"updated_fields": list(updates.keys())},
    )
    return event, conflicts


def delete_event(db: Session, user_id: int, event_id: int, source: str = "api") -> None:
    """Delete a user's calendar event."""
    event = get_event_or_404(db, user_id, event_id)
    title = event.title
    db.delete(event)
    db.commit()

    record_audit_log(
        db,
        user_id=user_id,
        action=f"event.delete.{source}",
        resource_type="event",
        resource_id=event_id,
        details={"title": title},
    )
