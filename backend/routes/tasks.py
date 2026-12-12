"""Task management routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.task import TaskCreate, TaskOut, TaskStats, TaskUpdate
from backend.services.task_service import (
    create_task,
    delete_task,
    get_task_stats,
    list_tasks,
    update_task,
)
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.get("", response_model=List[TaskOut])
def get_tasks(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_tasks(
        db,
        current_user.id,
        status_filter=status_filter,
        priority=priority,
        category=category,
        search=search,
    )


@router.get("/stats", response_model=TaskStats)
def task_statistics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_task_stats(db, current_user.id)


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def add_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_task(db, current_user.id, payload)


@router.put("/{task_id}", response_model=TaskOut)
def edit_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_task(db, current_user.id, task_id, payload)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_task(db, current_user.id, task_id)
