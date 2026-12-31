"""Endpoints for Aria, and for searching what she knows."""

import asyncio
import contextlib
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket
from pydantic import BaseModel, StringConstraints

from app import brain, kb
from app.config import PROFILES, settings
from app.llm import LLM, LLMError, get_llms
from app.pipelines.cascade import MAX_CONVERSATION_SECONDS, CascadeSession, read_message
from app.security import RateLimiter, TalkSlots
from app.sessions import ChatSession, SessionStore

router = APIRouter(prefix="/api", tags=["agent"])
live_router = APIRouter(prefix="/ws")

search_limit = RateLimiter(max_requests=30, seconds=60)
chat_limit = RateLimiter(max_requests=10, seconds=60)
sessions = SessionStore()
talk_slots = TalkSlots(per_visitor=2)

START_SECONDS = 10  # how long we wait for the browser's "start"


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


# --- Live conversations -----------------------------------------------------


class Mode(BaseModel):
    id: str
    name: str
    description: str
    enabled: bool


class PublicConfig(BaseModel):
    modes: list[Mode]
    max_minutes: int


@router.get("/config")
async def get_config(llms: Annotated[dict[str, LLM], Depends(get_llms)]) -> PublicConfig:
    """What the website needs to know. Never contains keys."""
    enabled = bool(llms) and bool(settings.deepgram_api_key.get_secret_value())
    return PublicConfig(
        modes=[
            Mode(
                id="standard",
                name="Standard",
                description="Waits a little longer before answering, with fuller answers.",
                enabled=enabled,
            ),
            Mode(
                id="low",
                name="Low latency",
                description="Answers sooner, in fewer words.",
                enabled=enabled,
            ),
        ],
        max_minutes=MAX_CONVERSATION_SECONDS // 60,
    )


@live_router.websocket("/talk")
async def talk(
    browser: WebSocket,
    llms: Annotated[dict[str, LLM], Depends(get_llms)],
    profile: Literal["standard", "low"] = "standard",
) -> None:
    # CORS doesn't cover WebSockets, so we check for ourselves that the
    # connection comes from a page of our own website.
    if browser.headers.get("origin") != settings.public_base_url:
        await browser.close()
        return
    await browser.accept()

    visitor = browser.client.host if browser.client else "unknown"
    with talk_slots.take(visitor, settings.max_sessions) as free:
        if not free:
            message = "Aria is talking to other guests. Please try again in a few minutes."
            await browser.send_json({"type": "error", "code": "busy", "message": message})
        elif await browser_started(browser):
            session = ChatSession(ip=visitor)
            await CascadeSession(browser, PROFILES[profile], llms, session).run()
    with contextlib.suppress(RuntimeError):  # the browser may have closed it already
        await browser.close()


async def browser_started(browser: WebSocket) -> bool:
    """Waits for the browser to say that its microphone and speaker are ready."""
    try:
        async with asyncio.timeout(START_SECONDS):
            message = await browser.receive()
    except TimeoutError:
        return False
    return read_message(message.get("text")).get("type") == "start"
