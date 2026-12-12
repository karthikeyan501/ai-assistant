"""Document validation and text extraction for PDF and TXT files."""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

import pymupdf
from fastapi import HTTPException, status

ALLOWED_EXTENSIONS = {".pdf", ".txt"}


@dataclass
class ExtractedPage:
    page_number: int
    text: str


def validate_upload_file(filename: str, content: bytes, max_size_mb: int) -> str:
    """Validate filename extension, size, and basic file signature. Returns normalized extension."""
    if not filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed types: .pdf, .txt",
        )

    max_bytes = max_size_mb * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_size_mb} MB",
        )

    if ext == ".pdf" and not content.lstrip().startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file header",
        )
    return ext


def extract_text_from_file(file_path: Path, file_type: str) -> Tuple[List[ExtractedPage], int]:
    """Extract text page-by-page from a PDF or TXT file. Returns (pages, page_count)."""
    if file_type == "pdf" or file_path.suffix.lower() == ".pdf":
        pages: List[ExtractedPage] = []
        try:
            with pymupdf.open(file_path) as doc:
                page_count = len(doc)
                for idx, page in enumerate(doc, start=1):
                    text = page.get_text("text").strip()
                    if text:
                        pages.append(ExtractedPage(page_number=idx, text=text))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Failed to parse PDF document: {exc}",
            ) from exc
        return pages, max(page_count, 1)

    # Plain text file
    raw_bytes = file_path.read_bytes()
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1", errors="replace")

    cleaned = text.strip()
    pages = [ExtractedPage(page_number=1, text=cleaned)] if cleaned else []
    return pages, 1
