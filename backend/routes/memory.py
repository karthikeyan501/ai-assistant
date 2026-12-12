"""Personal AI Memory routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.memory import MemoryCreate, MemoryOut, MemoryUpdate
from backend.services.memory_service import (
    create_memory,
    delete_memory,
    list_memories,
    retrieve_relevant_memories,
    update_memory,
)
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/memory", tags=["AI Memory"])


@router.get("", response_model=List[MemoryOut])
def get_memories(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    semantic: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if semantic and search:
        return retrieve_relevant_memories(db, current_user.id, query=search)
    return list_memories(db, current_user.id, category=category, search=search, active_only=False)


@router.post("", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
def add_memory(
    payload: MemoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_memory(db, current_user.id, payload)


@router.put("/{memory_id}", response_model=MemoryOut)
def edit_memory(
    memory_id: int,
    payload: MemoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_memory(db, current_user.id, memory_id, payload)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_memory(db, current_user.id, memory_id)
