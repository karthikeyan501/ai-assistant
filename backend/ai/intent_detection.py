"""Intent detection helper for classifying user requests and tool usage."""

from typing import List

INTENT_KEYWORDS = {
    "tasks": ("task", "todo", "to-do", "deadline", "pending", "complete", "priority"),
    "calendar": ("calendar", "event", "meeting", "schedule", "appointment", "conflict"),
    "notes": ("note", "notes", "memo", "write down", "summarize note", "pin"),
    "documents": ("pdf", "document", "file", "upload", "summarize", "doc", "rag"),
    "memory": ("remember", "memory", "memories", "prefer", "preference", "forget"),
    "reminders": ("remind", "reminder", "alarm", "notify", "notification"),
    "analytics": ("analytics", "report", "productivity", "stats", "statistics", "trend"),
    "conversation_search": ("previous conversation", "past chat", "earlier we talked", "chat history"),
}


def detect_intent(message: str, executed_tools: List[str] | None = None) -> str:
    """Infer primary intent from executed tools or message keywords."""
    if executed_tools:
        first_tool = executed_tools[0]
        if "task" in first_tool:
            return "tasks"
        if "event" in first_tool:
            return "calendar"
        if "note" in first_tool:
            return "notes"
        if "document" in first_tool:
            return "documents"
        if "memory" in first_tool:
            return "memory"
        if "reminder" in first_tool:
            return "reminders"
        if "analytics" in first_tool:
            return "analytics"
        if "conversation" in first_tool:
            return "conversation_search"

    lower = message.lower()
    for intent, keywords in INTENT_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return intent
    return "general_chat"
