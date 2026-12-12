"""Validated AI tool registry bridging Gemini function calls to backend services."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from pydantic import ValidationError
from sqlalchemy.orm import Session

from backend.ai.conversation_memory import search_past_messages
from backend.ai.gemini_client import GeminiClient
from backend.schemas.event import EventCreate, EventUpdate
from backend.schemas.memory import MemoryCreate
from backend.schemas.note import NoteCreate
from backend.schemas.reminder import ReminderCreate
from backend.schemas.task import TaskCreate, TaskUpdate
from backend.services import (
    analytics_service,
    document_service,
    event_service,
    memory_service,
    note_service,
    reminder_service,
    task_service,
)

DESTRUCTIVE_TOOLS = {
    "delete_task",
    "delete_event",
    "delete_note",
}


def get_function_declarations() -> List[Dict[str, Any]]:
    """Return Gemini-compatible function declarations for all AI LifeOS tools."""
    return [
        {
            "name": "create_task",
            "description": "Create a new task for the authenticated user.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING", "description": "Short task title"},
                    "description": {"type": "STRING", "description": "Optional detailed description"},
                    "priority": {
                        "type": "STRING",
                        "enum": ["low", "medium", "high", "urgent"],
                        "description": "Task priority",
                    },
                    "category": {"type": "STRING", "description": "Category such as work, personal, study"},
                    "due_date": {"type": "STRING", "description": "Optional ISO-8601 UTC datetime string"},
                },
                "required": ["title"],
            },
        },
        {
            "name": "update_task",
            "description": "Update an existing task's title, status, priority, category, or due date.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "task_id": {"type": "INTEGER", "description": "ID of the task to update"},
                    "title": {"type": "STRING"},
                    "description": {"type": "STRING"},
                    "status": {"type": "STRING", "enum": ["pending", "in_progress", "completed", "cancelled"]},
                    "priority": {"type": "STRING", "enum": ["low", "medium", "high", "urgent"]},
                    "category": {"type": "STRING"},
                    "due_date": {"type": "STRING", "description": "ISO-8601 UTC datetime string"},
                },
                "required": ["task_id"],
            },
        },
        {
            "name": "delete_task",
            "description": "Delete a task permanently (requires user confirmation).",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "task_id": {"type": "INTEGER", "description": "ID of the task to delete"},
                },
                "required": ["task_id"],
            },
        },
        {
            "name": "list_tasks",
            "description": "List tasks for the user with optional status, priority, category, or search filters.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "status": {"type": "STRING", "enum": ["pending", "in_progress", "completed", "cancelled"]},
                    "priority": {"type": "STRING", "enum": ["low", "medium", "high", "urgent"]},
                    "category": {"type": "STRING"},
                    "search": {"type": "STRING"},
                },
            },
        },
        {
            "name": "create_event",
            "description": "Schedule a calendar event and check for schedule conflicts.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "start_time": {"type": "STRING", "description": "ISO-8601 UTC start datetime"},
                    "end_time": {"type": "STRING", "description": "ISO-8601 UTC end datetime"},
                    "description": {"type": "STRING"},
                    "location": {"type": "STRING"},
                    "category": {"type": "STRING"},
                    "all_day": {"type": "BOOLEAN"},
                },
                "required": ["title", "start_time", "end_time"],
            },
        },
        {
            "name": "list_events",
            "description": "List calendar events within an optional date window or search term.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "start": {"type": "STRING", "description": "ISO-8601 UTC start filter"},
                    "end": {"type": "STRING", "description": "ISO-8601 UTC end filter"},
                    "search": {"type": "STRING"},
                },
            },
        },
        {
            "name": "update_event",
            "description": "Update an existing calendar event.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "event_id": {"type": "INTEGER"},
                    "title": {"type": "STRING"},
                    "start_time": {"type": "STRING"},
                    "end_time": {"type": "STRING"},
                    "location": {"type": "STRING"},
                    "description": {"type": "STRING"},
                },
                "required": ["event_id"],
            },
        },
        {
            "name": "delete_event",
            "description": "Delete a calendar event permanently (requires user confirmation).",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "event_id": {"type": "INTEGER"},
                },
                "required": ["event_id"],
            },
        },
        {
            "name": "create_note",
            "description": "Create and save a new note for the user.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "content": {"type": "STRING"},
                    "category": {"type": "STRING"},
                    "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "is_pinned": {"type": "BOOLEAN"},
                },
                "required": ["title", "content"],
            },
        },
        {
            "name": "search_notes",
            "description": "Search user's notes semantically and by keyword.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING", "description": "Search query or topic"},
                    "limit": {"type": "INTEGER"},
                },
                "required": ["query"],
            },
        },
        {
            "name": "delete_note",
            "description": "Delete a note permanently (requires user confirmation).",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "note_id": {"type": "INTEGER"},
                },
                "required": ["note_id"],
            },
        },
        {
            "name": "upload_document",
            "description": "Store inline text as a searchable document or list uploaded documents and explain how to upload PDF/TXT files.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "filename": {"type": "STRING", "description": "Optional .txt filename if creating from text"},
                    "content": {"type": "STRING", "description": "Optional text content to index as a document"},
                },
            },
        },
        {
            "name": "search_documents",
            "description": "Search across uploaded PDF/TXT documents using vector semantic retrieval.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING"},
                    "document_id": {"type": "INTEGER", "description": "Optional specific document ID"},
                    "top_k": {"type": "INTEGER"},
                },
                "required": ["query"],
            },
        },
        {
            "name": "summarize_document",
            "description": "Generate a summary of an uploaded document by ID or filename.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "document_id": {"type": "INTEGER", "description": "Document ID"},
                    "filename": {"type": "STRING", "description": "Partial or full filename if ID is unknown"},
                },
            },
        },
        {
            "name": "save_memory",
            "description": "Save a user-approved personal preference, fact, or goal into long-term AI memory.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "content": {"type": "STRING", "description": "Memory content to store"},
                    "category": {
                        "type": "STRING",
                        "enum": ["preference", "fact", "goal", "context", "workflow", "general"],
                    },
                    "importance": {"type": "INTEGER", "description": "1 to 10"},
                },
                "required": ["content"],
            },
        },
        {
            "name": "retrieve_memory",
            "description": "Retrieve saved personal memories matching a query or category.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING"},
                    "limit": {"type": "INTEGER"},
                },
            },
        },
        {
            "name": "create_reminder",
            "description": "Schedule a persistent reminder for a specific date/time.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "message": {"type": "STRING"},
                    "remind_at": {"type": "STRING", "description": "ISO-8601 UTC datetime string"},
                    "related_type": {"type": "STRING", "enum": ["task", "event", "custom"]},
                    "related_id": {"type": "INTEGER"},
                },
                "required": ["title", "remind_at"],
            },
        },
        {
            "name": "list_reminders",
            "description": "List the user's scheduled or triggered reminders.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "status": {"type": "STRING", "enum": ["scheduled", "triggered", "dismissed", "cancelled"]},
                },
            },
        },
        {
            "name": "get_analytics",
            "description": "Retrieve the user's productivity overview and weekly/monthly report.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "days": {"type": "INTEGER", "description": "Number of days to include (7-90)"},
                },
            },
        },
        {
            "name": "search_conversations",
            "description": "Search the user's previous chat conversations for past information.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING"},
                    "limit": {"type": "INTEGER"},
                },
                "required": ["query"],
            },
        },
    ]


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def describe_destructive_action(db: Session, user_id: int, tool_name: str, args: Dict[str, Any]) -> str:
    """Create a clear human-readable confirmation prompt for destructive actions."""
    if tool_name == "delete_task":
        task_id = int(args["task_id"])
        task = task_service.get_task_or_404(db, user_id, task_id)
        return f"Delete task #{task.id}: '{task.title}'"
    if tool_name == "delete_event":
        event_id = int(args["event_id"])
        ev = event_service.get_event_or_404(db, user_id, event_id)
        return f"Delete calendar event #{ev.id}: '{ev.title}' ({ev.start_time.isoformat()})"
    if tool_name == "delete_note":
        note_id = int(args["note_id"])
        note = note_service.get_note_or_404(db, user_id, note_id)
        return f"Delete note #{note.id}: '{note.title}'"
    return f"Execute destructive action '{tool_name}' with arguments {args}"


def execute_tool(
    *,
    db: Session,
    user_id: int,
    tool_name: str,
    args: Dict[str, Any],
    gemini_client: Optional[GeminiClient] = None,
) -> Dict[str, Any]:
    """Validate tool arguments and execute the corresponding backend service function."""
    try:
        if tool_name == "create_task":
            payload = TaskCreate(
                title=str(args["title"]),
                description=args.get("description"),
                priority=args.get("priority", "medium"),
                category=args.get("category", "general"),
                due_date=_parse_iso_dt(args.get("due_date")),
            )
            task = task_service.create_task(db, user_id, payload, source="ai")
            return {
                "ok": True,
                "task": {
                    "id": task.id,
                    "title": task.title,
                    "priority": task.priority,
                    "status": task.status,
                    "category": task.category,
                    "due_date": task.due_date.isoformat() if task.due_date else None,
                },
            }

        if tool_name == "update_task":
            task_id = int(args["task_id"])
            payload = TaskUpdate(
                title=args.get("title"),
                description=args.get("description"),
                status=args.get("status"),
                priority=args.get("priority"),
                category=args.get("category"),
                due_date=_parse_iso_dt(args.get("due_date")) if "due_date" in args else None,
            )
            task = task_service.update_task(db, user_id, task_id, payload, source="ai")
            return {
                "ok": True,
                "task": {
                    "id": task.id,
                    "title": task.title,
                    "status": task.status,
                    "priority": task.priority,
                    "due_date": task.due_date.isoformat() if task.due_date else None,
                },
            }

        if tool_name == "delete_task":
            task_id = int(args["task_id"])
            task_service.delete_task(db, user_id, task_id, source="ai")
            return {"ok": True, "deleted_task_id": task_id}

        if tool_name == "list_tasks":
            tasks = task_service.list_tasks(
                db,
                user_id,
                status_filter=args.get("status"),
                priority=args.get("priority"),
                category=args.get("category"),
                search=args.get("search"),
            )
            return {
                "ok": True,
                "count": len(tasks),
                "tasks": [
                    {
                        "id": t.id,
                        "title": t.title,
                        "status": t.status,
                        "priority": t.priority,
                        "category": t.category,
                        "due_date": t.due_date.isoformat() if t.due_date else None,
                    }
                    for t in tasks[:25]
                ],
            }

        if tool_name == "create_event":
            start = _parse_iso_dt(args["start_time"])
            end = _parse_iso_dt(args["end_time"])
            if start is None or end is None:
                return {"ok": False, "error": "start_time and end_time are required"}
            payload = EventCreate(
                title=str(args["title"]),
                start_time=start,
                end_time=end,
                description=args.get("description"),
                location=args.get("location"),
                category=args.get("category", "general"),
                all_day=bool(args.get("all_day", False)),
            )
            ev, conflicts = event_service.create_event(db, user_id, payload, source="ai")
            return {
                "ok": True,
                "event": {
                    "id": ev.id,
                    "title": ev.title,
                    "start_time": ev.start_time.isoformat(),
                    "end_time": ev.end_time.isoformat(),
                    "location": ev.location,
                },
                "conflicts": [
                    {"id": c.id, "title": c.title, "start_time": c.start_time.isoformat()} for c in conflicts
                ],
            }

        if tool_name == "list_events":
            events = event_service.list_events(
                db,
                user_id,
                start=_parse_iso_dt(args.get("start")),
                end=_parse_iso_dt(args.get("end")),
                search=args.get("search"),
            )
            return {
                "ok": True,
                "count": len(events),
                "events": [
                    {
                        "id": e.id,
                        "title": e.title,
                        "start_time": e.start_time.isoformat(),
                        "end_time": e.end_time.isoformat(),
                        "location": e.location,
                        "category": e.category,
                    }
                    for e in events[:25]
                ],
            }

        if tool_name == "update_event":
            event_id = int(args["event_id"])
            payload = EventUpdate(
                title=args.get("title"),
                start_time=_parse_iso_dt(args.get("start_time")) if "start_time" in args else None,
                end_time=_parse_iso_dt(args.get("end_time")) if "end_time" in args else None,
                location=args.get("location"),
                description=args.get("description"),
            )
            ev, conflicts = event_service.update_event(db, user_id, event_id, payload, source="ai")
            return {
                "ok": True,
                "event": {
                    "id": ev.id,
                    "title": ev.title,
                    "start_time": ev.start_time.isoformat(),
                    "end_time": ev.end_time.isoformat(),
                },
                "conflicts": [{"id": c.id, "title": c.title} for c in conflicts],
            }

        if tool_name == "delete_event":
            event_id = int(args["event_id"])
            event_service.delete_event(db, user_id, event_id, source="ai")
            return {"ok": True, "deleted_event_id": event_id}

        if tool_name == "create_note":
            payload = NoteCreate(
                title=str(args["title"]),
                content=str(args["content"]),
                category=args.get("category", "general"),
                tags=list(args.get("tags") or []),
                is_pinned=bool(args.get("is_pinned", False)),
                source="ai_chat",
            )
            note = note_service.create_note(db, user_id, payload, source="ai")
            return {
                "ok": True,
                "note": {
                    "id": note.id,
                    "title": note.title,
                    "category": note.category,
                    "is_pinned": note.is_pinned,
                },
            }

        if tool_name == "search_notes":
            notes = note_service.semantic_search_notes(
                db, user_id, str(args["query"]), limit=int(args.get("limit", 8))
            )
            return {
                "ok": True,
                "count": len(notes),
                "notes": [
                    {
                        "id": n.id,
                        "title": n.title,
                        "category": n.category,
                        "is_pinned": n.is_pinned,
                        "content_preview": n.content[:400],
                    }
                    for n in notes
                ],
            }

        if tool_name == "delete_note":
            note_id = int(args["note_id"])
            note_service.delete_note(db, user_id, note_id, source="ai")
            return {"ok": True, "deleted_note_id": note_id}

        if tool_name == "upload_document":
            content = args.get("content")
            if content:
                fname = str(args.get("filename") or "ai_note_document.txt")
                if not fname.lower().endswith(".txt"):
                    fname += ".txt"
                doc = document_service.process_and_store_document(
                    db,
                    user_id,
                    original_filename=fname,
                    content=str(content).encode("utf-8"),
                )
                return {
                    "ok": True,
                    "document": {
                        "id": doc.id,
                        "filename": doc.original_filename,
                        "chunk_count": doc.chunk_count,
                    },
                }
            docs = document_service.list_documents(db, user_id)
            return {
                "ok": True,
                "message": "Binary PDF/TXT files should be uploaded via the Documents module (/api/documents/upload).",
                "existing_documents": [
                    {"id": d.id, "filename": d.original_filename, "chunks": d.chunk_count} for d in docs
                ],
            }

        if tool_name == "search_documents":
            doc_id = int(args["document_id"]) if args.get("document_id") is not None else None
            top_k = int(args.get("top_k", 5))
            if doc_id is not None:
                # Validate ownership
                document_service.get_document_or_404(db, user_id, doc_id)
                from backend.rag.retrieval import retrieve_document_chunks

                refs = retrieve_document_chunks(
                    user_id=user_id, query=str(args["query"]), document_id=doc_id, top_k=top_k
                )
            else:
                refs = document_service.search_documents_content(user_id, str(args["query"]), top_k=top_k)

            return {
                "ok": True,
                "count": len(refs),
                "references": [r.model_dump() for r in refs],
            }

        if tool_name == "summarize_document":
            doc_id = args.get("document_id")
            if doc_id is None:
                fname = str(args.get("filename") or "").lower().strip()
                docs = document_service.list_documents(db, user_id)
                if not docs:
                    return {"ok": False, "error": "No uploaded documents found."}
                matched = [d for d in docs if fname in d.original_filename.lower()] if fname else [docs[0]]
                if not matched:
                    return {"ok": False, "error": f"No document matching '{fname}' found."}
                doc_id = matched[0].id

            doc = document_service.summarize_document(db, user_id, int(doc_id), gemini_client=gemini_client)
            return {
                "ok": True,
                "document_id": doc.id,
                "filename": doc.original_filename,
                "summary": doc.summary,
            }

        if tool_name == "save_memory":
            payload = MemoryCreate(
                content=str(args["content"]),
                category=args.get("category", "preference"),
                importance=int(args.get("importance", 6)),
                source="ai_approved",
            )
            mem = memory_service.create_memory(db, user_id, payload, source="ai")
            return {
                "ok": True,
                "memory": {
                    "id": mem.id,
                    "content": mem.content,
                    "category": mem.category,
                    "importance": mem.importance,
                },
            }

        if tool_name == "retrieve_memory":
            mems = memory_service.retrieve_relevant_memories(
                db, user_id, query=args.get("query"), limit=int(args.get("limit", 8))
            )
            return {
                "ok": True,
                "count": len(mems),
                "memories": [
                    {"id": m.id, "content": m.content, "category": m.category, "importance": m.importance}
                    for m in mems
                ],
            }

        if tool_name == "create_reminder":
            remind_dt = _parse_iso_dt(args.get("remind_at"))
            if remind_dt is None:
                remind_dt = datetime.now(timezone.utc) + timedelta(hours=1)
            payload = ReminderCreate(
                title=str(args["title"]),
                message=args.get("message"),
                remind_at=remind_dt,
                related_type=args.get("related_type", "custom"),
                related_id=int(args["related_id"]) if args.get("related_id") is not None else None,
            )
            rem = reminder_service.create_reminder(db, user_id, payload, source="ai")
            return {
                "ok": True,
                "reminder": {
                    "id": rem.id,
                    "title": rem.title,
                    "remind_at": rem.remind_at.isoformat(),
                    "status": rem.status,
                },
            }

        if tool_name == "list_reminders":
            rems = reminder_service.list_reminders(db, user_id, status_filter=args.get("status"))
            return {
                "ok": True,
                "count": len(rems),
                "reminders": [
                    {
                        "id": r.id,
                        "title": r.title,
                        "remind_at": r.remind_at.isoformat(),
                        "status": r.status,
                    }
                    for r in rems[:25]
                ],
            }

        if tool_name == "get_analytics":
            days = int(args.get("days", 14))
            overview = analytics_service.get_overview(db, user_id)
            report = analytics_service.get_productivity_report(db, user_id, days=days)
            return {
                "ok": True,
                "overview": overview.model_dump(),
                "report": report.model_dump(),
            }

        if tool_name == "search_conversations":
            hits = search_past_messages(
                db, user_id, str(args["query"]), limit=int(args.get("limit", 10))
            )
            return {"ok": True, "count": len(hits), "matches": hits}

        return {"ok": False, "error": f"Unknown or unauthorized tool: {tool_name}"}

    except (ValidationError, ValueError, KeyError) as exc:
        return {"ok": False, "error": f"Invalid tool arguments: {exc}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
