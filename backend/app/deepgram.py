"""Aria's ears and voice: live speech-to-text and text-to-speech from Deepgram.

Both use a WebSocket, so sound and words flow while people are still speaking.
All audio is PCM16 mono: one 2-byte number for each sample.
"""

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Self
from urllib.parse import urlencode

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException

from app.config import settings
from app.data import hotel_data

logger = logging.getLogger(__name__)

DEEPGRAM_URL = "wss://api.deepgram.com/v1"
CONNECT_SECONDS = 5

MIC_SAMPLE_RATE = 16000
LANGUAGE = "en-IN"

# Deepgram hangs up after about 12 seconds without sound
KEEP_ALIVE_SECONDS = 4

# The silence that ends a turn if noise hides the normal pause. 1000 is the minimum.
BACKUP_SILENCE_MS = 1000

# Names that a speech model would otherwise mishear
NAMES = ["Aria", "Halvora", "HLV"] + [
    name for hotel in hotel_data.HOTELS for name in (hotel["city"], hotel["name"])
]


class DeepgramError(Exception):
    """Speech stopped working. Never contains what was said."""


class Connection:
    """A WebSocket to Deepgram. Use it with `async with`."""

    path: str

    def __init__(self, options: list[tuple[str, Any]]) -> None:
        self.options = options
        self.socket: ClientConnection | None = None

    async def __aenter__(self) -> Self:
        key = settings.deepgram_api_key.get_secret_value()
        if not key:
            raise DeepgramError("DEEPGRAM_API_KEY is not set")
        try:
            self.socket = await connect(
                f"{DEEPGRAM_URL}/{self.path}?{urlencode(self.options)}",
                additional_headers={"Authorization": f"Token {key}"},
                open_timeout=CONNECT_SECONDS,
                close_timeout=1,
            )
        except InvalidStatus as error:
            raise DeepgramError(f"status {error.response.status_code}") from None
        except (OSError, TimeoutError, WebSocketException) as error:
            raise DeepgramError(type(error).__name__) from None
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.socket.close()

    async def _send(self, message: bytes | dict[str, str]) -> None:
        try:
            await self.socket.send(message if isinstance(message, bytes) else json.dumps(message))
        except ConnectionClosed:
            raise DeepgramError("connection lost") from None

    async def _receive(self) -> AsyncIterator[bytes | dict[str, Any]]:
        try:
            async for message in self.socket:
                if isinstance(message, bytes):
                    yield message
                    continue
                message = json.loads(message)
                if message["type"] == "Error":
                    raise DeepgramError(f"error {message.get('code', '')}")
                if message["type"] == "Warning":
                    logger.warning("Deepgram warning: %s", message.get("code"))
                yield message
        except ConnectionClosed:
            raise DeepgramError("connection lost") from None


# --- Ears -------------------------------------------------------------------


@dataclass(frozen=True)
class SpeechStarted:
    """There is sound that may be a voice. It can also be a cough or a door."""


@dataclass(frozen=True)
class Interim:
    """What the guest has said so far. It may still change."""

    text: str


@dataclass(frozen=True)
class Final:
    """What the guest said, now that they have stopped."""

    text: str
    ended_ms_ago: int = field(default=0, compare=False)  # since their last word


