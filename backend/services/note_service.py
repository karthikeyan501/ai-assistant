"""Notes management service with ChromaDB semantic indexing and AI summarization."""

import logging
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.ai.gemini_client import GeminiClient, GeminiServiceError
from backend.models.note import Note
from backend.rag.retrieval import NOTES_COLLECTION
from backend.rag.vector_store import delete_vectors_by_filter, query_vectors, upsert_vectors
from backend.schemas.note import NoteCreate, NoteUpdate
from backend.services.audit_service import record_audit_log

logger = logging.getLogger(__name__)


def _index_note_vector(note: Note) -> None:
    """Index note title, tags, and content in ChromaDB for semantic search."""
    doc_text = f"Title: {note.title}\nCategory: {note.category}\nTags: {', '.join(note.tags or [])}\n\n{note.content}"
    try:
        upsert_vectors(
            collection_name=NOTES_COLLECTION,
            ids=[f"note_{note.id}"],
            documents=[doc_text],
            metadatas=[
                {
                    "user_id": note.user_id,
                    "note_id": note.id,
                    "title": note.title,
                    "category": note.category,
                }
            ],
        )
    except Exception as exc:
        logger.warning("Failed to index note %s in vector store: %s", note.id, exc)


def list_notes(
    db: Session,
    user_id: int,
    *,
    category: Optional[str] = None,
    search: Optional[str] = None,
    pinned_only: bool = False,
) -> List[Note]:
    """List notes belonging to user_id with optional keyword and category filtering."""
    stmt = select(Note).where(Note.user_id == user_id)
    if category:
        stmt = stmt.where(Note.category == category)
    if pinned_only:
        stmt = stmt.where(Note.is_pinned.is_(True))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Note.title.ilike(pattern), Note.content.ilike(pattern), Note.category.ilike(pattern)))

    stmt = stmt.order_by(Note.is_pinned.desc(), Note.updated_at.desc())
    return list(db.scalars(stmt).all())


def get_note_or_404(db: Session, user_id: int, note_id: int) -> Note:
    """Fetch a note ensuring ownership by user_id."""
    note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user_id))
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    return note


def create_note(db: Session, user_id: int, data: NoteCreate, source: str = "api") -> Note:
    """Create a note and index it for semantic search."""
    note = Note(
        user_id=user_id,
        title=data.title.strip(),
        content=data.content,
        category=data.category.strip(),
        tags=[t.strip() for t in data.tags if t.strip()],
        is_pinned=data.is_pinned,
        source=data.source or source,
    )
    db.add(note)
    db.commit()
    db.refresh(note)

    _index_note_vector(note)
    record_audit_log(
        db,
        user_id=user_id,
        action=f"note.create.{source}",
        resource_type="note",
        resource_id=note.id,
        details={"title": note.title, "category": note.category},
    )
    return note


def update_note(db: Session, user_id: int, note_id: int, data: NoteUpdate, source: str = "api") -> Note:
    """Update a note and re-index it."""
    note = get_note_or_404(db, user_id, note_id)
    updates = data.model_dump(exclude_unset=True)

    for field in ("title", "content", "category", "is_pinned", "summary"):
        if field in updates and updates[field] is not None:
            val = updates[field].strip() if isinstance(updates[field], str) and field in ("title", "category") else updates[field]
            setattr(note, field, val)
    if "tags" in updates and updates["tags"] is not None:
        note.tags = [t.strip() for t in updates["tags"] if t.strip()]

    db.add(note)
    db.commit()
    db.refresh(note)

    _index_note_vector(note)
    record_audit_log(
        db,
        user_id=user_id,
        action=f"note.update.{source}",
        resource_type="note",
        resource_id=note.id,
        details={"updated_fields": list(updates.keys())},
    )
    return note


def delete_note(db: Session, user_id: int, note_id: int, source: str = "api") -> None:
    """Delete a note and remove its vector from ChromaDB."""
    note = get_note_or_404(db, user_id, note_id)
    title = note.title
    db.delete(note)
    db.commit()

    delete_vectors_by_filter(
        collection_name=NOTES_COLLECTION,
        where={"$and": [{"user_id": user_id}, {"note_id": note_id}]},
    )
    record_audit_log(
        db,
        user_id=user_id,
        action=f"note.delete.{source}",
        resource_type="note",
        resource_id=note_id,
        details={"title": title},
    )


def semantic_search_notes(db: Session, user_id: int, query: str, limit: int = 8) -> List[Note]:
    """Find notes using semantic vector similarity combined with keyword matches."""
    keyword_hits = list_notes(db, user_id, search=query)[:limit]
    seen_ids = {n.id for n in keyword_hits}
    results = list(keyword_hits)

    vector_hits = query_vectors(
        collection_name=NOTES_COLLECTION,
        user_id=user_id,
        query_text=query,
        n_results=limit,
    )
    for hit in vector_hits:
        note_id = hit["metadata"].get("note_id")
        if note_id and int(note_id) not in seen_ids:
            note = db.scalar(select(Note).where(Note.id == int(note_id), Note.user_id == user_id))
            if note:
                seen_ids.add(note.id)
                results.append(note)

    return results[:limit]


def summarize_note(
    db: Session,
    user_id: int,
    note_id: int,
    gemini_client: Optional[GeminiClient] = None,
) -> Note:
    """Generate and persist an AI summary for a user's note."""
    note = get_note_or_404(db, user_id, note_id)
    client = gemini_client or GeminiClient()

    prompt = (
        f"Summarize the following personal note concisely in 2-4 bullet points, "
        f"capturing key takeaways and action items.\n\nTitle: {note.title}\n\n{note.content}"
    )
    try:
        summary = client.generate_text(prompt, temperature=0.2)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    note.summary = summary
    db.add(note)
    db.commit()
    db.refresh(note)

    record_audit_log(
        db,
        user_id=user_id,
        action="note.summarize",
        resource_type="note",
        resource_id=note.id,
    )
    return note
