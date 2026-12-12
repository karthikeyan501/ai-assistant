"""Task management service with strict per-user authorization."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.models.task import Task
from backend.schemas.task import TaskCreate, TaskStats, TaskUpdate
from backend.services.audit_service import record_audit_log


def _ensure_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def list_tasks(
    db: Session,
    user_id: int,
    *,
    status_filter: Optional[str] = None,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Task]:
    """List tasks belonging to the authenticated user with optional filters."""
    stmt = select(Task).where(Task.user_id == user_id)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    if category:
        stmt = stmt.where(Task.category == category)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))

    stmt = stmt.order_by(Task.due_date.is_(None), Task.due_date.asc(), Task.created_at.desc())
    return list(db.scalars(stmt).all())


def get_task_or_404(db: Session, user_id: int, task_id: int) -> Task:
    """Fetch a task by ID ensuring it belongs to user_id."""
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


def create_task(db: Session, user_id: int, data: TaskCreate, source: str = "api") -> Task:
    """Create a new task for the authenticated user."""
    completed_at = datetime.now(timezone.utc) if data.status == "completed" else None
    task = Task(
        user_id=user_id,
        title=data.title.strip(),
        description=data.description,
        priority=data.priority,
        status=data.status,
        category=data.category.strip(),
        due_date=_ensure_aware(data.due_date),
        completed_at=completed_at,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    record_audit_log(
        db,
        user_id=user_id,
        action=f"task.create.{source}",
        resource_type="task",
        resource_id=task.id,
        details={"title": task.title, "priority": task.priority},
    )
    return task


def update_task(db: Session, user_id: int, task_id: int, data: TaskUpdate, source: str = "api") -> Task:
    """Update a user's task."""
    task = get_task_or_404(db, user_id, task_id)
    updates = data.model_dump(exclude_unset=True)

    if "title" in updates and updates["title"] is not None:
        task.title = updates["title"].strip()
    if "description" in updates:
        task.description = updates["description"]
    if "priority" in updates and updates["priority"] is not None:
        task.priority = updates["priority"]
    if "category" in updates and updates["category"] is not None:
        task.category = updates["category"].strip()
    if "due_date" in updates:
        task.due_date = _ensure_aware(updates["due_date"])
    if "status" in updates and updates["status"] is not None:
        task.status = updates["status"]
        if task.status == "completed" and task.completed_at is None:
            task.completed_at = datetime.now(timezone.utc)
        elif task.status != "completed":
            task.completed_at = None

    db.add(task)
    db.commit()
    db.refresh(task)

    record_audit_log(
        db,
        user_id=user_id,
        action=f"task.update.{source}",
        resource_type="task",
        resource_id=task.id,
        details={"updated_fields": list(updates.keys())},
    )
    return task


def delete_task(db: Session, user_id: int, task_id: int, source: str = "api") -> None:
    """Delete a user's task."""
    task = get_task_or_404(db, user_id, task_id)
    title = task.title
    db.delete(task)
    db.commit()

    record_audit_log(
        db,
        user_id=user_id,
        action=f"task.delete.{source}",
        resource_type="task",
        resource_id=task_id,
        details={"title": title},
    )


def get_task_stats(db: Session, user_id: int) -> TaskStats:
    """Compute summary statistics for a user's tasks."""
    tasks = list_tasks(db, user_id)
    now = datetime.now(timezone.utc)
    total = len(tasks)
    pending = sum(1 for t in tasks if t.status == "pending")
    in_progress = sum(1 for t in tasks if t.status == "in_progress")
    completed = sum(1 for t in tasks if t.status == "completed")
    cancelled = sum(1 for t in tasks if t.status == "cancelled")
    overdue = 0
    for t in tasks:
        due = _ensure_aware(t.due_date)
        if due and due < now and t.status in ("pending", "in_progress"):
            overdue += 1

    completion_rate = round((completed / total) * 100, 1) if total > 0 else 0.0
    return TaskStats(
        total=total,
        pending=pending,
        in_progress=in_progress,
        completed=completed,
        cancelled=cancelled,
        overdue=overdue,
        completion_rate=completion_rate,
    )
