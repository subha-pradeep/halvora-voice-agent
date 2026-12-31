"""Ears and voice, against a fake Deepgram server on this computer."""

import asyncio
import json
from contextlib import asynccontextmanager
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr
from websockets.asyncio.server import serve

from app import deepgram
from app.config import settings
from app.deepgram import (
    DeepgramError,
    Final,
    Interim,
    SpeechStarted,
    SpeechToText,
    Spoken,
    TextToSpeech,
    speakable,
)


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setattr(settings, "deepgram_api_key", SecretStr("secret-key"))


@asynccontextmanager
async def fake_deepgram(monkeypatch, handler):
    # With a time limit, a lost message fails the test instead of hanging it
    async with asyncio.timeout(3), serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(deepgram, "DEEPGRAM_URL", f"ws://127.0.0.1:{port}/v1")
        yield


def results(text, is_final=False, speech_final=False):
    return {
        "type": "Results",
        "is_final": is_final,
        "speech_final": speech_final,
        "channel": {"alternatives": [{"transcript": text}]},
    }


async def hear(monkeypatch, *messages):
    """What our code makes of the messages that Deepgram sends."""

    async def handler(socket):
        for message in messages:
            await socket.send(json.dumps(message))

    async with fake_deepgram(monkeypatch, handler), SpeechToText(300) as ears:
        return [event async for event in ears.events()]


# --- Ears -------------------------------------------------------------------


async def test_words_arrive_while_the_guest_is_speaking(monkeypatch):
    assert await hear(
        monkeypatch,
        {"type": "SpeechStarted"},
        results("a room"),
        results("A room in Goa", is_final=True, speech_final=True),
        {"type": "Metadata"},
    ) == [SpeechStarted(), Interim("a room"), Final("A room in Goa")]


async def test_a_long_sentence_is_put_together(monkeypatch):
    assert await hear(
        monkeypatch,
        results("I'd like a room", is_final=True),
        results("in Goa"),
        results("in Goa for two", is_final=True, speech_final=True),
        results("Thanks", is_final=True, speech_final=True),
    ) == [
        Interim("I'd like a room in Goa"),
        Final("I'd like a room in Goa for two"),
        Final("Thanks"),
    ]


async def test_backup_ends_the_turn_when_noise_hides_the_pause(monkeypatch):
    end = {"type": "UtteranceEnd"}
    hello, thanks = results("Hello", is_final=True), results("Thanks", is_final=True)

    assert await hear(monkeypatch, hello, end, end, thanks) == [Final("Hello"), Final("Thanks")]


async def test_silence_is_not_a_turn(monkeypatch):
    nothing = results("", is_final=True, speech_final=True)

    assert await hear(monkeypatch, nothing, results(""), {"type": "UtteranceEnd"}) == []


async def test_words_are_not_lost_when_the_sound_ends(monkeypatch):
    assert await hear(monkeypatch, results("Goodbye", is_final=True)) == [Final("Goodbye")]


async def test_ears_send_the_right_options_and_sound(monkeypatch):
    seen = {}

    async def handler(socket):
        seen["path"] = urlsplit(socket.request.path).path
        seen["options"] = parse_qs(urlsplit(socket.request.path).query)
        seen["key"] = socket.request.headers["Authorization"]
        seen["messages"] = [await socket.recv(), await socket.recv()]

    async with fake_deepgram(monkeypatch, handler), SpeechToText(pause_ms=200) as ears:
        await ears.send(b"\x01\x02")
        await ears.finish()
        assert [event async for event in ears.events()] == []

    assert (seen["path"], seen["key"]) == ("/v1/listen", "Token secret-key")
    assert seen["messages"] == [b"\x01\x02", '{"type": "CloseStream"}']
    options = seen["options"]
    assert (options["endpointing"], options["sample_rate"]) == (["200"], ["16000"])
    assert {"Halvora", "Udaipur", "Halvora Tea Hills"} <= set(options["keyterm"])


async def test_connection_is_kept_open_only_while_it_is_quiet(monkeypatch):
    monkeypatch.setattr(deepgram, "KEEP_ALIVE_SECONDS", 0.05)
    received = []

    async def handler(socket):
        async for message in socket:
            received.append(message)

    async with fake_deepgram(monkeypatch, handler), SpeechToText(300) as ears:
        for _ in range(15):
            await ears.send(b"\0\0")
            await asyncio.sleep(0.01)
        assert '{"type": "KeepAlive"}' not in received
        await asyncio.sleep(0.2)
        assert '{"type": "KeepAlive"}' in received


# --- Voice ------------------------------------------------------------------


