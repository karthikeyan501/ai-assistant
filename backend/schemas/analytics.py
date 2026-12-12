"""Productivity Analytics Pydantic schemas."""

from typing import Dict, List

from pydantic import BaseModel


class DailyTrendPoint(BaseModel):
    date: str
    completed: int
    created: int
    events: int


class AnalyticsOverview(BaseModel):
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    overdue_tasks: int
    completion_rate: float
    upcoming_events_count: int
    total_notes: int
    total_documents: int
    scheduled_reminders_count: int
    triggered_reminders_count: int
    total_memories: int


class ProductivityReport(BaseModel):
    period: str
    completed_today: int
    completed_this_week: int
    completed_this_month: int
    pending_tasks: int
    overdue_tasks: int
    events_this_week: int
    completion_rate: float
    tasks_by_priority: Dict[str, int]
    tasks_by_category: Dict[str, int]
    daily_trends: List[DailyTrendPoint]
