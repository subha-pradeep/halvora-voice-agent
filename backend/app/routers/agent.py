"""Endpoints for Aria, and for searching what she knows."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, StringConstraints

from app import brain, kb
from app.config import PROFILES
from app.llm import LLM, LLMError, get_llms
from app.security import RateLimiter
from app.sessions import SessionStore

router = APIRouter(prefix="/api", tags=["agent"])

search_limit = RateLimiter(max_requests=30, seconds=60)
chat_limit = RateLimiter(max_requests=10, seconds=60)
sessions = SessionStore()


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


class ChatRequest(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    session_id: str | None = None  # leave it out to start a conversation
    profile: Literal["standard", "low"] = "standard"


class ToolResult(BaseModel):
    name: str
    ok: bool


class ChatReply(BaseModel):
    session_id: str
    reply: str
    tools: list[ToolResult]
    provider: str
    model: str
    fallback_used: bool


@router.post("/chat", dependencies=[Depends(chat_limit)])
async def chat(
    body: ChatRequest, request: Request, llms: Annotated[dict[str, LLM], Depends(get_llms)]
) -> ChatReply:
    ip = request.client.host if request.client else "unknown"
    session_id, session = sessions.open(body.session_id, ip)
    if session.busy:
        raise HTTPException(409, "Aria is still answering your last message")

    reply, tools, finished = "", [], None
    session.busy = True
    try:
        async for event in brain.respond(session, body.message, PROFILES[body.profile], llms):
            if isinstance(event, brain.Text):
                reply += event.text
            elif isinstance(event, brain.ToolUsed):
                tools.append(ToolResult(name=event.name, ok="error" not in event.result))
            else:
                finished = event
    except LLMError:
        raise HTTPException(503, "Aria is busy right now. Please try again in a minute") from None
    finally:
        session.busy = False

    return ChatReply(
        session_id=session_id,
        reply=reply.strip(),
        tools=tools,
        provider=finished.provider,
        model=finished.model,
        fallback_used=finished.fallback_used,
    )
