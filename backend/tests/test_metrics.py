"""Saving, summing up and clearing latency measurements."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlmodel import select

from app import db, metrics
from app.config import settings
from app.llm import get_llms
from app.main import app
from app.models import Metric
from app.routers import metrics as router

pytestmark = pytest.mark.usefixtures("database")

client = TestClient(app)

TURN = {
    "platform": "web",
    "mode": "standard",
    "voice_to_voice_ms": 1800,
    "end_of_turn_ms": 700,
    "llm_ttft_ms": 500,
    "tts_ttfb_ms": 350,
    "response_ms": 900,
    "llm_provider": "groq",
    "llm_model": "groq-model",
    "fallback_used": True,
}


@pytest.fixture(autouse=True)
def fresh(fake_llm):
    for limit in (router.save_limit, router.read_limit, router.clear_limit):
        limit.recent.clear()
    llms = {name: fake_llm(name) for name in ("gemini", "groq")}
    app.dependency_overrides[get_llms] = lambda: llms


def saved():
    with db.open_session() as session:
        return list(session.exec(select(Metric)))


def add(waits, **changes):
    for wait in waits:
        metrics.save(metrics.NewMetric(**TURN | {"voice_to_voice_ms": wait} | changes))


# --- Saving -----------------------------------------------------------------


def test_a_turn_is_saved():
    assert client.post("/api/metrics", json=TURN).status_code == 204

    [turn] = saved()
    assert turn.model_dump(exclude={"id", "created_at"}) == TURN


def test_a_turn_that_started_with_a_ready_made_phrase_is_saved():
    assert client.post("/api/metrics", json=TURN | {"tts_ttfb_ms": None}).status_code == 204


@pytest.mark.parametrize(
    "change",
    [
        {"platform": "phone"},
        {"mode": "fast"},
        {"voice_to_voice_ms": -1},
        {"voice_to_voice_ms": 60_001},
        {"voice_to_voice_ms": "1800"},
        {"voice_to_voice_ms": 1800.5},
        {"voice_to_voice_ms": None},
        {"end_of_turn_ms": -1},
        {"tts_ttfb_ms": 60_001},
        {"voice_to_voice_ms": 899},  # shorter than the server's response
        {"llm_ttft_ms": 901},  # longer than the response it is part of
        {"llm_provider": "openai", "llm_model": "openai-model"},  # not set up
        {"llm_model": "buy cheap watches"},
        {"llm_model": "gemini-model"},  # belongs to another provider
        {"fallback_used": "yes"},
        {"transcript": "my number is 98765"},
    ],
)
def test_impossible_or_unknown_values_are_refused(change):
    assert client.post("/api/metrics", json=TURN | change).status_code == 422
    assert saved() == []


# --- The summary ------------------------------------------------------------


def test_no_turns_gives_no_numbers():
    nothing = {"end_of_turn_ms": None, "llm_ttft_ms": None, "tts_ttfb_ms": None}

    assert client.get("/api/metrics").json() == {
        "modes": [
            {
                "mode": mode,
                "turns": 0,
                "fallback_turns": 0,
                "median_ms": None,
                "p90_ms": None,
                "stages": nothing,
            }
            for mode in ("standard", "low")
        ],
        "recent": [],
    }


def test_each_mode_has_its_own_numbers():
    add(range(1000, 2000, 100))  # 1000, 1100, ... 1900
    add([1200, 5000, 1300], mode="low", end_of_turn_ms=400, fallback_used=False)
    standard, low = client.get("/api/metrics").json()["modes"]

    assert (standard["mode"], standard["turns"], standard["fallback_turns"]) == ("standard", 10, 10)
    assert (standard["median_ms"], standard["p90_ms"]) == (1450, 1800)
    assert (low["mode"], low["turns"], low["fallback_turns"]) == ("low", 3, 0)
    assert (low["median_ms"], low["p90_ms"]) == (1300, 5000)
    assert standard["stages"]["end_of_turn_ms"] == 700
    assert low["stages"]["end_of_turn_ms"] == 400


@pytest.mark.parametrize(
    ("count", "expected"), [(1, 1), (2, 2), (9, 9), (10, 9), (11, 10), (20, 18), (100, 90)]
)
def test_nine_out_of_ten_turns_stay_within_p90(count, expected):
    assert metrics.p90(list(range(count, 0, -1))) == expected


def test_ready_made_phrases_do_not_count_for_the_voice():
    add([1800, 1800], tts_ttfb_ms=None)
    add([1800], tts_ttfb_ms=300)

    assert client.get("/api/metrics").json()["modes"][0]["stages"]["tts_ttfb_ms"] == 300


@pytest.mark.parametrize(
    ("answers", "waits"), [("all", [2000, 1000]), ("preferred", [1000]), ("fallback", [2000])]
)
def test_backup_answers_can_be_shown_separately(answers, waits):
    add([1000], fallback_used=False)
    add([2000], fallback_used=True)
    got = client.get("/api/metrics", params={"answers": answers}).json()

    assert [turn["voice_to_voice_ms"] for turn in got["recent"]] == waits
    assert got["modes"][0]["turns"] == len(waits)


def test_unknown_choice_is_refused():
    assert client.get("/api/metrics?answers=best").status_code == 422


def test_recent_turns_are_newest_first_and_limited():
    for number in range(25):
        add([1000 + number], mode="low" if number % 2 else "standard")
    turns = client.get("/api/metrics").json()["recent"]

    assert [turn["voice_to_voice_ms"] for turn in turns] == list(range(1024, 1004, -1))
    assert datetime.fromisoformat(turns[0]["created_at"]).utcoffset() is not None


def test_only_the_newest_turns_count(monkeypatch):
    monkeypatch.setattr(metrics, "MAX_TURNS", 3)
    add([9000, 9000, 1000, 1100, 1200])

    standard = client.get("/api/metrics").json()["modes"][0]
    assert (standard["turns"], standard["median_ms"]) == (3, 1100)


# --- Clearing ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("token", "headers", "status"),
    [
        ("", {}, 403),
        ("", {"Authorization": "Bearer "}, 403),
        ("right", {}, 401),
        ("right", {"Authorization": "Bearer wrong"}, 401),
        ("right", {"Authorization": "Bearer é".encode()}, 401),
        ("right", {"Authorization": "Basic right"}, 401),
    ],
)
def test_only_the_admin_can_clear(monkeypatch, token, headers, status):
    monkeypatch.setattr(settings, "admin_token", SecretStr(token))
    add([1000])

    assert client.delete("/api/metrics", headers=headers).status_code == status
    assert len(saved()) == 1


def test_the_admin_can_clear(monkeypatch):
    monkeypatch.setattr(settings, "admin_token", SecretStr("right"))
    add([1000, 2000])

    response = client.delete("/api/metrics", headers={"Authorization": "Bearer right"})
    assert response.status_code == 204
    assert saved() == []


# --- Limits -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "limit", "options"),
    [("POST", 30, {"json": TURN}), ("GET", 60, {}), ("DELETE", 5, {})],
)
def test_too_many_requests_are_refused(method, limit, options):
    statuses = [client.request(method, "/api/metrics", **options).status_code for _ in range(limit + 1)]

    assert 429 not in statuses[:-1]
    assert statuses[-1] == 429
