"""Productivity analytics service."""

from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.document import Document
from backend.models.event import Event
from backend.models.memory import Memory
from backend.models.note import Note
from backend.models.reminder import Reminder
from backend.models.task import Task
from backend.schemas.analytics import AnalyticsOverview, DailyTrendPoint, ProductivityReport
from backend.services.task_service import get_task_stats, list_tasks


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def get_overview(db: Session, user_id: int) -> AnalyticsOverview:
    """Compute high-level dashboard metrics for the authenticated user."""
    task_stats = get_task_stats(db, user_id)
    now = datetime.now(timezone.utc)

    upcoming_events_count = db.scalar(
        select(func.count(Event.id)).where(Event.user_id == user_id, Event.end_time >= now)
    ) or 0
    total_notes = db.scalar(select(func.count(Note.id)).where(Note.user_id == user_id)) or 0
    total_documents = db.scalar(select(func.count(Document.id)).where(Document.user_id == user_id)) or 0
    scheduled_reminders = db.scalar(
        select(func.count(Reminder.id)).where(Reminder.user_id == user_id, Reminder.status == "scheduled")
    ) or 0
    triggered_reminders = db.scalar(
        select(func.count(Reminder.id)).where(Reminder.user_id == user_id, Reminder.status == "triggered")
    ) or 0
    total_memories = db.scalar(
        select(func.count(Memory.id)).where(Memory.user_id == user_id, Memory.is_active.is_(True))
    ) or 0

    return AnalyticsOverview(
        total_tasks=task_stats.total,
        completed_tasks=task_stats.completed,
        pending_tasks=task_stats.pending,
        in_progress_tasks=task_stats.in_progress,
        overdue_tasks=task_stats.overdue,
        completion_rate=task_stats.completion_rate,
        upcoming_events_count=upcoming_events_count,
        total_notes=total_notes,
        total_documents=total_documents,
        scheduled_reminders_count=scheduled_reminders,
        triggered_reminders_count=triggered_reminders,
        total_memories=total_memories,
    )


def get_productivity_report(db: Session, user_id: int, days: int = 14) -> ProductivityReport:
    """Compute detailed productivity trends and breakdowns over the requested day window."""
    days = max(7, min(days, 90))
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=7)
    month_start = today_start - timedelta(days=30)

    tasks = list_tasks(db, user_id)
    events = list(db.scalars(select(Event).where(Event.user_id == user_id)).all())

    completed_today = 0
    completed_this_week = 0
    completed_this_month = 0
    pending_tasks = 0
    overdue_tasks = 0
    priority_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()

    for t in tasks:
        priority_counter[t.priority] += 1
        category_counter[t.category] += 1
        if t.status in ("pending", "in_progress"):
            pending_tasks += 1
            due = _aware(t.due_date)
            if due and due < now:
                overdue_tasks += 1
        if t.status == "completed" and t.completed_at:
            comp = _aware(t.completed_at)
            if comp >= today_start:
                completed_today += 1
            if comp >= week_start:
                completed_this_week += 1
            if comp >= month_start:
                completed_this_month += 1

    events_this_week = sum(
        1 for ev in events if (_aware(ev.start_time) or now) >= week_start and (_aware(ev.start_time) or now) <= now + timedelta(days=7)
    )

    total = len(tasks)
    completed_total = sum(1 for t in tasks if t.status == "completed")
    completion_rate = round((completed_total / total) * 100, 1) if total > 0 else 0.0

    daily_trends = []
    for offset in range(days - 1, -1, -1):
        day_start = today_start - timedelta(days=offset)
        day_end = day_start + timedelta(days=1)
        day_label = day_start.strftime("%Y-%m-%d")

        comp_count = sum(
            1
            for t in tasks
            if t.completed_at and day_start <= _aware(t.completed_at) < day_end
        )
        created_count = sum(
            1
            for t in tasks
            if t.created_at and day_start <= _aware(t.created_at) < day_end
        )
        event_count = sum(
            1
            for ev in events
            if ev.start_time and day_start <= _aware(ev.start_time) < day_end
        )
        daily_trends.append(
            DailyTrendPoint(
                date=day_label,
                completed=comp_count,
                created=created_count,
                events=event_count,
            )
        )

    return ProductivityReport(
        period=f"last_{days}_days",
        completed_today=completed_today,
        completed_this_week=completed_this_week,
        completed_this_month=completed_this_month,
        pending_tasks=pending_tasks,
        overdue_tasks=overdue_tasks,
        events_this_week=events_this_week,
        completion_rate=completion_rate,
        tasks_by_priority=dict(priority_counter),
        tasks_by_category=dict(category_counter),
        daily_trends=daily_trends,
    )
