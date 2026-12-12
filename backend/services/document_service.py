"""Document Intelligence & RAG Q&A service."""

import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.ai.gemini_client import GeminiClient, GeminiServiceError
from backend.config import get_settings
from backend.models.document import Document
from backend.rag.document_loader import extract_text_from_file, validate_upload_file
from backend.rag.retrieval import DOCUMENTS_COLLECTION, retrieve_document_chunks
from backend.rag.text_splitter import split_pages_into_chunks
from backend.rag.vector_store import delete_vectors_by_filter, upsert_vectors
from backend.schemas.document import DocumentAskResponse, DocumentChunkRef
from backend.services.audit_service import record_audit_log


def list_documents(db: Session, user_id: int) -> List[Document]:
    """List documents uploaded by user_id."""
    stmt = select(Document).where(Document.user_id == user_id).order_by(Document.created_at.desc())
    return list(db.scalars(stmt).all())


def get_document_or_404(db: Session, user_id: int, document_id: int) -> Document:
    """Fetch a document ensuring ownership by user_id."""
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.user_id == user_id))
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


def process_and_store_document(
    db: Session,
    user_id: int,
    *,
    original_filename: str,
    content: bytes,
) -> Document:
    """Validate, save, extract, chunk, embed, and record a PDF or TXT document."""
    settings = get_settings()
    ext = validate_upload_file(original_filename, content, settings.MAX_UPLOAD_SIZE_MB)
    file_type = ext.lstrip(".")

    user_dir = settings.upload_path / f"user_{user_id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    file_path = user_dir / stored_filename
    file_path.write_bytes(content)

    try:
        pages, page_count = extract_text_from_file(file_path, file_type)
        chunks = split_pages_into_chunks(pages)
    except Exception:
        if file_path.exists():
            file_path.unlink(missing_ok=True)
        raise

    doc = Document(
        user_id=user_id,
        filename=stored_filename,
        original_filename=Path(original_filename).name,
        file_path=str(file_path),
        file_type=file_type,
        file_size=len(content),
        page_count=page_count,
        chunk_count=len(chunks),
        status="processed" if chunks else "empty",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    if chunks:
        upsert_vectors(
            collection_name=DOCUMENTS_COLLECTION,
            ids=[f"doc_{doc.id}_chunk_{c.chunk_index}" for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[
                {
                    "user_id": user_id,
                    "document_id": doc.id,
                    "document_name": doc.original_filename,
                    "chunk_index": c.chunk_index,
                    "page_number": c.page_number,
                }
                for c in chunks
            ],
        )

    record_audit_log(
        db,
        user_id=user_id,
        action="document.upload",
        resource_type="document",
        resource_id=doc.id,
        details={
            "filename": doc.original_filename,
            "chunks": len(chunks),
            "pages": page_count,
        },
    )
    return doc


def ask_document(
    db: Session,
    user_id: int,
    *,
    document_id: int,
    question: str,
    top_k: int = 5,
    gemini_client: Optional[GeminiClient] = None,
) -> DocumentAskResponse:
    """Answer a question strictly grounded in retrieved document chunks."""
    doc = get_document_or_404(db, user_id, document_id)
    refs = retrieve_document_chunks(
        user_id=user_id,
        query=question,
        document_id=doc.id,
        top_k=top_k,
    )

    if not refs:
        return DocumentAskResponse(
            document_id=doc.id,
            question=question,
            answer="No extractable text chunks were found in this document to answer your question.",
            supported_by_document=False,
            references=[],
        )

    context_blocks = "\n\n".join(
        f"[Source: {r.document_name} | Page {r.page_number or '?'} | Chunk {r.chunk_index}]\n{r.excerpt}"
        for r in refs
    )
    system_instruction = (
        "You are a precise document intelligence assistant. Answer the user's question using ONLY the provided "
        "document excerpts. Always distinguish clearly between facts directly supported by the document and "
        "information that is NOT present in the document. If the excerpts do not contain the answer, state explicitly "
        "that the uploaded document does not contain that information. Cite page/chunk numbers when answering."
    )
    prompt = f"Document excerpts:\n{context_blocks}\n\nQuestion: {question}"

    client = gemini_client or GeminiClient()
    try:
        answer = client.generate_text(prompt, system_instruction=system_instruction, temperature=0.1)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    lower_ans = answer.lower()
    unsupported_markers = (
        "does not contain",
        "not mentioned in the document",
        "not supported by the document",
        "cannot be determined from the provided",
        "no information about",
    )
    supported = not any(m in lower_ans for m in unsupported_markers)

    record_audit_log(
        db,
        user_id=user_id,
        action="document.ask",
        resource_type="document",
        resource_id=doc.id,
        details={"question": question[:120], "refs_count": len(refs)},
    )
    return DocumentAskResponse(
        document_id=doc.id,
        question=question,
        answer=answer,
        supported_by_document=supported,
        references=refs,
    )


def summarize_document(
    db: Session,
    user_id: int,
    document_id: int,
    gemini_client: Optional[GeminiClient] = None,
) -> Document:
    """Summarize an uploaded document using retrieved/extracted text and Gemini."""
    doc = get_document_or_404(db, user_id, document_id)
    file_path = Path(doc.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file missing from storage")

    pages, _ = extract_text_from_file(file_path, doc.file_type)
    combined = "\n\n".join(f"[Page {p.page_number}]\n{p.text}" for p in pages)
    if not combined.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Document contains no readable text")

    # Truncate cleanly for prompt window
    excerpt = combined[:24000]
    prompt = (
        f"Provide a clear, structured executive summary of the document '{doc.original_filename}'. "
        f"Include main topics, key findings, and any explicit action items or dates found in the text.\n\n{excerpt}"
    )

    client = gemini_client or GeminiClient()
    try:
        summary = client.generate_text(prompt, temperature=0.2)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    doc.summary = summary
    db.add(doc)
    db.commit()
    db.refresh(doc)

    record_audit_log(
        db,
        user_id=user_id,
        action="document.summarize",
        resource_type="document",
        resource_id=doc.id,
    )
    return doc


def search_documents_content(user_id: int, query: str, top_k: int = 6) -> List[DocumentChunkRef]:
    """Semantic search across all uploaded documents belonging to user_id."""
    return retrieve_document_chunks(user_id=user_id, query=query, document_id=None, top_k=top_k)


def delete_document(db: Session, user_id: int, document_id: int, source: str = "api") -> None:
    """Delete document record, stored file, and ChromaDB chunks."""
    doc = get_document_or_404(db, user_id, document_id)
    filename = doc.original_filename
    file_path = Path(doc.file_path)

    db.delete(doc)
    db.commit()

    delete_vectors_by_filter(
        collection_name=DOCUMENTS_COLLECTION,
        where={"$and": [{"user_id": user_id}, {"document_id": document_id}]},
    )
    if file_path.exists():
        file_path.unlink(missing_ok=True)

    record_audit_log(
        db,
        user_id=user_id,
        action=f"document.delete.{source}",
        resource_type="document",
        resource_id=document_id,
        details={"filename": filename},
    )
