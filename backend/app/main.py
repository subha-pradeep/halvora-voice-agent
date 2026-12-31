"""Creates the FastAPI app."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import site
from app.security import BodySizeLimitMiddleware

app = FastAPI(title="Halvora API")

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


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Tell the hosting service that the app is running."""
    return {"status": "ok"}
