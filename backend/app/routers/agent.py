"""Endpoints for Aria, and for searching what she knows."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app import kb
from app.security import RateLimiter

router = APIRouter(prefix="/api", tags=["agent"])

search_limit = RateLimiter(max_requests=30, seconds=60)


class SearchResult(BaseModel):
    title: str
    text: str
    source: str
    path: str


class SearchResults(BaseModel):
    results: list[SearchResult]


@router.get("/kb/search", dependencies=[Depends(search_limit)])
async def search_knowledge_base(
    q: Annotated[str, Query(min_length=1, max_length=kb.MAX_QUERY_LENGTH)],
) -> SearchResults:
    return SearchResults(results=[SearchResult(**vars(chunk)) for chunk in kb.search(q)])
