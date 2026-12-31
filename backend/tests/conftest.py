import asyncio
from datetime import datetime

import pytest

from app import brain, db, deepgram, tools
from app.llm import get_llms
from app.main import app
from app.pricing import INDIA
from app.sessions import ChatSession


class Clock:
    """A clock the tests can set. It starts on 10 January 2027 at 10 am."""

    def __init__(self) -> None:
        self.now = datetime(2027, 1, 10, 10, 0, tzinfo=INDIA)


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(tools, "now_in_india", lambda: clock.now)
    monkeypatch.setattr(brain, "now_in_india", lambda: clock.now)
    return clock


@pytest.fixture
def database(tmp_path, monkeypatch):
    """A new, empty database file for each test."""
    engine = db.make_engine(f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setattr(db, "engine", engine)
    db.create_tables()
    yield engine
    engine.dispose()


@pytest.fixture
def session():
    session = ChatSession(ip="203.0.113.7")
    session.start_turn()
    return session


@pytest.fixture(autouse=True)
def no_real_services(monkeypatch):
    """Your .env may hold real keys, so make sure no test can ever use them."""
    app.dependency_overrides[get_llms] = lambda: {}
    monkeypatch.setattr(deepgram, "DEEPGRAM_URL", "ws://127.0.0.1:1/v1")
    yield
    app.dependency_overrides.clear()


class FakeLLM:
    """Plays back prepared answers, one for each time it is asked."""

    def __init__(self, provider, *answers):
        self.provider = provider
        self.model = f"{provider}-model"
        self.answers = list(answers)
        self.prompts = []

    async def stream(self, prompt):
        self.prompts.append(prompt)
        for event in self.answers.pop(0):
            if isinstance(event, Exception):
                raise event
            if event == "SILENCE":
                await asyncio.sleep(60)
            yield event


@pytest.fixture
def fake_llm():
    return FakeLLM
