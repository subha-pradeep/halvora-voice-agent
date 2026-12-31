"""Creates the FastAPI app."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import db
from app.config import settings
from app.routers import agent, metrics, site
from app.security import BodySizeLimitMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once when the server starts, before the first request."""
    db.create_tables()
    yield


app = FastAPI(title="Halvora API", lifespan=lifespan)

# The last middleware added runs first. CORS goes last so that its headers
# are also on error responses, and the browser can read them.
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.public_base_url],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(site.router)
app.include_router(agent.router)
app.include_router(agent.live_router)
app.include_router(metrics.router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Tell the hosting service that the app is running."""
    return {"status": "ok"}
