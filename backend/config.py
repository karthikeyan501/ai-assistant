"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized application settings backed by .env / environment variables."""

    APP_NAME: str = "AI LifeOS"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me-in-production-min-32-characters-long"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    CORS_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000"

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'storage' / 'lifeos.db').as_posix()}"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    UPLOAD_DIR: str = str(BASE_DIR / "storage" / "uploads")
    CHROMA_PERSIST_DIR: str = str(BASE_DIR / "storage" / "chroma_db")
    MAX_UPLOAD_SIZE_MB: int = 20

    RATE_LIMIT_DEFAULT: str = "120/minute"
    RATE_LIMIT_CHAT: str = "30/minute"

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def upload_path(self) -> Path:
        """Return resolved Path for uploaded files and ensure directory exists."""
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def chroma_path(self) -> Path:
        """Return resolved Path for ChromaDB persistence and ensure directory exists."""
        path = Path(self.CHROMA_PERSIST_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
