"""Document intelligence Pydantic schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    page_count: int
    chunk_count: int
    summary: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime


class DocumentChunkRef(BaseModel):
    document_id: int
    document_name: str
    chunk_index: int
    page_number: Optional[int] = None
    score: Optional[float] = None
    excerpt: str


class DocumentAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=12)


class DocumentAskResponse(BaseModel):
    document_id: int
    question: str
    answer: str
    supported_by_document: bool
    references: List[DocumentChunkRef] = Field(default_factory=list)
