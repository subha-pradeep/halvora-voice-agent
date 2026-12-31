import pytest
from fastapi.testclient import TestClient

from app import sessions as sessions_module
from app.llm import LLMError, ToolCall, get_llms
from app.main import app
from app.routers import agent
from app.sessions import MAX_HISTORY_TURNS, ChatSession, SessionStore, Turn

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_start(monkeypatch):
    monkeypatch.setattr(agent, "sessions", SessionStore())
    agent.chat_limit.recent.clear()
    yield
    agent.chat_limit.recent.clear()


@pytest.fixture
def aria(fake_llm):
    """Prepares the answers of one fake provider."""

    def prepare(*answers):
        llm = fake_llm("gemini", *answers)
        app.dependency_overrides[get_llms] = lambda: {"gemini": llm}
        return llm

    return prepare


def say(message, **extra):
    return client.post("/api/chat", json={"message": message} | extra)


def test_a_chat_continues_with_its_session_id(aria):
    llm = aria(["Hello!"], ["Yes, in Goa."])
    first = say("Hi").json()
    second = say("Is there a pool?", session_id=first["session_id"]).json()

    assert (first["reply"], second["reply"]) == ("Hello!", "Yes, in Goa.")
    assert first["session_id"] == second["session_id"]
    assert "Aria: Hello!" in llm.prompts[1].user
    assert (first["provider"], first["model"], first["fallback_used"]) == ("gemini", "gemini-model", False)


def test_visitors_cannot_choose_a_session_id(aria):
    llm = aria(["Hello!"], ["Hello!"])
    first = say("My name is Asha", session_id="1234").json()
    second = say("Who am I?", session_id="1234").json()

    assert len({"1234", first["session_id"], second["session_id"]}) == 3
    assert "Asha" not in llm.prompts[1].user


def test_reply_lists_tools_but_not_their_details(aria):
    aria([ToolCall("1", "search_hotel_info", {"query": "spa"}), ToolCall("2", "nope", {})], ["Munnar."])

    assert say("Where is the spa?").json()["tools"] == [
        {"name": "search_hotel_info", "ok": True},
        {"name": "nope", "ok": False},
    ]


def test_clear_error_when_no_model_can_answer(aria):
    aria([LLMError("status 429")], ["Hello!"])
    response = say("Hi")

    assert response.status_code == 503
    assert response.json() == {"detail": "Aria is busy right now. Please try again in a minute"}
    [session] = agent.sessions.sessions.values()
    assert not session.busy


def test_clear_error_when_no_keys_are_set():
    assert say("Hi").status_code == 503


@pytest.mark.parametrize("body", [{}, {"message": "  "}, {"message": "x" * 1001}, {"message": "Hi", "profile": "x"}])
def test_bad_requests_are_refused(body):
    assert client.post("/api/chat", json=body).status_code == 422


def test_one_message_at_a_time(aria):
    aria(["Hello!"])
    session_id = say("Hi").json()["session_id"]
    agent.sessions.sessions[session_id].busy = True

    assert say("Hello?", session_id=session_id).status_code == 409


def test_too_many_messages_get_a_429(aria):
    aria(*[["Hello!"]] * 10)

    assert [say("Hi").status_code for _ in range(11)] == [200] * 10 + [429]


# --- Keeping conversations in memory ----------------------------------------


def test_quiet_conversations_are_forgotten(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(sessions_module.time, "monotonic", lambda: clock["now"])
    store = SessionStore(idle_seconds=60)
    session_id, _ = store.open(None, "ip")

    clock["now"] += 59
    assert store.open(session_id, "ip")[0] == session_id
    clock["now"] += 61
    assert store.open(session_id, "ip")[0] != session_id
    assert len(store.sessions) == 1


def test_oldest_conversation_goes_when_memory_is_full(monkeypatch):
    clock = iter(range(1000, 2000))
    monkeypatch.setattr(sessions_module.time, "monotonic", lambda: next(clock))
    store = SessionStore(max_sessions=2)
    a, b = store.open(None, "ip")[0], store.open(None, "ip")[0]
    store.open(a, "ip")
    c = store.open(None, "ip")[0]

    assert set(store.sessions) == {a, c}
    assert b not in store.sessions


def test_history_has_a_limit():
    session = ChatSession()
    for number in range(MAX_HISTORY_TURNS + 5):
        session.remember(Turn(str(number)))

    assert len(session.history) == MAX_HISTORY_TURNS
    assert session.history[-1].guest == str(MAX_HISTORY_TURNS + 4)