def fake_voice(socket_log=None):
    """Answers each sentence with its own text as "sound"."""

    async def handler(socket):
        waiting = ""
        async for raw in socket:
            message = json.loads(raw)
            if socket_log is not None:
                socket_log.append(message)
            if message["type"] == "Speak":
                waiting += message["text"]
            elif message["type"] == "Flush":
                await socket.send(waiting.encode())
                await socket.send('{"type": "Flushed"}')
                waiting = ""

    return handler


async def until_spoken(voice):
    sound = b""
    async for event in voice.events():
        if isinstance(event, Spoken):
            return sound
        sound += event


async def test_sentences_become_sound_on_one_connection(monkeypatch):
    async with fake_deepgram(monkeypatch, fake_voice()), TextToSpeech(16000) as voice:
        await voice.speak("One moment. ")
        await voice.speak("Goa has a pool.")
        assert await until_spoken(voice) == b"One moment.Goa has a pool."

        await voice.speak("Your code is HLV-7K2MQ")
        assert await until_spoken(voice) == b"Your code is H, L, V, 7, K, 2, M, Q"


async def test_interrupted_sound_is_never_heard(monkeypatch):
    """Real Deepgram keeps sending old sound until it confirms the Clear."""

    async def handler(socket):
        types = []
        while types.count("Flush") < 2:
            types.append(json.loads(await socket.recv())["type"])
        assert types == ["Speak", "Flush", "Clear", "Speak", "Flush"]
        await socket.send(b"old sound")
        await socket.send('{"type": "Flushed"}')
        await socket.send(b"more old sound")
        await socket.send('{"type": "Cleared"}')
        await socket.send(b"new sound")
        await socket.send('{"type": "Flushed"}')

    async with fake_deepgram(monkeypatch, handler), TextToSpeech(16000) as voice:
        await voice.speak("A very long sentence")
        await voice.clear()
        await voice.speak("Of course.")

        assert await until_spoken(voice) == b"new sound"


async def test_nothing_is_sent_for_empty_text(monkeypatch):
    log = []
    async with fake_deepgram(monkeypatch, fake_voice(log)), TextToSpeech(16000) as voice:
        await voice.speak("  \n")
        await voice.speak("Hi")
        await until_spoken(voice)

    assert [message["type"] for message in log] == ["Speak", "Flush"]


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Your code is HLV-7K2MQ.", "Your code is H, L, V, 7, K, 2, M, Q."),
        ("That's ₹14,280 at Halvora Harbour.", "That's ₹14,280 at Halvora Harbour."),
    ],
)
def test_codes_are_spelled_out(text, spoken):
    assert speakable(text) == spoken


# --- Problems ---------------------------------------------------------------


@pytest.mark.parametrize("make", [lambda: SpeechToText(300), lambda: TextToSpeech(16000)])
async def test_connection_problems_are_clear_and_hide_the_key(monkeypatch, make):
    async def refuse(socket, request):
        return socket.respond(401, "wrong key")

    async with serve(lambda socket: None, "127.0.0.1", 0, process_request=refuse) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(deepgram, "DEEPGRAM_URL", f"ws://127.0.0.1:{port}/v1")
        with pytest.raises(DeepgramError, match="^status 401$"):
            await make().__aenter__()

    with pytest.raises(DeepgramError, match="^ConnectionRefusedError$|^OSError$"):
        await make().__aenter__()

    monkeypatch.setattr(settings, "deepgram_api_key", SecretStr(""))
    with pytest.raises(DeepgramError, match="is not set"):
        await make().__aenter__()


async def test_lost_connection_is_reported(monkeypatch):
    async def handler(socket):
        await socket.close(1011, "NET-0001")

    async with fake_deepgram(monkeypatch, handler), SpeechToText(300) as ears:
        with pytest.raises(DeepgramError, match="connection lost"):
            async for _ in ears.events():
                pass
        with pytest.raises(DeepgramError, match="connection lost"):
            await ears.send(b"\0\0")


async def test_error_message_does_not_repeat_what_was_said(monkeypatch):
    error = {"type": "Error", "code": "DATA-0000", "description": "my number is 98765"}

    with pytest.raises(DeepgramError) as caught:
        await hear(monkeypatch, error)
    assert str(caught.value) == "error DATA-0000"


async def test_final_says_how_long_ago_the_guest_stopped(monkeypatch):
    message = results("Hello", is_final=True, speech_final=True)
    message["channel"]["alternatives"][0]["words"] = [{"word": "hello", "start": 0.1, "end": 0.5}]

    async def handler(socket):
        await socket.recv()
        await socket.send(json.dumps(message))

    async with fake_deepgram(monkeypatch, handler), SpeechToText(300) as ears:
        await ears.send(b"\0" * 32000)  # one second of sound
        [event] = [event async for event in ears.events()]

    assert event.ended_ms_ago == 500
