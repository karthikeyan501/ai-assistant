"""AI Chat and Orchestration Pydantic schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)
    conversation_id: Optional[int] = None
    stream: bool = False


class ToolExecutionLog(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    status: str
    result_summary: Optional[str] = None


class PendingConfirmationOut(BaseModel):
    confirmation_id: str
    tool_name: str
    summary: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    expires_at: datetime


class ChatConfirmRequest(BaseModel):
    confirmation_id: str
    approved: bool


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    content: str
    tool_calls: Optional[Any] = None
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    created_at: datetime
    updated_at: datetime


class ChatResponse(BaseModel):
    conversation_id: int
    conversation_title: str
    reply: str
    intent: Optional[str] = None
    tool_executions: List[ToolExecutionLog] = Field(default_factory=list)
    pending_confirmations: List[PendingConfirmationOut] = Field(default_factory=list)
    references: List[Dict[str, Any]] = Field(default_factory=list)
    message_id: int
