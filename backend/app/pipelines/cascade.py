"""One live conversation: ears -> brain -> voice, all running at the same time."""

import asyncio
import json
import logging
import time
from collections.abc import Mapping
from contextlib import aclosing
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from app import brain
from app.config import Profile
from app.deepgram import (
    MIC_SAMPLE_RATE,
    DeepgramError,
    Final,
    Interim,
    SpeechToText,
    Spoken,
    TextToSpeech,
)
from app.llm import LLM, LLMError
from app.sessions import ChatSession, Turn

logger = logging.getLogger(__name__)

MAX_CONVERSATION_SECONDS = 15 * 60
MIC_BYTES_PER_SECOND = MIC_SAMPLE_RATE * 2

# How far ahead of real time the microphone may run. A real one never does,
# but someone could send hours of sound at once and use up our credit.
MAX_SECONDS_AHEAD = 5

GREETING = "Hello, I'm Aria, from Halvora. How can I help you today?"
FILLER = "Let me check that."
APOLOGY = "Sorry, I'm having trouble answering right now. Please try again in a moment."

PROBLEMS = {
    "speech": "Aria can't hear or speak right now. Please try again in a minute.",
    "time_limit": "This conversation has reached its 15-minute limit.",
    "too_fast": "The sound arrived faster than real time.",
}


class ConversationEnded(Exception):
    """Ends the conversation. `code` is one of PROBLEMS, or None if all is well."""

    def __init__(self, code: str | None = None) -> None:
        super().__init__(code)
        self.code = code


