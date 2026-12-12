"""Central AI Chatbot routes."""

import json
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.ai.conversation_memory import (
    delete_conversation,
    get_conversation_messages,
    list_conversations,
)
from backend.ai.orchestrator import resolve_pending_confirmation, run_chat_turn
from backend.config import get_settings
from backend.database import get_db
from backend.models.user import User
from backend.schemas.chat import (
    ChatConfirmRequest,
    ChatRequest,
    ChatResponse,
    ConversationOut,
    MessageOut,
)
from backend.utils.rate_limit import limiter
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/chat", tags=["AI Assistant"])
settings = get_settings()


@router.post("", response_model=ChatResponse)
@limiter.limit(settings.RATE_LIMIT_CHAT)
def chat(
    request: Request,
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Send a message to the central AI LifeOS assistant."""
    return run_chat_turn(db, current_user, payload)


@router.post("/stream")
@limiter.limit(settings.RATE_LIMIT_CHAT)
def chat_stream(
    request: Request,
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream AI response as Server-Sent Events (SSE) after running tool orchestration."""
    result = run_chat_turn(db, current_user, payload)

    def event_generator():
        meta_event = {
            "type": "meta",
            "conversation_id": result.conversation_id,
            "conversation_title": result.conversation_title,
            "intent": result.intent,
            "tool_executions": [t.model_dump() for t in result.tool_executions],
            "pending_confirmations": [p.model_dump(mode="json") for p in result.pending_confirmations],
            "references": result.references,
        }
        yield f"data: {json.dumps(meta_event)}\n\n"

        # Stream reply tokens cleanly in word chunks for responsive UI rendering
        words = result.reply.split(" ")
        chunk_size = 6
        for i in range(0, len(words), chunk_size):
            piece = " ".join(words[i : i + chunk_size])
            if i + chunk_size < len(words):
                piece += " "
            yield f"data: {json.dumps({'type': 'delta', 'text': piece})}\n\n"

        yield f"data: {json.dumps({'type': 'done', 'message_id': result.message_id})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/confirm", response_model=ChatResponse)
def confirm_action(
    payload: ChatConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Approve or reject a pending destructive AI tool call."""
    return resolve_pending_confirmation(db, current_user, payload.confirmation_id, payload.approved)


@router.get("/conversations", response_model=List[ConversationOut])
def get_conversations(
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_conversations(db, current_user.id, search=search)


@router.get("/history/{conversation_id}", response_model=List[MessageOut])
def get_history(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_conversation_messages(db, current_user.id, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_conversation(db, current_user.id, conversation_id)
