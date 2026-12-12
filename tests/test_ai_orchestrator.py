"""Tests for Central AI Orchestrator, tool calling, destructive action confirmation, and chat sessions."""

from types import SimpleNamespace

from backend.ai import orchestrator
from backend.database import SessionLocal
from backend.models.user import User
from backend.schemas.chat import ChatRequest
from tests.conftest import register_and_login


class FakeFunctionCall:
    def __init__(self, name: str, args: dict):
        self.name = name
        self.args = args


class ScriptedGeminiClient:
    """Deterministic scripted Gemini client simulating multi-turn tool calling."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = []

    def generate_with_tools(self, contents, *, system_instruction, function_declarations, temperature=0.2):
        self.calls.append({"contents": contents, "system_instruction": system_instruction})
        if not self.turns:
            return SimpleNamespace(function_calls=[], text="Done.")
        return self.turns.pop(0)


def test_ai_tool_calling_task_memory_and_confirmation_flow(client):
    user_data = register_and_login(client, "aiuser", "aiuser@example.com")
    h = user_data["headers"]

    db = SessionLocal()
    try:
        user = db.get(User, user_data["user"]["id"])

        # 1. AI creates a task and saves a memory via tool calls
        fake_ai = ScriptedGeminiClient(
            turns=[
                SimpleNamespace(
                    function_calls=[
                        FakeFunctionCall(
                            "create_task",
                            {"title": "Prepare Python Demo", "priority": "high", "category": "work"},
                        ),
                        FakeFunctionCall(
                            "save_memory",
                            {"content": "Prefers Python for backend work", "category": "preference", "importance": 8},
                        ),
                    ],
                    text="",
                ),
                SimpleNamespace(
                    function_calls=[],
                    text="I created the high-priority task 'Prepare Python Demo' and saved your Python preference.",
                ),
            ]
        )

        resp = orchestrator.run_chat_turn(
            db,
            user,
            ChatRequest(message="Create a high priority task Prepare Python Demo and remember I prefer Python"),
            gemini_client=fake_ai,
        )
        assert resp.intent == "tasks"
        assert len(resp.tool_executions) == 2
        assert all(t.status == "success" for t in resp.tool_executions)
        assert "Prepare Python Demo" in resp.reply
        conv_id = resp.conversation_id
    finally:
        db.close()

    # Verify task & memory actually persisted in DB via API
    tasks = client.get("/api/tasks", headers=h).json()
    assert len(tasks) == 1
    task_id = tasks[0]["id"]
    assert tasks[0]["title"] == "Prepare Python Demo"

    memories = client.get("/api/memory", headers=h).json()
    assert len(memories) == 1
    assert "Python" in memories[0]["content"]

    # 2. Destructive action (`delete_task`) must require explicit confirmation first
    db = SessionLocal()
    try:
        user = db.get(User, user_data["user"]["id"])
        fake_delete_ai = ScriptedGeminiClient(
            turns=[
                SimpleNamespace(
                    function_calls=[FakeFunctionCall("delete_task", {"task_id": task_id})],
                    text="",
                ),
                SimpleNamespace(
                    function_calls=[],
                    text="Please confirm that you want to delete task 'Prepare Python Demo'.",
                ),
            ]
        )
        del_resp = orchestrator.run_chat_turn(
            db,
            user,
            ChatRequest(message=f"Delete task {task_id}", conversation_id=conv_id),
            gemini_client=fake_delete_ai,
        )
        assert len(del_resp.pending_confirmations) == 1
        conf_id = del_resp.pending_confirmations[0].confirmation_id
    finally:
        db.close()

    # Task must STILL exist before confirmation
    assert len(client.get("/api/tasks", headers=h).json()) == 1

    # Confirm via REST API
    confirm_res = client.post(
        "/api/chat/confirm",
        json={"confirmation_id": conf_id, "approved": True},
        headers=h,
    )
    assert confirm_res.status_code == 200
    assert "Confirmed and completed" in confirm_res.json()["reply"]

    # Now task is deleted
    assert client.get("/api/tasks", headers=h).json() == []

    # 3. Conversation history and search endpoints work
    convs = client.get("/api/chat/conversations?search=Python", headers=h).json()
    assert len(convs) == 1
    hist = client.get(f"/api/chat/history/{conv_id}", headers=h).json()
    assert len(hist) >= 4

    assert client.delete(f"/api/chat/conversations/{conv_id}", headers=h).status_code == 204
    assert client.get("/api/chat/conversations", headers=h).json() == []


def test_long_conversation_always_ends_with_user_turn(client):
    """Regression test: >20 messages must keep the latest messages and always end on a user turn."""
    user_data = register_and_login(client, "longchat", "longchat@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, user_data["user"]["id"])
        conv_id = None
        for i in range(12):  # 24 messages total (> limit=20)
            fake_ai = ScriptedGeminiClient(
                turns=[SimpleNamespace(function_calls=[], text=f"Reply {i}")]
            )
            resp = orchestrator.run_chat_turn(
                db,
                user,
                ChatRequest(message=f"Turn {i}", conversation_id=conv_id),
                gemini_client=fake_ai,
            )
            conv_id = resp.conversation_id
            sent_contents = fake_ai.calls[0]["contents"]
            assert sent_contents[-1].role == "user"
            assert sent_contents[-1].parts[0].text == f"Turn {i}"
    finally:
        db.close()
