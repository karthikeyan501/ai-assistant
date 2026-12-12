"""Central AI Orchestrator coordinating Gemini, memory, RAG, tools, and confirmations."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.ai.conversation_memory import (
    append_message,
    create_conversation,
    get_conversation_messages,
    get_conversation_or_404,
)
from backend.ai.gemini_client import GeminiClient, GeminiServiceError
from backend.ai.intent_detection import detect_intent
from backend.ai.prompts import build_system_prompt
from backend.ai.tool_registry import (
    DESTRUCTIVE_TOOLS,
    describe_destructive_action,
    execute_tool,
    get_function_declarations,
)
from backend.models.pending_confirmation import PendingConfirmation
from backend.models.user import User
from backend.schemas.chat import (
    ChatRequest,
    ChatResponse,
    PendingConfirmationOut,
    ToolExecutionLog,
)
from backend.services.audit_service import record_audit_log
from backend.services.memory_service import retrieve_relevant_memories


def _build_gemini_history(messages) -> List[types.Content]:
    """Convert stored conversation messages into valid alternating user/model Gemini Content history."""
    contents: List[types.Content] = []
    for msg in messages:
        text = (msg.content or "").strip()
        if not text:
            continue
        if msg.role == "assistant" and text.startswith("AI service unavailable:"):
            continue
        role = "model" if msg.role == "assistant" else "user"
        # Ensure history starts with a user turn
        if not contents and role == "model":
            continue
        # Merge consecutive turns of the same role so turns strictly alternate
        if contents and contents[-1].role == role:
            contents[-1].parts.append(types.Part.from_text(text=text))
        else:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

    # Gemini rejects requests ending with a model turn
    while contents and contents[-1].role != "user":
        contents.pop()
    return contents


def _create_pending_confirmation(
    db: Session,
    *,
    user_id: int,
    conversation_id: int,
    tool_name: str,
    arguments: Dict[str, Any],
    summary: str,
) -> PendingConfirmation:
    conf = PendingConfirmation(
        id=str(uuid.uuid4()),
        user_id=user_id,
        conversation_id=conversation_id,
        tool_name=tool_name,
        arguments=arguments,
        summary=summary,
        status="pending",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db.add(conf)
    db.commit()
    db.refresh(conf)
    return conf


def run_chat_turn(
    db: Session,
    user: User,
    request: ChatRequest,
    gemini_client: Optional[GeminiClient] = None,
) -> ChatResponse:
    """Process one user chat message through the AI orchestration pipeline."""
    client = gemini_client or GeminiClient()

    if request.conversation_id is not None:
        conv = get_conversation_or_404(db, user.id, request.conversation_id)
    else:
        initial_title = request.message.strip().splitlines()[0][:60] or "New Conversation"
        conv = create_conversation(db, user.id, title=initial_title)

    # Record user message
    append_message(
        db,
        user_id=user.id,
        conversation_id=conv.id,
        role="user",
        content=request.message.strip(),
    )

    # Load recent conversation context & relevant personal memories
    history_msgs = get_conversation_messages(db, user.id, conv.id, limit=20)
    memories = retrieve_relevant_memories(db, user.id, query=request.message, limit=8)
    system_instruction = build_system_prompt(user, memories)
    declarations = get_function_declarations()
    contents = _build_gemini_history(history_msgs)

    tool_logs: List[ToolExecutionLog] = []
    pending_confs: List[PendingConfirmationOut] = []
    references: List[Dict[str, Any]] = []
    executed_tool_names: List[str] = []
    final_reply = ""

    max_hops = 6
    for _ in range(max_hops):
        try:
            response = client.generate_with_tools(
                contents,
                system_instruction=system_instruction,
                function_declarations=declarations,
            )
        except GeminiServiceError as exc:
            error_text = f"AI service unavailable: {exc}"
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=error_text,
            ) from exc

        function_calls = getattr(response, "function_calls", None) or []
        if not function_calls:
            final_reply = (getattr(response, "text", None) or "").strip()
            break

        # Append model's original Content (preserving thought_signature for Gemini 3.x)
        candidates = getattr(response, "candidates", None) or []
        model_content = candidates[0].content if candidates and getattr(candidates[0], "content", None) else None
        model_parts = []
        response_parts = []
        for fc in function_calls:
            fn_name = fc.name
            fn_args = dict(fc.args) if fc.args else {}
            executed_tool_names.append(fn_name)
            if model_content is None:
                model_parts.append(types.Part.from_function_call(name=fn_name, args=fn_args))

            if fn_name in DESTRUCTIVE_TOOLS:
                try:
                    summary = describe_destructive_action(db, user.id, fn_name, fn_args)
                    conf = _create_pending_confirmation(
                        db,
                        user_id=user.id,
                        conversation_id=conv.id,
                        tool_name=fn_name,
                        arguments=fn_args,
                        summary=summary,
                    )
                    tool_result = {
                        "ok": False,
                        "status": "confirmation_required",
                        "confirmation_id": conf.id,
                        "summary": summary,
                    }
                    pending_confs.append(
                        PendingConfirmationOut(
                            confirmation_id=conf.id,
                            tool_name=fn_name,
                            summary=summary,
                            arguments=fn_args,
                            expires_at=conf.expires_at,
                        )
                    )
                    tool_logs.append(
                        ToolExecutionLog(
                            tool_name=fn_name,
                            arguments=fn_args,
                            status="confirmation_required",
                            result_summary=summary,
                        )
                    )
                except Exception as exc:
                    tool_result = {"ok": False, "error": str(exc)}
                    tool_logs.append(
                        ToolExecutionLog(
                            tool_name=fn_name,
                            arguments=fn_args,
                            status="error",
                            result_summary=str(exc),
                        )
                    )
            else:
                tool_result = execute_tool(
                    db=db,
                    user_id=user.id,
                    tool_name=fn_name,
                    args=fn_args,
                    gemini_client=client,
                )
                if fn_name == "search_documents" and tool_result.get("ok"):
                    references.extend(tool_result.get("references") or [])

                tool_logs.append(
                    ToolExecutionLog(
                        tool_name=fn_name,
                        arguments=fn_args,
                        status="success" if tool_result.get("ok") else "error",
                        result_summary=json.dumps(tool_result)[:240],
                    )
                )

            response_parts.append(
                types.Part.from_function_response(name=fn_name, response={"result": tool_result})
            )

        contents.append(model_content if model_content is not None else types.Content(role="model", parts=model_parts))
        contents.append(types.Content(role="user", parts=response_parts))

    if not final_reply:
        final_reply = "I processed your request using the connected tools."

    intent = detect_intent(request.message, executed_tool_names)
    saved_tool_meta = {
        "intent": intent,
        "tools": [t.model_dump() for t in tool_logs],
        "pending_confirmations": [p.model_dump(mode="json") for p in pending_confs],
        "references": references,
    }
    assistant_msg = append_message(
        db,
        user_id=user.id,
        conversation_id=conv.id,
        role="assistant",
        content=final_reply,
        tool_calls=saved_tool_meta,
    )

    record_audit_log(
        db,
        user_id=user.id,
        action="ai.chat_turn",
        resource_type="conversation",
        resource_id=conv.id,
        details={"intent": intent, "tools_invoked": executed_tool_names},
    )

    return ChatResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        reply=final_reply,
        intent=intent,
        tool_executions=tool_logs,
        pending_confirmations=pending_confs,
        references=references,
        message_id=assistant_msg.id,
    )


def resolve_pending_confirmation(
    db: Session,
    user: User,
    confirmation_id: str,
    approved: bool,
) -> ChatResponse:
    """Approve or reject a pending destructive AI tool action."""
    conf = db.scalar(
        select(PendingConfirmation).where(
            PendingConfirmation.id == confirmation_id,
            PendingConfirmation.user_id == user.id,
        )
    )
    if not conf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending confirmation not found")
    if conf.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Confirmation has already been {conf.status}",
        )

    expires_at = conf.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        conf.status = "expired"
        db.add(conf)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Confirmation request expired")

    conv = get_conversation_or_404(db, user.id, conf.conversation_id)
    tool_logs: List[ToolExecutionLog] = []

    if approved:
        result = execute_tool(
            db=db,
            user_id=user.id,
            tool_name=conf.tool_name,
            args=conf.arguments,
        )
        conf.status = "approved"
        if result.get("ok"):
            reply = f"Confirmed and completed: **{conf.summary}**."
            status_str = "success"
        else:
            reply = f"Confirmed, but action failed: {result.get('error')}"
            status_str = "error"
        tool_logs.append(
            ToolExecutionLog(
                tool_name=conf.tool_name,
                arguments=conf.arguments,
                status=status_str,
                result_summary=json.dumps(result)[:240],
            )
        )
    else:
        conf.status = "rejected"
        reply = f"Cancelled: **{conf.summary}**. No changes were made."
        tool_logs.append(
            ToolExecutionLog(
                tool_name=conf.tool_name,
                arguments=conf.arguments,
                status="cancelled",
                result_summary="Cancelled by user",
            )
        )

    db.add(conf)
    db.commit()

    msg = append_message(
        db,
        user_id=user.id,
        conversation_id=conv.id,
        role="assistant",
        content=reply,
        tool_calls={"confirmation_id": conf.id, "tools": [t.model_dump() for t in tool_logs]},
    )

    record_audit_log(
        db,
        user_id=user.id,
        action="ai.confirmation_resolved",
        resource_type="pending_confirmation",
        resource_id=conf.id,
        details={"approved": approved, "tool_name": conf.tool_name},
    )

    return ChatResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        reply=reply,
        intent=detect_intent(reply, [conf.tool_name]),
        tool_executions=tool_logs,
        pending_confirmations=[],
        references=[],
        message_id=msg.id,
    )
