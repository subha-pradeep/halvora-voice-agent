from datetime import datetime

import pytest

from app import db, tools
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
