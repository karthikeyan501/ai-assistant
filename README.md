# AI LifeOS — All-in-One Intelligent Personal Operating System

AI LifeOS is a full-stack, AI-orchestrated personal productivity platform built with **FastAPI**, **SQLAlchemy**, **PostgreSQL / SQLite**, **ChromaDB**, **Google Gemini (`google-genai`)**, **APScheduler**, and a responsive **HTML5 / CSS3 / Vanilla JS** SaaS interface with **Chart.js** and **FullCalendar**.

One central AI assistant connects to every module through validated backend tools—never direct database access—with strict per-user data isolation and explicit confirmation gates before destructive actions.

---

## Architecture

```text
Frontend (HTML5 / CSS3 / Vanilla JS + Chart.js + FullCalendar)
    │
    ▼
FastAPI REST API + JWT Auth + Rate Limiting + Audit Logging
    │
    ▼
AI Orchestration Layer (Gemini 3.5 Flash Lite + Function Calling)
    ├── Task Management Service
    ├── Smart Calendar Service (Conflict Detection)
    ├── Notes Service (ChromaDB Semantic Search + Summarization)
    ├── Document Intelligence Service (PyMuPDF + LangChain Splitters + ChromaDB RAG)
    ├── Personal AI Memory Service (User-Controlled Long-Term Recall)
    ├── Smart Reminders Service (APScheduler Persistent Jobs)
    └── Productivity Analytics Service
    │
    ▼
PostgreSQL / SQLite (Relational Data)  +  ChromaDB (Vector Embeddings)
```

---

## Project Structure

```text
AI-LIFEOS/
├── alembic/                  # Database migrations
├── backend/
│   ├── ai/                   # Gemini client, orchestrator, tool registry, prompts, memory
│   ├── models/               # SQLAlchemy ORM models (11 tables)
│   ├── rag/                  # PyMuPDF loader, text splitter, Gemini embeddings, ChromaDB store
│   ├── routes/               # FastAPI REST endpoints
│   ├── schemas/              # Pydantic request/response schemas
│   ├── services/             # Validated domain business logic
│   ├── utils/                # JWT, bcrypt security, rate limiting
│   ├── config.py             # Pydantic settings (.env)
│   ├── database.py           # SQLAlchemy engine & session management
│   └── main.py               # FastAPI entry point & static frontend serving
├── frontend/
│   ├── index.html            # Landing page
│   ├── login.html            # Sign-in page
│   ├── register.html         # Registration page
│   ├── dashboard.html        # Unified 10-module SaaS workspace
│   ├── css/styles.css        # Dark & light theme design system
│   └── js/                   # api.js, ui.js, app.js
├── storage/
│   ├── uploads/              # Per-user uploaded PDF/TXT documents
│   └── chroma_db/            # Persistent vector embeddings
├── tests/                    # Pytest integration & isolation suite
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Local Development Setup

### 1. Prerequisites
- Python **3.11+** (tested on Python 3.13)
- A Google Gemini API key (`GEMINI_API_KEY`)
- Optional for production DB: PostgreSQL 15+

### 2. Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables
```powershell
copy .env.example .env
```
Edit `.env` and set:
- `SECRET_KEY`: a strong random 32+ character string
- `GEMINI_API_KEY`: your Google Gemini API key
- `DATABASE_URL`:
  - Zero-setup local SQLite: `sqlite:///./storage/lifeos.db`
  - PostgreSQL: `postgresql+psycopg://lifeos:lifeos@localhost:5432/ai_lifeos`

### 4. Run Database Migrations
```powershell
alembic upgrade head
```

### 5. Start the Application
```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser.
Interactive OpenAPI docs are available at **http://127.0.0.1:8000/docs**.

---

## Cloud / Docker Deployment

```bash
docker compose up --build -d
```
This launches PostgreSQL 16 and the FastAPI + Frontend service on port `8000` with persistent volumes for PostgreSQL data and `./storage`.

---

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```
Tests cover authentication, cross-user isolation, Tasks/Calendar/Notes/Reminders/Analytics CRUD, schedule conflict detection, PyMuPDF + ChromaDB RAG retrieval, user-controlled AI memory, and AI tool calling with destructive-action confirmation gates.
