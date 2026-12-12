"""Conversation session and message history management."""

from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.models.conversation import Conversation, Message
from backend.services.audit_service import record_audit_log


def create_conversation(db: Session, user_id: int, title: str = "New Conversation") -> Conversation:
    """Create a new chat session for user_id."""
    conv = Conversation(user_id=user_id, title=title[:255])
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def list_conversations(db: Session, user_id: int, search: Optional[str] = None) -> List[Conversation]:
    """List user's chat sessions ordered by most recently updated."""
    stmt = select(Conversation).where(Conversation.user_id == user_id)
    if search:
        pattern = f"%{search.strip()}%"
        # Match conversation title OR any message content in that conversation
        matching_conv_ids = select(Message.conversation_id).where(
            Message.user_id == user_id, Message.content.ilike(pattern)
        )
        stmt = stmt.where(or_(Conversation.title.ilike(pattern), Conversation.id.in_(matching_conv_ids)))
    stmt = stmt.order_by(Conversation.updated_at.desc())
    return list(db.scalars(stmt).all())


def get_conversation_or_404(db: Session, user_id: int, conversation_id: int) -> Conversation:
    """Fetch a conversation ensuring ownership by user_id."""
    conv = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conv


def get_conversation_messages(
    db: Session, user_id: int, conversation_id: int, limit: int = 100
) -> List[Message]:
    """Return the most recent messages for a user's conversation in chronological order."""
    get_conversation_or_404(db, user_id, conversation_id)
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.user_id == user_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    )
    rows = list(db.scalars(stmt).all())
    rows.reverse()
    return rows


def append_message(
    db: Session,
    *,
    user_id: int,
    conversation_id: int,
    role: str,
    content: str,
    tool_calls: Optional[list | dict] = None,
) -> Message:
    """Append a message to a user's conversation and touch updated_at."""
    conv = get_conversation_or_404(db, user_id, conversation_id)
    msg = Message(
        conversation_id=conversation_id,
        user_id=user_id,
        role=role,
        content=content,
        tool_calls=tool_calls,
    )
    db.add(msg)
    # Touch conversation timestamp
    from backend.models.user import utc_now

    conv.updated_at = utc_now()
    db.add(conv)
    db.commit()
    db.refresh(msg)
    return msg


def delete_conversation(db: Session, user_id: int, conversation_id: int) -> None:
    """Delete a conversation and all its messages."""
    conv = get_conversation_or_404(db, user_id, conversation_id)
    title = conv.title
    db.delete(conv)
    db.commit()

    record_audit_log(
        db,
        user_id=user_id,
        action="chat.delete_conversation",
        resource_type="conversation",
        resource_id=conversation_id,
        details={"title": title},
    )


def search_past_messages(db: Session, user_id: int, query: str, limit: int = 10) -> List[dict]:
    """Search across the user's past conversation messages."""
    pattern = f"%{query.strip()}%"
    stmt = (
        select(Message, Conversation.title)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.user_id == user_id, Message.content.ilike(pattern))
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    return [
        {
            "conversation_id": msg.conversation_id,
            "conversation_title": title,
            "role": msg.role,
            "content": msg.content[:500],
            "created_at": msg.created_at.isoformat(),
        }
        for msg, title in rows
    ]