class SpeechToText(Connection):
    path = "listen"

    def __init__(self, pause_ms: int) -> None:
        """`pause_ms` is how long a silence ends the guest's turn."""
        options = [
            ("model", settings.deepgram_stt_model),
            ("language", LANGUAGE),
            ("encoding", "linear16"),
            ("sample_rate", MIC_SAMPLE_RATE),
            ("channels", 1),
            ("interim_results", "true"),
            ("smart_format", "true"),
            ("vad_events", "true"),
            ("endpointing", pause_ms),
            ("utterance_end_ms", BACKUP_SILENCE_MS),
        ]
        super().__init__(options + [("keyterm", name) for name in NAMES])
        self.last_sent = 0.0
        self.seconds_sent = 0.0
        self.keep_alive_task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        await super().__aenter__()
        self.last_sent = time.monotonic()
        self.keep_alive_task = asyncio.create_task(self._keep_alive())
        return self

    async def __aexit__(self, *error: object) -> None:
        self.keep_alive_task.cancel()
        await super().__aexit__(*error)

    async def send(self, audio: bytes) -> None:
        self.last_sent = time.monotonic()
        self.seconds_sent += len(audio) / 2 / MIC_SAMPLE_RATE
        await self._send(audio)

    async def finish(self) -> None:
        """No more sound is coming. events() ends after the last words."""
        await self._send({"type": "CloseStream"})

    async def _keep_alive(self) -> None:
        with contextlib.suppress(DeepgramError):  # events() reports it
            while True:
                await asyncio.sleep(KEEP_ALIVE_SECONDS)
                if time.monotonic() - self.last_sent >= KEEP_ALIVE_SECONDS:
                    await self._send({"type": "KeepAlive"})

    async def events(self) -> AsyncIterator[SpeechStarted | Interim | Final]:
        """A long sentence is settled in parts, so we collect them until a pause."""
        settled: list[str] = []
        last_word_end = 0.0  # in seconds from the start of the sound

        def final() -> Final:
            silence = max(0.0, self.seconds_sent - last_word_end)
            return Final(" ".join(settled), round(silence * 1000))

        async for message in self._receive():
            if message["type"] == "SpeechStarted":
                yield SpeechStarted()
                continue

            turn_ended = message["type"] == "UtteranceEnd"
            if message["type"] == "Results":
                best = message["channel"]["alternatives"][0]
                text = best["transcript"].strip()
                if text and message["is_final"]:
                    settled.append(text)
                    if words := best.get("words"):
                        last_word_end = words[-1]["end"]
                elif text:
                    yield Interim(" ".join([*settled, text]))
                turn_ended = message["speech_final"]

            if turn_ended and settled:
                yield final()
                settled = []
        if settled:
            yield final()


# --- Voice ------------------------------------------------------------------


@dataclass(frozen=True)
class Spoken:
    """Everything sent so far has been turned into sound."""


def speakable(text: str) -> str:
    """'HLV-7K2MQ' -> 'H, L, V, 7, K, 2, M, Q', so that every letter is clear."""

    def spell(match: re.Match[str]) -> str:
        return ", ".join(match[0].replace("-", ""))

    return re.sub(r"\bHLV-[A-Z0-9]{5}\b", spell, text)


class TextToSpeech(Connection):
    """One open connection for a whole conversation, so no turn waits for a new one."""

    path = "speak"

    def __init__(self, sample_rate: int, voice: str | None = None) -> None:
        options = [
            ("model", voice or settings.deepgram_tts_voice),
            ("encoding", "linear16"),
            ("sample_rate", sample_rate),
        ]
        super().__init__(options)
        self.unspoken = 0  # sentences sent, but not yet fully turned into sound
        self.clearing = 0  # interruptions that Deepgram hasn't confirmed yet

    async def speak(self, text: str) -> None:
        text = speakable(text).strip()
        if not text:
            return
        self.unspoken += 1
        await self._send({"type": "Speak", "text": text})
        await self._send({"type": "Flush"})  # start now, don't wait for more text

    async def clear(self) -> None:
        """The guest interrupted: forget everything that was still to be said."""
        self.unspoken = 0
        self.clearing += 1
        await self._send({"type": "Clear"})

    async def events(self) -> AsyncIterator[bytes | Spoken]:
        """Yields sound as it is made, then Spoken when there is no more to come."""
        async for message in self._receive():
            # Sound from before an interruption keeps coming until the
            # "Cleared" message, and the guest must not hear it.
            if isinstance(message, bytes):
                if not self.clearing:
                    yield message
            elif message["type"] == "Cleared":
                self.clearing = max(0, self.clearing - 1)
            elif message["type"] == "Flushed" and not self.clearing and self.unspoken:
                self.unspoken -= 1
                if self.unspoken == 0:
                    yield Spoken()
