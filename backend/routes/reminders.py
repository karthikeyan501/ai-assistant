"""Smart Reminders routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.reminder import ReminderCreate, ReminderOut, ReminderUpdate
from backend.services.reminder_service import (
    create_reminder,
    delete_reminder,
    list_reminders,
    update_reminder,
)
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/reminders", tags=["Reminders"])


@router.get("", response_model=List[ReminderOut])
def get_reminders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_reminders(db, current_user.id, status_filter=status_filter)


@router.post("", response_model=ReminderOut, status_code=status.HTTP_201_CREATED)
def add_reminder(
    payload: ReminderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_reminder(db, current_user.id, payload)


@router.put("/{reminder_id}", response_model=ReminderOut)
def edit_reminder(
    reminder_id: int,
    payload: ReminderUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_reminder(db, current_user.id, reminder_id, payload)


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_reminder(
    reminder_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_reminder(db, current_user.id, reminder_id)
