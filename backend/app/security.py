"""Limits on the size and number of requests."""

import math
import time
from collections import Counter, deque
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 64 * 1024


class RateLimiter:
    """Lets each visitor make `max_requests` in any `seconds`. Then sends a 429.

    The counts are kept in memory, so this only works with one server process.
    """

    def __init__(self, max_requests: int, seconds: int) -> None:
        self.max_requests = max_requests
        self.seconds = seconds
        self.recent: dict[str, deque[float]] = {}  # visitor -> times of requests
        self.next_cleanup = 0.0

    async def __call__(self, request: Request) -> None:
        """Used as a FastAPI dependency."""
        wait = self.seconds_to_wait(request.client.host if request.client else "unknown")
        if wait:
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please try again in a minute",
                headers={"Retry-After": str(wait)},
            )

    def seconds_to_wait(self, visitor: str) -> int:
        """Counts one request. Returns 0 if it is allowed."""
        now = time.monotonic()
        self._forget_old_visitors(now)

        times = self.recent.setdefault(visitor, deque())
        while times and times[0] <= now - self.seconds:
            times.popleft()
        if len(times) >= self.max_requests:
            return math.ceil(times[0] + self.seconds - now)
        times.append(now)
        return 0

    def _forget_old_visitors(self, now: float) -> None:
        # Without this, the dictionary would grow for as long as the app runs
        if now < self.next_cleanup:
            return
        self.next_cleanup = now + self.seconds
        cutoff = now - self.seconds
        self.recent = {who: times for who, times in self.recent.items() if times[-1] > cutoff}


class TalkSlots:
    """Limits how many live conversations run at once, in all and per visitor."""

    def __init__(self, per_visitor: int) -> None:
        self.per_visitor = per_visitor
        self.active: Counter[str] = Counter()

    @contextmanager
    def take(self, visitor: str, max_total: int) -> Iterator[bool]:
        """Gives True if there is room, and frees the place at the end."""
        if self.active.total() >= max_total or self.active[visitor] >= self.per_visitor:
            yield False
            return
        self.active[visitor] += 1
        try:
            yield True
        finally:
            self.active[visitor] -= 1
            self.active += Counter()  # drops visitors with none left


class BodySizeLimitMiddleware:
    """Reject HTTP requests whose body is larger than max_bytes."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Quick check: refuse straight away if the client admits it's too big.
        headers = dict(scope["headers"])
        declared = headers.get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            await self._reject(scope, receive, send)
            return

        # A client can leave the size out, so count the real bytes as well.
        messages: list[Message] = []
        total = 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            total += len(message.get("body", b""))
            if total > self.max_bytes:
                await self._reject(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        # We have already read the body, so hand it on to the app again.
        async def replay() -> Message:
            if messages:
                return messages.pop(0)
            return await receive()

        await self.app(scope, replay, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse({"detail": "Request body too large"}, status_code=413)
        await response(scope, receive, send)
