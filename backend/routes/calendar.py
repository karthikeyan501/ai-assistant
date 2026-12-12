"""Calendar events routes."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.event import EventCreate, EventOut, EventUpdate, EventWithConflicts
from backend.services.event_service import create_event, delete_event, list_events, update_event
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/calendar", tags=["Calendar"])


@router.get("/events", response_model=List[EventOut])
def get_events(
    start: Optional[datetime] = Query(default=None),
    end: Optional[datetime] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_events(db, current_user.id, start=start, end=end, category=category, search=search)


@router.post("/events", response_model=EventWithConflicts, status_code=status.HTTP_201_CREATED)
def add_event(
    payload: EventCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event, conflicts = create_event(db, current_user.id, payload)
    return EventWithConflicts(
        event=EventOut.model_validate(event),
        conflicts=[EventOut.model_validate(c) for c in conflicts],
    )


@router.put("/events/{event_id}", response_model=EventWithConflicts)
def edit_event(
    event_id: int,
    payload: EventUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event, conflicts = update_event(db, current_user.id, event_id, payload)
    return EventWithConflicts(
        event=EventOut.model_validate(event),
        conflicts=[EventOut.model_validate(c) for c in conflicts],
    )


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_event(
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_event(db, current_user.id, event_id)
