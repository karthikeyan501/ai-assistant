"""High-level RAG retrieval helpers for documents, notes, and memories."""

from typing import List, Optional

from backend.rag.vector_store import query_vectors
from backend.schemas.document import DocumentChunkRef

DOCUMENTS_COLLECTION = "lifeos_documents"
NOTES_COLLECTION = "lifeos_notes"
MEMORIES_COLLECTION = "lifeos_memories"


def retrieve_document_chunks(
    *,
    user_id: int,
    query: str,
    document_id: Optional[int] = None,
    top_k: int = 5,
) -> List[DocumentChunkRef]:
    """Retrieve the most relevant document chunks scoped strictly to user_id."""
    extra_filter = {"document_id": document_id} if document_id is not None else None
    hits = query_vectors(
        collection_name=DOCUMENTS_COLLECTION,
        user_id=user_id,
        query_text=query,
        n_results=top_k,
        extra_filter=extra_filter,
    )

    refs: List[DocumentChunkRef] = []
    for hit in hits:
        meta = hit["metadata"]
        refs.append(
            DocumentChunkRef(
                document_id=int(meta.get("document_id", 0)),
                document_name=str(meta.get("document_name", "Document")),
                chunk_index=int(meta.get("chunk_index", 0)),
                page_number=meta.get("page_number"),
                score=hit.get("score"),
                excerpt=hit["document"],
            )
        )
    return refs
