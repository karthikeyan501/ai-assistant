"""Tests for Tasks, Calendar (with conflicts), Notes, Reminders, and Analytics."""

from datetime import datetime, timedelta, timezone

from tests.conftest import register_and_login


def test_task_crud_and_stats(client):
    user = register_and_login(client, "taskuser", "taskuser@example.com")
    h = user["headers"]

    # Create
    res = client.post(
        "/api/tasks",
        json={"title": "Finish FastAPI backend", "priority": "high", "category": "engineering"},
        headers=h,
    )
    assert res.status_code == 201
    task_id = res.json()["id"]

    # Update to completed
    upd = client.put(f"/api/tasks/{task_id}", json={"status": "completed"}, headers=h)
    assert upd.status_code == 200
    assert upd.json()["status"] == "completed"
    assert upd.json()["completed_at"] is not None

    # Stats
    stats = client.get("/api/tasks/stats", headers=h).json()
    assert stats["total"] == 1
    assert stats["completed"] == 1
    assert stats["completion_rate"] == 100.0

    # Delete
    assert client.delete(f"/api/tasks/{task_id}", headers=h).status_code == 204
    assert client.get("/api/tasks", headers=h).json() == []


def test_calendar_crud_and_conflict_detection(client):
    user = register_and_login(client, "caluser", "caluser@example.com")
    h = user["headers"]

    ev1 = client.post(
        "/api/calendar/events",
        json={
            "title": "Architecture Review",
            "start_time": "2026-12-21T10:00:00Z",
            "end_time": "2026-12-21T11:00:00Z",
        },
        headers=h,
    )
    assert ev1.status_code == 201
    assert ev1.json()["conflicts"] == []

    # Overlapping event should report conflict
    ev2 = client.post(
        "/api/calendar/events",
        json={
            "title": "Sprint Sync",
            "start_time": "2026-12-21T10:30:00Z",
            "end_time": "2026-12-21T11:30:00Z",
        },
        headers=h,
    )
    assert ev2.status_code == 201
    assert len(ev2.json()["conflicts"]) == 1
    assert ev2.json()["conflicts"][0]["title"] == "Architecture Review"

    ev2_id = ev2.json()["event"]["id"]
    assert client.delete(f"/api/calendar/events/{ev2_id}", headers=h).status_code == 204


def test_notes_crud_and_semantic_search(client):
    user = register_and_login(client, "noteuser", "noteuser@example.com")
    h = user["headers"]

    n1 = client.post(
        "/api/notes",
        json={
            "title": "Python Async Patterns",
            "content": "Use asyncio.gather and FastAPI async routes for non-blocking IO.",
            "category": "python",
            "is_pinned": True,
        },
        headers=h,
    )
    assert n1.status_code == 201
    note_id = n1.json()["id"]

    # Search notes
    hits = client.get("/api/notes?search=Python&semantic=true", headers=h).json()
    assert len(hits) == 1
    assert hits[0]["title"] == "Python Async Patterns"

    # Update & Delete
    upd = client.put(f"/api/notes/{note_id}", json={"is_pinned": False}, headers=h)
    assert upd.status_code == 200
    assert upd.json()["is_pinned"] is False
    assert client.delete(f"/api/notes/{note_id}", headers=h).status_code == 204


def test_reminders_and_analytics(client):
    user = register_and_login(client, "remuser", "remuser@example.com")
    h = user["headers"]

    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    rem = client.post(
        "/api/reminders",
        json={"title": "Submit project report", "remind_at": future},
        headers=h,
    )
    assert rem.status_code == 201
    rem_id = rem.json()["id"]
    assert rem.json()["status"] == "scheduled"
    assert rem.json()["job_id"] == f"reminder_{rem_id}"

    # Create & complete a task for analytics
    t = client.post("/api/tasks", json={"title": "Analytics check", "priority": "urgent"}, headers=h).json()
    client.put(f"/api/tasks/{t['id']}", json={"status": "completed"}, headers=h)

    overview = client.get("/api/analytics/overview", headers=h).json()
    assert overview["total_tasks"] == 1
    assert overview["completed_tasks"] == 1
    assert overview["scheduled_reminders_count"] == 1

    report = client.get("/api/analytics/productivity?days=7", headers=h).json()
    assert report["completed_today"] == 1
    assert len(report["daily_trends"]) == 7

    assert client.delete(f"/api/reminders/{rem_id}", headers=h).status_code == 204
