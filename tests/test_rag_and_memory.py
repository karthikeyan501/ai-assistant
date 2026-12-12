"""Tests for Document upload (PDF/TXT), ChromaDB RAG retrieval, Q&A grounding, and AI Memory."""

import pymupdf

from backend.services import document_service
from tests.conftest import register_and_login


def _create_sample_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_pdf_upload_rag_retrieval_and_isolation(client, monkeypatch):
    alice = register_and_login(client, "rag_alice", "rag_alice@example.com")
    bob = register_and_login(client, "rag_bob", "rag_bob@example.com")

    pdf_bytes = _create_sample_pdf_bytes(
        "Project Phoenix budget is 250000 USD and the launch deadline is March 15, 2027."
    )
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("phoenix_plan.pdf", pdf_bytes, "application/pdf")},
        headers=alice["headers"],
    )
    assert upload.status_code == 201, upload.text
    doc_data = upload.json()
    assert doc_data["file_type"] == "pdf"
    assert doc_data["chunk_count"] >= 1
    doc_id = doc_data["id"]

    # Alice can search her document chunks
    search = client.get("/api/documents/search?q=Project+Phoenix+budget", headers=alice["headers"])
    assert search.status_code == 200
    refs = search.json()
    assert len(refs) >= 1
    assert "250000" in refs[0]["excerpt"]

    # Bob cannot search or access Alice's document chunks
    bob_search = client.get("/api/documents/search?q=Project+Phoenix+budget", headers=bob["headers"])
    assert bob_search.status_code == 200
    assert bob_search.json() == []
    assert (
        client.post(
            f"/api/documents/{doc_id}/ask",
            json={"question": "What is the budget?"},
            headers=bob["headers"],
        ).status_code
        == 404
    )

    # Mock Gemini text generation inside document_service.ask_document to verify grounded prompt + citations
    captured_prompts = []

    class FakeGemini:
        def generate_text(self, prompt, *, system_instruction=None, temperature=0.1):
            captured_prompts.append((system_instruction, prompt))
            return "According to phoenix_plan.pdf (Page 1, Chunk 0), the budget is 250000 USD."

    from backend.database import SessionLocal

    db = SessionLocal()
    try:
        answer = document_service.ask_document(
            db,
            alice["user"]["id"],
            document_id=doc_id,
            question="What is the Project Phoenix budget?",
            gemini_client=FakeGemini(),
        )
        assert answer.supported_by_document is True
        assert "250000 USD" in answer.answer
        assert len(answer.references) >= 1
        assert "250000 USD" in captured_prompts[0][1]
    finally:
        db.close()

    # Delete document cleans up cleanly
    assert client.delete(f"/api/documents/{doc_id}", headers=alice["headers"]).status_code == 204
    assert client.get("/api/documents", headers=alice["headers"]).json() == []


def test_invalid_file_upload_rejected(client):
    user = register_and_login(client, "badfile", "badfile@example.com")
    res = client.post(
        "/api/documents/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=user["headers"],
    )
    assert res.status_code == 400


def test_memory_crud_and_semantic_retrieval(client):
    user = register_and_login(client, "memuser", "memuser@example.com")
    h = user["headers"]

    m = client.post(
        "/api/memory",
        json={"content": "I prefer Python and FastAPI for backend APIs", "category": "preference", "importance": 9},
        headers=h,
    )
    assert m.status_code == 201
    mem_id = m.json()["id"]

    hits = client.get("/api/memory?search=Python&semantic=true", headers=h).json()
    assert len(hits) == 1
    assert "Python" in hits[0]["content"]

    upd = client.put(f"/api/memory/{mem_id}", json={"importance": 10}, headers=h)
    assert upd.status_code == 200
    assert upd.json()["importance"] == 10

    assert client.delete(f"/api/memory/{mem_id}", headers=h).status_code == 204
