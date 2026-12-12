"""Notes management routes with semantic search and AI summarization."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.note import NoteCreate, NoteOut, NoteSummaryResponse, NoteUpdate
from backend.services.note_service import (
    create_note,
    delete_note,
    list_notes,
    semantic_search_notes,
    summarize_note,
    update_note,
)
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/notes", tags=["Notes"])


@router.get("", response_model=List[NoteOut])
def get_notes(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    semantic: bool = Query(default=False),
    pinned_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if semantic and search:
        return semantic_search_notes(db, current_user.id, search)
    return list_notes(
        db,
        current_user.id,
        category=category,
        search=search,
        pinned_only=pinned_only,
    )


@router.post("", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_note(
    payload: NoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_note(db, current_user.id, payload)


@router.put("/{note_id}", response_model=NoteOut)
def edit_note(
    note_id: int,
    payload: NoteUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_note(db, current_user.id, note_id, payload)


@router.post("/{note_id}/summarize", response_model=NoteSummaryResponse)
def summarize(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = summarize_note(db, current_user.id, note_id)
    return NoteSummaryResponse(note_id=note.id, summary=note.summary or "")


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_note(db, current_user.id, note_id)
