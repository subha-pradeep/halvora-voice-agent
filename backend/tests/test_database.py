import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app import db
from app.config import Settings
from app.main import app


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://", "postgresql+psycopg://"])
def test_postgres_addresses_get_the_right_driver(prefix):
    settings = Settings(database_url=f"{prefix}user:pass@host/halvora")

    assert settings.database_url == "postgresql+psycopg://user:pass@host/halvora"


def test_tables_are_created_when_the_app_starts(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{tmp_path}/new-folder/start.db")
    monkeypatch.setattr(db, "engine", engine)

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200

    assert set(inspect(engine).get_table_names()) == {
        "booking",
        "callbackrequest",
        "metric",
        "roomnight",
    }
    engine.dispose()
