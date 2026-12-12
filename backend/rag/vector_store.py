"""ChromaDB persistent vector store with strict per-user metadata isolation."""

import logging
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from backend.config import get_settings
from backend.rag.embeddings import generate_embeddings

logger = logging.getLogger(__name__)

_client: Optional[chromadb.ClientAPI] = None
_client_path: Optional[str] = None


def get_chroma_client() -> chromadb.ClientAPI:
    """Return singleton ChromaDB PersistentClient."""
    global _client, _client_path
    settings = get_settings()
    target_path = str(settings.chroma_path)
    if _client is None or _client_path != target_path:
        _client = chromadb.PersistentClient(
            path=target_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _client_path = target_path
    return _client


def reset_chroma_client() -> None:
    """Reset cached Chroma client (used in tests when switching storage dirs)."""
    global _client, _client_path
    _client = None
    _client_path = None


def _get_collection(name: str):
    client = get_chroma_client()
    return client.get_or_create_collection(name=name, metadata={"hnsw:space": "cosine"})


def upsert_vectors(
    *,
    collection_name: str,
    ids: List[str],
    documents: List[str],
    metadatas: List[Dict[str, Any]],
) -> None:
    """Embed and upsert documents into a ChromaDB collection."""
    if not ids:
        return
    embeddings = generate_embeddings(documents)
    collection = _get_collection(collection_name)

    # Check dimension compatibility with existing collection items if any
    try:
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
    except Exception as exc:
        logger.warning("Chroma upsert failed on '%s' (%s); recreating collection cleanly", collection_name, exc)
        client = get_chroma_client()
        client.delete_collection(name=collection_name)
        collection = _get_collection(collection_name)
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )


def query_vectors(
    *,
    collection_name: str,
    user_id: int,
    query_text: str,
    n_results: int = 5,
    extra_filter: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Query ChromaDB collection strictly scoped to user_id."""
    collection = _get_collection(collection_name)
    if collection.count() == 0:
        return []

    where_filter: Dict[str, Any] = {"user_id": user_id}
    if extra_filter:
        where_filter = {"$and": [{"user_id": user_id}, extra_filter]}

    query_embedding = generate_embeddings([query_text])[0]
    try:
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(n_results, max(collection.count(), 1)),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        logger.warning("Chroma query failed on '%s': %s", collection_name, exc)
        return []

    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    dists = (results.get("distances") or [[]])[0]
    ids = (results.get("ids") or [[]])[0]

    hits: List[Dict[str, Any]] = []
    for item_id, doc, meta, dist in zip(ids, docs, metas, dists):
        similarity = max(0.0, round(1.0 - float(dist), 4)) if dist is not None else None
        hits.append(
            {
                "id": item_id,
                "document": doc,
                "metadata": meta or {},
                "score": similarity,
            }
        )
    return hits


def delete_vectors_by_filter(*, collection_name: str, where: Dict[str, Any]) -> None:
    """Delete vectors matching a metadata filter."""
    try:
        collection = _get_collection(collection_name)
        collection.delete(where=where)
    except Exception as exc:
        logger.warning("Chroma delete failed on '%s': %s", collection_name, exc)
