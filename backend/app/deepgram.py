"""Aria's ears and voice: live speech-to-text and text-to-speech from Deepgram.

Both use a WebSocket, so sound and words flow while people are still speaking.
Our audio is PCM16 mono: one 2-byte number for each sample. Only the guest's
voice is compressed, on its way to Deepgram.
"""

import asyncio
import contextlib
import json
import logging
import math
import re
import time
from array import array
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Self
from urllib.parse import urlencode

import av
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException

from app.config import settings
from app.data import hotel_data

logger = logging.getLogger(__name__)

DEEPGRAM_URL = "wss://api.deepgram.com/v1"
CONNECT_SECONDS = 10  # a poor network can need more than 5

MIC_SAMPLE_RATE = 16000
LANGUAGE = "en-IN"

# Deepgram hangs up after about 12 seconds without sound
KEEP_ALIVE_SECONDS = 4

# How long to wait when Deepgram says we ask for sound too often
RETRY_SECONDS = 2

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
                    logger.warning("Deepgram warning: %s", message.get("warn_code"))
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
    """What the guest said, now that they have stopped.

    The text is empty if an Interim turned out to be nothing after all.
    """

    text: str
    ended_ms_ago: int = field(default=0, compare=False)  # since their last word


class PauseDetector:
    """Notices by loudness that the guest has stopped talking.

    Deepgram notices it too, but often a second later, above all in a noisy room.
    """

    FRAME_BYTES = MIC_SAMPLE_RATE * 2 * 20 // 1000  # 20 ms
    QUIETEST_VOICE = 330  # out of 32,767

    def __init__(self, pause_ms: int) -> None:
        self.pause_frames = pause_ms // 20
        self.waiting = b""
        self.noise = 100.0  # how loud the room is without a voice
        self.talking = False
        self.quiet_frames = 0

    def add(self, audio: bytes) -> bool:
        """True once for each time that a voice has stopped for long enough."""
        self.waiting += audio
        stopped = False
        while len(self.waiting) >= self.FRAME_BYTES:
            frame = self.waiting[: self.FRAME_BYTES]
            self.waiting = self.waiting[self.FRAME_BYTES :]
            stopped = self._add_frame(array("h", frame)) or stopped
        return stopped

    def _add_frame(self, samples: array) -> bool:
        loudness = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
        # Follow the room: quickly when it gets quieter, slowly when it gets louder
        self.noise += (loudness - self.noise) * (0.2 if loudness < self.noise else 0.002)

        # The end of a word is quieter than its start, so it needs less to go on
        needed = max(self.QUIETEST_VOICE, self.noise * 3) * (0.6 if self.talking else 1)
        if loudness > needed:
            self.talking = True
            self.quiet_frames = 0
            return False
        self.quiet_frames += 1
        if self.talking and self.quiet_frames >= self.pause_frames:
            self.talking = False
            return True
        return False


class Compressor:
    """Makes the guest's voice more than 10 times smaller, with the Opus codec.

    On a poor connection, plain sound (256 kbit/s) can arrive many seconds late.
    """

    FRAME_SAMPLES = MIC_SAMPLE_RATE * 20 // 1000  # 20 ms
    FRAME_BYTES = FRAME_SAMPLES * 2
    BITS_PER_SECOND = 24000

    def __init__(self) -> None:
        self.waiting = b""
        self.codec = av.CodecContext.create("libopus", "w")
        self.codec.sample_rate = MIC_SAMPLE_RATE
        self.codec.layout = "mono"
        self.codec.format = "s16"
        self.codec.bit_rate = self.BITS_PER_SECOND
        self.codec.options = {"application": "voip"}

    def add(self, audio: bytes) -> list[bytes]:
        """Returns the packets that are ready to send."""
        self.waiting += audio
        packets = []
        while len(self.waiting) >= self.FRAME_BYTES:
            packets += self._compress(self.waiting[: self.FRAME_BYTES])
            self.waiting = self.waiting[self.FRAME_BYTES :]
        return packets

    def rest(self) -> list[bytes]:
        """The end of the sound. Nothing can be added after this."""
        packets = []
        if self.waiting:
            packets = self._compress(self.waiting.ljust(self.FRAME_BYTES, b"\0"))
            self.waiting = b""
        return packets + [bytes(packet) for packet in self.codec.encode(None)]

    def _compress(self, samples: bytes) -> list[bytes]:
        frame = av.AudioFrame("s16", "mono", self.FRAME_SAMPLES)
        frame.sample_rate = MIC_SAMPLE_RATE
        plane = frame.planes[0]
        plane.update(samples.ljust(plane.buffer_size, b"\0"))
        return [bytes(packet) for packet in self.codec.encode(frame)]


