"""Document Intelligence & RAG routes."""

from typing import List

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.document import (
    DocumentAskRequest,
    DocumentAskResponse,
    DocumentChunkRef,
    DocumentOut,
)
from backend.services.document_service import (
    ask_document,
    delete_document,
    list_documents,
    process_and_store_document,
    search_documents_content,
    summarize_document,
)
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    return process_and_store_document(
        db,
        current_user.id,
        original_filename=file.filename or "upload.txt",
        content=content,
    )


@router.get("", response_model=List[DocumentOut])
def get_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_documents(db, current_user.id)


@router.get("/search", response_model=List[DocumentChunkRef])
def search_documents(
    q: str = Query(..., min_length=1),
    top_k: int = Query(default=6, ge=1, le=20),
    current_user: User = Depends(get_current_user),
):
    return search_documents_content(current_user.id, q, top_k=top_k)


@router.post("/{document_id}/ask", response_model=DocumentAskResponse)
def ask_about_document(
    document_id: int,
    payload: DocumentAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ask_document(
        db,
        current_user.id,
        document_id=document_id,
        question=payload.question,
        top_k=payload.top_k,
    )


@router.post("/{document_id}/summarize", response_model=DocumentOut)
def summarize_doc(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return summarize_document(db, current_user.id, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_document(db, current_user.id, document_id)
