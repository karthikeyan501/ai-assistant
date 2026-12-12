"""Smart Reminders service with persistent APScheduler jobs."""

import logging
from datetime import datetime, timezone
from typing import List, Optional

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import SessionLocal
from backend.models.reminder import Reminder
from backend.schemas.reminder import ReminderCreate, ReminderUpdate
from backend.services.audit_service import record_audit_log

logger = logging.getLogger(__name__)

_scheduler: Optional[BackgroundScheduler] = None


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def trigger_reminder_job(reminder_id: int) -> None:
    """APScheduler callback that safely triggers a scheduled reminder once."""
    db = SessionLocal()
    try:
        reminder = db.get(Reminder, reminder_id)
        if not reminder or reminder.status != "scheduled":
            return
        reminder.status = "triggered"
        reminder.triggered_at = datetime.now(timezone.utc)
        db.add(reminder)
        db.commit()
        logger.info("Triggered reminder id=%s for user_id=%s: %s", reminder.id, reminder.user_id, reminder.title)
    except Exception as exc:
        logger.error("Failed to trigger reminder %s: %s", reminder_id, exc)
        db.rollback()
    finally:
        db.close()


def get_scheduler() -> BackgroundScheduler:
    """Return singleton APScheduler configured with persistent SQLAlchemyJobStore."""
    global _scheduler
    if _scheduler is None:
        settings = get_settings()
        jobstores = {"default": SQLAlchemyJobStore(url=settings.DATABASE_URL)}
        _scheduler = BackgroundScheduler(jobstores=jobstores, timezone="UTC")
    return _scheduler


def start_scheduler() -> None:
    """Start APScheduler and reconcile any scheduled reminders without duplicating jobs."""
    scheduler = get_scheduler()
    if not scheduler.running:
        scheduler.start()

    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        pending_reminders = list(
            db.scalars(select(Reminder).where(Reminder.status == "scheduled")).all()
        )
        for reminder in pending_reminders:
            remind_at = _ensure_aware(reminder.remind_at)
            job_id = reminder.job_id or f"reminder_{reminder.id}"
            if remind_at <= now:
                # Due while server was offline -> trigger immediately once
                reminder.status = "triggered"
                reminder.triggered_at = now
                db.add(reminder)
                db.commit()
                continue

            scheduler.add_job(
                trigger_reminder_job,
                trigger="date",
                run_date=remind_at,
                args=[reminder.id],
                id=job_id,
                replace_existing=True,
                misfire_grace_time=3600,
            )
    finally:
        db.close()


def shutdown_scheduler() -> None:
    """Gracefully shut down APScheduler."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def _schedule_job(reminder: Reminder) -> None:
    """Register or update APScheduler job deterministically."""
    scheduler = get_scheduler()
    if not scheduler.running:
        return
    remind_at = _ensure_aware(reminder.remind_at)
    job_id = reminder.job_id or f"reminder_{reminder.id}"
    if remind_at <= datetime.now(timezone.utc):
        # Fire immediately if scheduled for now/past
        scheduler.add_job(
            trigger_reminder_job,
            trigger="date",
            run_date=datetime.now(timezone.utc),
            args=[reminder.id],
            id=job_id,
            replace_existing=True,
            misfire_grace_time=3600,
        )
    else:
        scheduler.add_job(
            trigger_reminder_job,
            trigger="date",
            run_date=remind_at,
            args=[reminder.id],
            id=job_id,
            replace_existing=True,
            misfire_grace_time=3600,
        )


def _remove_job(job_id: Optional[str]) -> None:
    if not job_id:
        return
    scheduler = get_scheduler()
    if scheduler.running:
        try:
            scheduler.remove_job(job_id)
        except Exception:
            pass


def list_reminders(
    db: Session,
    user_id: int,
    *,
    status_filter: Optional[str] = None,
) -> List[Reminder]:
    """List reminders belonging to user_id."""
    stmt = select(Reminder).where(Reminder.user_id == user_id)
    if status_filter:
        stmt = stmt.where(Reminder.status == status_filter)
    stmt = stmt.order_by(Reminder.remind_at.asc())
    return list(db.scalars(stmt).all())


def get_reminder_or_404(db: Session, user_id: int, reminder_id: int) -> Reminder:
    """Fetch reminder ensuring user_id ownership."""
    reminder = db.scalar(select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user_id))
    if not reminder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
    return reminder


def create_reminder(db: Session, user_id: int, data: ReminderCreate, source: str = "api") -> Reminder:
    """Create a persistent reminder and register its APScheduler job."""
    remind_at = _ensure_aware(data.remind_at)
    reminder = Reminder(
        user_id=user_id,
        title=data.title.strip(),
        message=data.message,
        remind_at=remind_at,
        status="scheduled",
        related_type=data.related_type or "custom",
        related_id=data.related_id,
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)

    reminder.job_id = f"reminder_{reminder.id}"
    db.add(reminder)
    db.commit()
    db.refresh(reminder)

    _schedule_job(reminder)
    record_audit_log(
        db,
        user_id=user_id,
        action=f"reminder.create.{source}",
        resource_type="reminder",
        resource_id=reminder.id,
        details={"title": reminder.title, "remind_at": remind_at.isoformat()},
    )
    return reminder


def update_reminder(db: Session, user_id: int, reminder_id: int, data: ReminderUpdate) -> Reminder:
    """Update a reminder's status or schedule time."""
    reminder = get_reminder_or_404(db, user_id, reminder_id)
    updates = data.model_dump(exclude_unset=True)

    if "title" in updates and updates["title"] is not None:
        reminder.title = updates["title"].strip()
    if "message" in updates:
        reminder.message = updates["message"]
    if "remind_at" in updates and updates["remind_at"] is not None:
        reminder.remind_at = _ensure_aware(updates["remind_at"])
        reminder.status = "scheduled"
        reminder.triggered_at = None
    if "status" in updates and updates["status"] is not None:
        reminder.status = updates["status"]

    db.add(reminder)
    db.commit()
    db.refresh(reminder)

    if reminder.status == "scheduled":
        _schedule_job(reminder)
    else:
        _remove_job(reminder.job_id)

    record_audit_log(
        db,
        user_id=user_id,
        action="reminder.update",
        resource_type="reminder",
        resource_id=reminder.id,
        details={"status": reminder.status},
    )
    return reminder


def delete_reminder(db: Session, user_id: int, reminder_id: int, source: str = "api") -> None:
    """Delete a reminder and cancel its scheduled job."""
    reminder = get_reminder_or_404(db, user_id, reminder_id)
    job_id = reminder.job_id
    title = reminder.title

    db.delete(reminder)
    db.commit()
    _remove_job(job_id)

    record_audit_log(
        db,
        user_id=user_id,
        action=f"reminder.delete.{source}",
        resource_type="reminder",
        resource_id=reminder_id,
        details={"title": title},
    )
