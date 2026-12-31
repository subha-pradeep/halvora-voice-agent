import pytest
from fastapi.testclient import TestClient

from app import security
from app.config import settings
from app.main import app
from app.routers.agent import search_limit
from app.security import RateLimiter

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_limit():
    search_limit.recent.clear()
    yield
    search_limit.recent.clear()


@pytest.fixture
def seconds(monkeypatch):
    """A clock the test can move forward."""
    clock = {"now": 1000.0}
    monkeypatch.setattr(security.time, "monotonic", lambda: clock["now"])
    return clock


def test_search_returns_results_with_a_link():
    response = client.get("/api/kb/search", params={"q": "honeymoon"})

    assert response.status_code == 200
    best = response.json()["results"][0]
    assert best["title"].startswith("Lakeside Honeymoon")
    assert (best["source"], best["path"]) == ("Packages", "/#packages")


def test_search_with_no_match_is_not_an_error():
    response = client.get("/api/kb/search", params={"q": "helicopter"})

    assert (response.status_code, response.json()) == (200, {"results": []})


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "x" * 201}])
def test_bad_searches_are_refused(params):
    assert client.get("/api/kb/search", params=params).status_code == 422


def test_too_many_searches_get_a_429():
    headers = {"Origin": settings.public_base_url}
    for _ in range(30):
        assert client.get("/api/kb/search", params={"q": "pool"}).status_code == 200
    response = client.get("/api/kb/search", params={"q": "pool"}, headers=headers)

    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert response.headers["Access-Control-Allow-Origin"] == settings.public_base_url
    assert client.get("/api/site/faqs").status_code == 200


def test_limit_ends_when_the_time_has_passed(seconds):
    limit = RateLimiter(max_requests=2, seconds=60)
    assert limit.seconds_to_wait("a") == 0
    seconds["now"] += 20
    assert limit.seconds_to_wait("a") == 0
    assert limit.seconds_to_wait("a") == 40

    seconds["now"] += 40
    assert limit.seconds_to_wait("a") == 0
    assert limit.seconds_to_wait("a") == 20


def test_each_visitor_has_their_own_limit(seconds):
    limit = RateLimiter(max_requests=1, seconds=60)

    assert [limit.seconds_to_wait(who) for who in "aab"] == [0, 60, 0]


def test_old_visitors_are_forgotten(seconds):
    limit = RateLimiter(max_requests=5, seconds=60)
    for number in range(100):
        limit.seconds_to_wait(f"visitor-{number}")
    seconds["now"] += 61
    limit.seconds_to_wait("new")

    assert list(limit.recent) == ["new"]