class SpeechToText(Connection):
    path = "listen"

    def __init__(self, pause_ms: int) -> None:
        """`pause_ms` is how long a silence ends the guest's turn."""
        options = [
            ("model", settings.deepgram_stt_model),
            ("language", LANGUAGE),
            ("encoding", "opus"),
            ("sample_rate", MIC_SAMPLE_RATE),
            ("channels", 1),
            ("interim_results", "true"),
            ("smart_format", "true"),
            ("vad_events", "true"),
            ("endpointing", pause_ms),
            ("utterance_end_ms", BACKUP_SILENCE_MS),
        ]
        super().__init__(options + [("keyterm", name) for name in NAMES])
        self.compressor = Compressor()
        self.pause = PauseDetector(pause_ms)
        self.quiet = asyncio.Event()  # nobody is talking, and no words are on their way
        self.quiet.set()
        self.last_sent = 0.0
        self.seconds_sent = 0.0
        self.seconds_heard = 0.0  # how much of it Deepgram has reported on
        self.keep_alive_task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        await super().__aenter__()
        self.last_sent = time.monotonic()
        self.keep_alive_task = asyncio.create_task(self._keep_alive())
        return self

    async def __aexit__(self, *error: object) -> None:
        self.keep_alive_task.cancel()
        await super().__aexit__(*error)

    @property
    def seconds_behind(self) -> float:
        """How far Deepgram is behind the guest. Up to 2.5 is normal, because
        it only reports about once a second, even when nobody is talking.
        """
        return self.seconds_sent - self.seconds_heard

    async def send(self, audio: bytes) -> None:
        self.last_sent = time.monotonic()
        self.seconds_sent += len(audio) / 2 / MIC_SAMPLE_RATE
        for packet in self.compressor.add(audio):
            await self._send(packet)
        stopped = self.pause.add(audio)
        if self.pause.talking:
            self.quiet.clear()
        if stopped:
            await self._send({"type": "Finalize"})  # don't wait for more, answer now

    async def finish(self) -> None:
        """No more sound is coming. events() ends after the last words."""
        for packet in self.compressor.rest():
            await self._send(packet)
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
        guessed = False  # there was an Interim in this turn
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
                heard = message["start"] + message["duration"]
                self.seconds_heard = max(self.seconds_heard, heard)
                best = message["channel"]["alternatives"][0]
                text = best["transcript"].strip()
                if text and message["is_final"]:
                    settled.append(text)
                    if words := best.get("words"):
                        last_word_end = words[-1]["end"]
                elif text:
                    guessed = True
                    yield Interim(" ".join([*settled, text]))
                turn_ended = message["speech_final"] or message.get("from_finalize", False)
            if turn_ended and not self.pause.talking:
                self.quiet.set()

            if turn_ended and (settled or guessed):
                yield final()
                settled, guessed = [], False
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
        self.unspoken = False  # some text isn't fully turned into sound yet
        self.buffered = False  # some of it was sent after the last Flush
        self.clearing = 0  # interruptions that Deepgram hasn't confirmed yet

    async def speak(self, text: str) -> None:
        text = speakable(text).strip()
        if not text:
            return
        await self._send({"type": "Speak", "text": text})
        if self.unspoken:
            self.buffered = True  # events() flushes it when the sound before it is ready
        else:
            await self._flush()

    async def _flush(self) -> None:
        """Asks for the sound now, without waiting for more text.

        Deepgram ignores all but 20 of these in a minute, so we never send
        one for each sentence.
        """
        self.unspoken, self.buffered = True, False
        await self._send({"type": "Flush"})

    async def clear(self) -> None:
        """The guest interrupted: forget everything that was still to be said."""
        self.unspoken = self.buffered = False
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
                if self.buffered:
                    await self._flush()
                else:
                    self.unspoken = False
                    yield Spoken()
            elif message["type"] == "Warning" and self.unspoken:
                # Too many in a minute: without another try, she would stay silent
                await asyncio.sleep(RETRY_SECONDS)
                if self.unspoken:
                    await self._flush()


class PhraseCache:
    """The sound of phrases that Aria says often, made once and then kept."""

    def __init__(self, *phrases: str) -> None:
        self.phrases = phrases
        self.sounds: dict[tuple[str, int], bytes] = {}
        self.preparing: set[int] = set()

    def get(self, text: str, sample_rate: int) -> bytes | None:
        return self.sounds.get((text, sample_rate))

    async def prepare(self, sample_rate: int) -> None:
        """Makes what is missing. If that fails, Aria just says it live."""
        missing = [text for text in self.phrases if not self.get(text, sample_rate)]
        if not missing or sample_rate in self.preparing:
            return
        self.preparing.add(sample_rate)
        try:
            async with TextToSpeech(sample_rate) as voice:
                for text in missing:
                    self.sounds[text, sample_rate] = await self._record(voice, text)
        except DeepgramError as error:
            logger.warning("Could not prepare the phrases: %s", error)
        finally:
            self.preparing.discard(sample_rate)

    async def _record(self, voice: TextToSpeech, text: str) -> bytes:
        await voice.speak(text)
        sound = b""
        async for event in voice.events():
            if isinstance(event, Spoken):
                return sound
            sound += event
        raise DeepgramError("the voice stopped")
