from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.config import Settings, settings
from app.main import app
from app.security import MAX_BODY_BYTES, BodySizeLimitMiddleware

client = TestClient(app)

# A tiny app with a 10-byte limit, to check that bodies arrive unchanged.
echo_app = FastAPI()
echo_app.add_middleware(BodySizeLimitMiddleware, max_bytes=10)


@echo_app.post("/echo")
async def echo(request: Request) -> dict[str, str]:
    return {"body": (await request.body()).decode()}


echo_client = TestClient(echo_app)


def in_chunks(*chunks: bytes):
    """Send a body in pieces, which leaves out the Content-Length header."""
    yield from chunks


def test_body_over_the_limit_is_rejected():
    response = client.post("/healthz", content=b"x" * (MAX_BODY_BYTES + 1))

    assert response.status_code == 413
    assert response.json() == {"detail": "Request body too large"}


def test_body_exactly_at_the_limit_reaches_the_app():
    response = echo_client.post("/echo", content=b"0123456789")

    assert response.status_code == 200
    assert response.json() == {"body": "0123456789"}


def test_chunked_body_over_the_limit_is_rejected():
    response = echo_client.post("/echo", content=in_chunks(b"012345", b"67890"))

    assert "content-length" not in response.request.headers
    assert response.status_code == 413


def test_chunked_body_under_the_limit_arrives_complete():
    response = echo_client.post("/echo", content=in_chunks(b"01234", b"567"))

    assert response.status_code == 200
    assert response.json() == {"body": "01234567"}


def test_our_own_site_is_allowed_by_cors():
    origin = settings.public_base_url
    response = client.get("/healthz", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin


def test_other_sites_are_not_allowed_by_cors():
    response = client.get("/healthz", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers


def test_too_large_error_still_has_cors_headers():
    origin = settings.public_base_url
    response = client.post(
        "/healthz",
        content=b"x" * (MAX_BODY_BYTES + 1),
        headers={"Origin": origin},
    )

    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == origin


def test_trailing_slash_is_removed_from_the_site_address():
    assert Settings(public_base_url="https://a.example/").public_base_url == "https://a.example"
