"""Text chunking utilities using LangChain text splitters."""

from dataclasses import dataclass
from typing import List

from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.rag.document_loader import ExtractedPage


@dataclass
class TextChunk:
    chunk_index: int
    page_number: int
    text: str


def split_pages_into_chunks(
    pages: List[ExtractedPage],
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> List[TextChunk]:
    """Split extracted document pages into overlapping semantic chunks."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[TextChunk] = []
    idx = 0
    for page in pages:
        for piece in splitter.split_text(page.text):
            cleaned = piece.strip()
            if cleaned:
                chunks.append(TextChunk(chunk_index=idx, page_number=page.page_number, text=cleaned))
                idx += 1
    return chunks
