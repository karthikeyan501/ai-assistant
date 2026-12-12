"""Pytest fixtures providing isolated test DB, Chroma storage, and FastAPI TestClient."""

import os
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def test_workspace(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("lifeos_test")
    db_path = (root / "test_lifeos.db").as_posix()
    upload_dir = root / "uploads"
    chroma_dir = root / "chroma_db"
    upload_dir.mkdir(parents=True, exist_ok=True)
    chroma_dir.mkdir(parents=True, exist_ok=True)

    os.environ["APP_ENV"] = "test"
    os.environ["DEBUG"] = "true"
    os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-characters-long"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
    os.environ["UPLOAD_DIR"] = str(upload_dir)
    os.environ["CHROMA_PERSIST_DIR"] = str(chroma_dir)
    os.environ["GEMINI_API_KEY"] = ""
    os.environ["RATE_LIMIT_DEFAULT"] = "1000/minute"
    os.environ["RATE_LIMIT_CHAT"] = "1000/minute"
    return root


@pytest.fixture()
def client(test_workspace: Path) -> Generator[TestClient, None, None]:
    from backend.config import get_settings

    get_settings.cache_clear()

    from backend.database import Base, engine
    from backend.main import app
    from backend.rag.vector_store import reset_chroma_client

    reset_chroma_client()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestClient(app) as tc:
        yield tc

    reset_chroma_client()


def register_and_login(client: TestClient, username: str, email: str, password: str = "StrongPass123!") -> dict:
    res = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "full_name": f"{username.title()} User",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return {
        "user": data["user"],
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }
