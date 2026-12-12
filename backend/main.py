"""FastAPI application entry point for AI LifeOS."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import backend.models  # noqa: F401 - register all ORM models on Base.metadata
from backend.config import BASE_DIR, get_settings
from backend.database import Base, engine
from backend.routes import (
    analytics,
    auth,
    calendar,
    chat,
    documents,
    memory,
    notes,
    reminders,
    tasks,
)
from backend.services.reminder_service import shutdown_scheduler, start_scheduler
from backend.utils.rate_limit import limiter

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables, storage directories, and persistent scheduler."""
    Base.metadata.create_all(bind=engine)
    _ = settings.upload_path
    _ = settings.chroma_path
    start_scheduler()
    try:
        yield
    finally:
        shutdown_scheduler()


app = FastAPI(
    title=settings.APP_NAME,
    description="AI LifeOS – All-in-One Intelligent Personal Operating System",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    """Return safe JSON errors without leaking internal tracebacks in production."""
    detail = str(exc) if settings.DEBUG else "An unexpected internal error occurred"
    return JSONResponse(status_code=500, content={"detail": detail})


# API Routers
app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(tasks.router)
app.include_router(calendar.router)
app.include_router(notes.router)
app.include_router(documents.router)
app.include_router(memory.router)
app.include_router(reminders.router)
app.include_router(analytics.router)


@app.get("/api/health", tags=["System"])
def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "gemini_configured": bool(settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("your-")),
    }


# Serve Frontend Static Files cleanly from the same server
FRONTEND_DIR = BASE_DIR / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
    if (FRONTEND_DIR / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")
    if (FRONTEND_DIR / "pages").exists():
        app.mount("/pages", StaticFiles(directory=str(FRONTEND_DIR / "pages")), name="pages")

    @app.get("/", include_in_schema=False)
    def serve_index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/login", include_in_schema=False)
    @app.get("/login.html", include_in_schema=False)
    def serve_login():
        return FileResponse(str(FRONTEND_DIR / "login.html"))

    @app.get("/register", include_in_schema=False)
    @app.get("/register.html", include_in_schema=False)
    def serve_register():
        return FileResponse(str(FRONTEND_DIR / "register.html"))

    @app.get("/dashboard", include_in_schema=False)
    @app.get("/dashboard.html", include_in_schema=False)
    def serve_dashboard():
        return FileResponse(str(FRONTEND_DIR / "dashboard.html"))