class CascadeSession:
    def __init__(
        self, browser: WebSocket, profile: Profile, llms: Mapping[str, LLM], session: ChatSession
    ) -> None:
        self.browser = browser
        self.profile = profile
        self.llms = llms
        self.session = session
        self.ears = SpeechToText(pause_ms=profile.pause_ms)
        self.voice = TextToSpeech(sample_rate=profile.voice_sample_rate)
        self.answer_task: asyncio.Task[None] | None = None
        self.playing_until = 0.0  # when the browser will have played all our sound
        self.timing: dict[str, Any] = {}

    async def run(self) -> None:
        """Runs until the guest leaves, the time is up or something breaks."""
        code = None
        try:
            async with self.ears, self.voice:
                await self.tell("ready", sample_rate=self.profile.voice_sample_rate)
                self.session.remember(Turn(guest="(starts the conversation)", aria=GREETING))
                await self.say(GREETING)
                await self.run_until_first_ends(
                    self.listen_to_browser(), self.listen_to_guest(), self.play_voice()
                )
        except ConversationEnded as ended:
            code = ended.code
        except DeepgramError as error:
            logger.warning("Speech failed: %s", error)
            code = "speech"
        except WebSocketDisconnect:
            return
        if code:
            await self.tell("error", code=code, message=PROBLEMS[code])

    async def run_until_first_ends(self, *jobs: Any) -> None:
        tasks = [asyncio.create_task(job) for job in jobs]
        try:
            done, _ = await asyncio.wait(
                tasks, timeout=MAX_CONVERSATION_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
            if not done:
                raise ConversationEnded("time_limit")
            for task in done:
                task.result()  # raises whatever ended it
        finally:
            if self.answer_task:
                tasks.append(self.answer_task)
            await stop(*tasks)

    async def tell(self, kind: str, **details: Any) -> None:
        try:
            await self.browser.send_json({"type": kind, **details})
        except RuntimeError:  # the browser has already gone
            raise WebSocketDisconnect from None

    # --- The three jobs -----------------------------------------------------

    async def listen_to_browser(self) -> None:
        """Passes the microphone on to the ears."""
        started, seconds = time.monotonic(), 0.0
        while True:
            message = await self.browser.receive()
            if message["type"] == "websocket.disconnect":
                raise WebSocketDisconnect
            if sound := message.get("bytes"):
                seconds += len(sound) / MIC_BYTES_PER_SECOND
                if seconds > time.monotonic() - started + MAX_SECONDS_AHEAD:
                    raise ConversationEnded("too_fast")
                await self.ears.send(sound)
            elif read_message(message.get("text")).get("type") == "stop":
                raise ConversationEnded

    async def listen_to_guest(self) -> None:
        """Turns what the ears hear into turns, and notices interruptions."""
        async for event in self.ears.events():
            # Only real words interrupt Aria. A cough or a door doesn't.
            if isinstance(event, Interim):
                await self.interrupt()
                await self.tell("transcript_interim", text=event.text)
            elif isinstance(event, Final):
                await self.interrupt()
                await self.tell("transcript_final", text=event.text)
                self.timing = {
                    "heard_at": time.monotonic(),
                    "end_of_turn_ms": event.ended_ms_ago,
                }
                self.answer_task = asyncio.create_task(self.answer(event.text))
        raise DeepgramError("the ears stopped")

    async def play_voice(self) -> None:
        """Passes Aria's voice on to the browser."""
        async for event in self.voice.events():
            if isinstance(event, Spoken):
                await self.report_timing()
                continue
            self.mark("first_sound_at")
            seconds = len(event) / 2 / self.profile.voice_sample_rate
            self.playing_until = max(self.playing_until, time.monotonic()) + seconds
            try:
                await self.browser.send_bytes(event)
            except RuntimeError:
                raise WebSocketDisconnect from None
        raise DeepgramError("the voice stopped")

    # --- Speaking and being interrupted -------------------------------------

    async def say(self, text: str) -> None:
        if not text:
            return
        await self.tell("agent_text", text=text)
        self.mark("first_text_at")
        await self.voice.speak(text)

    async def answer(self, message: str) -> None:
        sentences = brain.SentenceSplitter()
        spoke = False
        try:
            async with aclosing(
                brain.respond(self.session, message, self.profile, self.llms)
            ) as events:
                async for event in events:
                    self.mark("first_event_at")
                    if isinstance(event, brain.Text):
                        for sentence in sentences.add(event.text):
                            await self.say(sentence)
                            spoke = True
                    elif isinstance(event, brain.ToolUsed):
                        # The slow part comes now: the model reads the result.
                        # Say something, so that the guest isn't left in silence.
                        await self.say(sentences.rest() or ("" if spoke else FILLER))
                        spoke = True
                        await self.tell(
                            "tool_call",
                            name=event.name,
                            ok="error" not in event.result,
                            status=event.result.get("status"),
                            confirmation_code=event.result.get("confirmation_code"),
                        )
                    else:
                        self.timing["provider"] = event.provider
                        self.timing["model"] = event.model
                        self.timing["fallback_used"] = event.fallback_used
            await self.say(sentences.rest())
            if not self.voice.unspoken:
                await self.report_timing()
        except LLMError:
            await self.say(APOLOGY)
        except (DeepgramError, WebSocketDisconnect):
            pass  # the other jobs notice this too, and end the conversation
        except Exception:
            logger.exception("Answering failed")
            await self.say(APOLOGY)

    async def interrupt(self) -> None:
        """Stops Aria at once, if she is thinking or speaking."""
        thinking = self.answer_task is not None and not self.answer_task.done()
        if not thinking and time.monotonic() >= self.playing_until:
            return
        self.playing_until = 0.0
        self.timing = {}
        await self.voice.clear()
        await self.tell("clear")
        if thinking:
            await stop(self.answer_task)
        self.session.interrupted()

    # --- Timing -------------------------------------------------------------

    def mark(self, moment: str) -> None:
        """Remembers when something first happened in this turn."""
        if "heard_at" in self.timing:
            self.timing.setdefault(moment, time.monotonic())

    async def report_timing(self) -> None:
        """Sends the timings of a turn, once she has finished it."""
        timing = self.timing
        if "provider" not in timing or "first_sound_at" not in timing:
            return
        self.timing = {}

        def between(start: str, end: str) -> int:
            return round((timing[end] - timing[start]) * 1000)

        await self.tell(
            "turn_metrics",
            end_of_turn_ms=timing["end_of_turn_ms"],
            llm_ttft_ms=between("heard_at", "first_event_at"),
            tts_ttfb_ms=between("first_text_at", "first_sound_at"),
            response_ms=between("heard_at", "first_sound_at"),
            provider=timing["provider"],
            model=timing["model"],
            fallback_used=timing["fallback_used"],
        )


async def stop(*tasks: asyncio.Task[None]) -> None:
    """Cancels the tasks and waits until they have really ended."""
    for task in tasks:
        task.cancel()
    await asyncio.wait(tasks)
    for task in tasks:
        if not task.cancelled():
            task.exception()  # looked at, so Python doesn't warn about it


def read_message(text: str | None) -> dict[str, Any]:
    """Anything we can't read counts as an empty message."""
    try:
        message = json.loads(text or "{}")
    except json.JSONDecodeError:
        return {}
    return message if isinstance(message, dict) else {}
