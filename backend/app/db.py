"""Database connection. The same code runs on SQLite and PostgreSQL."""

from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine

from app import models  # noqa: F401  (tells SQLModel which tables exist)
from app.config import settings

SQLITE_BUSY_TIMEOUT_SECONDS = 5


def make_engine(url: str) -> Engine:
    connect_args = {}
    if url.startswith("sqlite"):
        # SQLite allows one writer at a time. A second one waits its turn
        # instead of failing with "database is locked".
        connect_args["timeout"] = SQLITE_BUSY_TIMEOUT_SECONDS
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)

    # hide_parameters keeps names and phone numbers out of error logs
    return create_engine(
        url, connect_args=connect_args, hide_parameters=True, pool_pre_ping=True
    )


engine = make_engine(settings.database_url)


def create_tables() -> None:
    SQLModel.metadata.create_all(engine)


def open_session() -> Session:
    return Session(engine)
