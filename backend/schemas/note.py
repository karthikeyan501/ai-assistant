"""Notes Pydantic schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1, max_length=50000)
    category: str = Field(default="general", min_length=1, max_length=100)
    tags: List[str] = Field(default_factory=list)
    is_pinned: bool = False
    source: str = Field(default="manual", max_length=50)


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content: Optional[str] = Field(default=None, min_length=1, max_length=50000)
    category: Optional[str] = Field(default=None, min_length=1, max_length=100)
    tags: Optional[List[str]] = None
    is_pinned: Optional[bool] = None
    summary: Optional[str] = None


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    content: str
    category: str
    tags: List[str] = Field(default_factory=list)
    is_pinned: bool
    summary: Optional[str] = None
    source: str
    created_at: datetime
    updated_at: datetime


class NoteSummaryResponse(BaseModel):
    note_id: int
    summary: str
