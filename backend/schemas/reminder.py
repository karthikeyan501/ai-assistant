"""Smart Reminder Pydantic schemas."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


ReminderStatus = Literal["scheduled", "triggered", "dismissed", "cancelled"]


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    message: Optional[str] = Field(default=None, max_length=2000)
    remind_at: datetime
    related_type: Optional[Literal["task", "event", "custom"]] = "custom"
    related_id: Optional[int] = None


class ReminderUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    message: Optional[str] = Field(default=None, max_length=2000)
    remind_at: Optional[datetime] = None
    status: Optional[ReminderStatus] = None


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    message: Optional[str] = None
    remind_at: datetime
    status: str
    related_type: Optional[str] = None
    related_id: Optional[int] = None
    job_id: Optional[str] = None
    triggered_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
