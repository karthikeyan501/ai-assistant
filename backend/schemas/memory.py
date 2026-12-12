"""Personal AI Memory Pydantic schemas."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


MemoryCategory = Literal["preference", "fact", "goal", "context", "workflow", "general"]


class MemoryCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)
    category: MemoryCategory = "preference"
    importance: int = Field(default=5, ge=1, le=10)
    source: str = Field(default="user", max_length=50)


class MemoryUpdate(BaseModel):
    content: Optional[str] = Field(default=None, min_length=1, max_length=4000)
    category: Optional[MemoryCategory] = None
    importance: Optional[int] = Field(default=None, ge=1, le=10)
    is_active: Optional[bool] = None


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    content: str
    category: str
    importance: int
    source: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
