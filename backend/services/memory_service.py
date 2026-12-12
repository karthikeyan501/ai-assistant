"""Personal AI Memory service with user isolation and semantic retrieval."""

import logging
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.memory import Memory
from backend.rag.retrieval import MEMORIES_COLLECTION
from backend.rag.vector_store import delete_vectors_by_filter, query_vectors, upsert_vectors
from backend.schemas.memory import MemoryCreate, MemoryUpdate
from backend.services.audit_service import record_audit_log

logger = logging.getLogger(__name__)


def _index_memory_vector(memory: Memory) -> None:
    """Index memory entry in ChromaDB for semantic recall."""
    if not memory.is_active:
        delete_vectors_by_filter(
            collection_name=MEMORIES_COLLECTION,
            where={"$and": [{"user_id": memory.user_id}, {"memory_id": memory.id}]},
        )
        return
    try:
        upsert_vectors(
            collection_name=MEMORIES_COLLECTION,
            ids=[f"memory_{memory.id}"],
            documents=[f"[{memory.category}] {memory.content}"],
            metadatas=[
                {
                    "user_id": memory.user_id,
                    "memory_id": memory.id,
                    "category": memory.category,
                    "importance": memory.importance,
                }
            ],
        )
    except Exception as exc:
        logger.warning("Failed to index memory %s: %s", memory.id, exc)


def list_memories(
    db: Session,
    user_id: int,
    *,
    category: Optional[str] = None,
    search: Optional[str] = None,
    active_only: bool = True,
) -> List[Memory]:
    """List personal AI memories belonging to user_id."""
    stmt = select(Memory).where(Memory.user_id == user_id)
    if active_only:
        stmt = stmt.where(Memory.is_active.is_(True))
    if category:
        stmt = stmt.where(Memory.category == category)
    if search:
        stmt = stmt.where(Memory.content.ilike(f"%{search.strip()}%"))

    stmt = stmt.order_by(Memory.importance.desc(), Memory.updated_at.desc())
    return list(db.scalars(stmt).all())


def get_memory_or_404(db: Session, user_id: int, memory_id: int) -> Memory:
    """Fetch a memory entry ensuring user ownership."""
    memory = db.scalar(select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id))
    if not memory:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    return memory


def create_memory(db: Session, user_id: int, data: MemoryCreate, source: str = "user") -> Memory:
    """Save a new user-controlled memory entry."""
    memory = Memory(
        user_id=user_id,
        content=data.content.strip(),
        category=data.category,
        importance=data.importance,
        source=data.source or source,
        is_active=True,
    )
    db.add(memory)
    db.commit()
    db.refresh(memory)

    _index_memory_vector(memory)
    record_audit_log(
        db,
        user_id=user_id,
        action=f"memory.create.{source}",
        resource_type="memory",
        resource_id=memory.id,
        details={"category": memory.category},
    )
    return memory


def update_memory(db: Session, user_id: int, memory_id: int, data: MemoryUpdate) -> Memory:
    """Update an existing memory entry."""
    memory = get_memory_or_404(db, user_id, memory_id)
    updates = data.model_dump(exclude_unset=True)
    for field in ("content", "category", "importance", "is_active"):
        if field in updates and updates[field] is not None:
            val = updates[field].strip() if field == "content" else updates[field]
            setattr(memory, field, val)

    db.add(memory)
    db.commit()
    db.refresh(memory)

    _index_memory_vector(memory)
    record_audit_log(
        db,
        user_id=user_id,
        action="memory.update",
        resource_type="memory",
        resource_id=memory.id,
    )
    return memory


def delete_memory(db: Session, user_id: int, memory_id: int, source: str = "api") -> None:
    """Delete a memory entry permanently."""
    memory = get_memory_or_404(db, user_id, memory_id)
    db.delete(memory)
    db.commit()

    delete_vectors_by_filter(
        collection_name=MEMORIES_COLLECTION,
        where={"$and": [{"user_id": user_id}, {"memory_id": memory_id}]},
    )
    record_audit_log(
        db,
        user_id=user_id,
        action=f"memory.delete.{source}",
        resource_type="memory",
        resource_id=memory_id,
    )


def retrieve_relevant_memories(
    db: Session,
    user_id: int,
    query: Optional[str] = None,
    limit: int = 8,
) -> List[Memory]:
    """Retrieve relevant active memories via semantic search + importance ranking."""
    if not query or not query.strip():
        return list_memories(db, user_id, active_only=True)[:limit]

    results: List[Memory] = []
    seen_ids: set[int] = set()

    # Semantic search
    hits = query_vectors(
        collection_name=MEMORIES_COLLECTION,
        user_id=user_id,
        query_text=query,
        n_results=limit,
    )
    for hit in hits:
        mem_id = hit["metadata"].get("memory_id")
        if mem_id and int(mem_id) not in seen_ids:
            mem = db.scalar(
                select(Memory).where(Memory.id == int(mem_id), Memory.user_id == user_id, Memory.is_active.is_(True))
            )
            if mem:
                seen_ids.add(mem.id)
                results.append(mem)

    # Keyword + high-importance fallback
    for mem in list_memories(db, user_id, search=query, active_only=True):
        if mem.id not in seen_ids:
            seen_ids.add(mem.id)
            results.append(mem)

    if len(results) < limit:
        for mem in list_memories(db, user_id, active_only=True):
            if mem.id not in seen_ids:
                seen_ids.add(mem.id)
                results.append(mem)
            if len(results) >= limit:
                break

    return results[:limit]
