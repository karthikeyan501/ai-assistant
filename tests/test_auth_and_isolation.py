"""Tests for registration, login, JWT authentication, and cross-user isolation."""

from tests.conftest import register_and_login


def test_register_login_and_me(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "alice",
            "email": "alice@example.com",
            "password": "Password123!",
            "full_name": "Alice Doe",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    assert reg.json()["user"]["username"] == "alice"

    # Protected route works with token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Login by username or email works
    login_res = client.post(
        "/api/auth/login",
        json={"identifier": "alice@example.com", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"identifier": "alice", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Unauthenticated request rejected
    unauth = client.get("/api/tasks")
    assert unauth.status_code == 401


def test_cross_user_data_isolation(client):
    alice = register_and_login(client, "alice_iso", "alice_iso@example.com")
    bob = register_and_login(client, "bob_iso", "bob_iso@example.com")

    # Alice creates task, event, note, memory, reminder
    t = client.post("/api/tasks", json={"title": "Alice Secret Task"}, headers=alice["headers"]).json()
    e = client.post(
        "/api/calendar/events",
        json={
            "title": "Alice Private Meeting",
            "start_time": "2026-12-20T10:00:00Z",
            "end_time": "2026-12-20T11:00:00Z",
        },
        headers=alice["headers"],
    ).json()["event"]
    n = client.post(
        "/api/notes", json={"title": "Alice Note", "content": "Secret note content"}, headers=alice["headers"]
    ).json()
    m = client.post(
        "/api/memory", json={"content": "Alice prefers dark roast coffee"}, headers=alice["headers"]
    ).json()
    r = client.post(
        "/api/reminders",
        json={"title": "Alice Reminder", "remind_at": "2026-12-25T09:00:00Z"},
        headers=alice["headers"],
    ).json()

    # Bob cannot list or mutate any of Alice's records
    assert client.get("/api/tasks", headers=bob["headers"]).json() == []
    assert client.put(f"/api/tasks/{t['id']}", json={"title": "Hacked"}, headers=bob["headers"]).status_code == 404
    assert client.delete(f"/api/tasks/{t['id']}", headers=bob["headers"]).status_code == 404

    assert client.get("/api/calendar/events", headers=bob["headers"]).json() == []
    assert client.delete(f"/api/calendar/events/{e['id']}", headers=bob["headers"]).status_code == 404

    assert client.get("/api/notes", headers=bob["headers"]).json() == []
    assert client.delete(f"/api/notes/{n['id']}", headers=bob["headers"]).status_code == 404

    assert client.get("/api/memory", headers=bob["headers"]).json() == []
    assert client.delete(f"/api/memory/{m['id']}", headers=bob["headers"]).status_code == 404

    assert client.get("/api/reminders", headers=bob["headers"]).json() == []
    assert client.delete(f"/api/reminders/{r['id']}", headers=bob["headers"]).status_code == 404
