"""Ears and voice, against a fake Deepgram server on this computer."""

import asyncio
import json
import math
from array import array
from contextlib import asynccontextmanager
from urllib.parse import parse_qs, urlsplit

import av
import pytest
from pydantic import SecretStr
from websockets.asyncio.server import serve

from app import deepgram
from app.config import settings
from app.deepgram import (
    Compressor,
    DeepgramError,
    Final,
    Interim,
    PauseDetector,
    PhraseCache,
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


def results(text, is_final=False, speech_final=False, start=0.0, duration=0.0):
    return {
        "type": "Results",
        "start": start,
        "duration": duration,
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


async def test_the_turn_ends_when_we_asked_for_it(monkeypatch):
    asked = results("Hello", is_final=True) | {"from_finalize": True}

    assert await hear(monkeypatch, asked, results("Thanks", is_final=True)) == [
        Final("Hello"),
        Final("Thanks"),
    ]


async def test_a_guess_that_was_nothing_is_reported(monkeypatch):
    nothing = results("", is_final=True, speech_final=True)

    assert await hear(monkeypatch, results("uh"), nothing, nothing) == [Interim("uh"), Final("")]


# 20 ms of sound: a quiet room, a noisy room and a voice
ROOM, NOISY, VOICE = (b"".join([n.to_bytes(2, "little", signed=True) for n in (v, -v)] * 160) for v in (20, 200, 3000))


@pytest.mark.parametrize("room", [ROOM, NOISY])
def test_a_pause_is_noticed_once(room):
    pause = PauseDetector(pause_ms=200)
    for _ in range(100):
        assert not pause.add(room)
    for _ in range(20):
        assert not pause.add(VOICE)

    assert [pause.add(room) for _ in range(30)].index(True) == 9
    assert not any(pause.add(room) for _ in range(30))


def test_a_short_breath_is_not_a_pause():
    pause = PauseDetector(pause_ms=200)

    assert not any(pause.add(sound) for sound in ([VOICE] * 5 + [ROOM] * 9) * 4)


def test_pieces_of_any_size_work():
    sound = VOICE * 10 + ROOM * 10
    pause = PauseDetector(pause_ms=200)

    assert sum(pause.add(sound[i : i + 333]) for i in range(0, len(sound), 333)) == 1


def loudness_after(packets):
    """Unpacks compressed sound, and says how loud each part of it is."""
    decoder = av.CodecContext.create("libopus", "r")
    decoder.sample_rate = 16000
    decoder.layout = "mono"
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    sound = b""
    for packet in packets:
        for frame in decoder.decode(av.Packet(packet)):
            for part in resampler.resample(frame):
                sound += bytes(part.planes[0])[: part.samples * 2]
    samples = array("h", sound)
    return [max(map(abs, samples[i : i + 320])) for i in range(0, len(samples) - 319, 320)]


@pytest.mark.parametrize("piece", [640, 333, 5000])
def test_sound_survives_being_compressed(piece):
    voice = array("h", [round(3000 * math.sin(i / 8)) for i in range(320 * 25)]).tobytes()
    sound = ROOM * 25 + voice + ROOM * 25
    compressor = Compressor()
    packets = []
    for i in range(0, len(sound), piece):
        packets += compressor.add(sound[i : i + piece])
    packets += compressor.rest()

    assert sum(map(len, packets)) < len(sound) / 5
    parts = loudness_after(packets)
    assert 73 <= len(parts) <= 77
    assert max(parts[5:20]) < 500 < 1500 < min(parts[30:45])
    assert max(parts[60:73]) < 500


def test_the_last_words_are_not_cut_off():
    compressor = Compressor()
    assert compressor.add(VOICE[:600]) == []  # not enough for a packet yet
    assert compressor.rest()


async def test_we_know_how_far_behind_deepgram_is(monkeypatch):
    async def handler(socket):
        await socket.recv()
        await socket.send(json.dumps(results("", start=1.0, duration=0.5)))
        # A repeat about earlier sound doesn't mean that it fell behind
        await socket.send(json.dumps(results("Goa", start=0.0, duration=1.0)))
        async for _ in socket:
            pass

    async with fake_deepgram(monkeypatch, handler), SpeechToText(300) as ears:
        assert ears.seconds_behind == 0
        await ears.send(ROOM * 100)  # 2 seconds
        assert ears.seconds_behind == pytest.approx(2)
        assert await anext(ears.events()) == Interim("Goa")
        assert ears.seconds_behind == pytest.approx(0.5)


async def test_we_know_when_nobody_is_talking(monkeypatch):
    async def handler(socket):
        async for message in socket:
            if message == '{"type": "Finalize"}':
                await socket.send(json.dumps(results("") | {"from_finalize": True}))

    async with fake_deepgram(monkeypatch, handler), SpeechToText(pause_ms=200) as ears:
        listening = asyncio.create_task(anext(ears.events(), None))
        assert ears.quiet.is_set()
        await ears.send(VOICE)
        assert not ears.quiet.is_set()
        await ears.send(ROOM * 10)
        assert not ears.quiet.is_set()  # their words may still be on the way
        await ears.quiet.wait()
        listening.cancel()


async def test_an_earlier_turn_does_not_make_it_quiet(monkeypatch):
    async def handler(socket):
        await socket.recv()
        await socket.send(json.dumps(results("Sorry.", is_final=True, speech_final=True)))

    async with fake_deepgram(monkeypatch, handler), SpeechToText(pause_ms=200) as ears:
        await ears.send(VOICE)  # they are already talking again
        assert await anext(ears.events()) == Final("Sorry.")
        assert not ears.quiet.is_set()


async def test_deepgram_is_asked_to_finish_after_a_pause(monkeypatch):
    received = []

    async def handler(socket):
        async for message in socket:
            received.append(message)

    async with fake_deepgram(monkeypatch, handler), SpeechToText(pause_ms=200) as ears:
        for sound in [VOICE] * 5 + [ROOM] * 20:
            await ears.send(sound)
        await ears.finish()
        await asyncio.sleep(0.05)

    assert received.index('{"type": "Finalize"}') == 15
    assert received.count('{"type": "Finalize"}') == 1


async def test_words_are_not_lost_when_the_sound_ends(monkeypatch):
    assert await hear(monkeypatch, results("Goodbye", is_final=True)) == [Final("Goodbye")]


async def test_ears_send_the_right_options_and_sound(monkeypatch):
    seen = {}

    async def handler(socket):
        seen["path"] = urlsplit(socket.request.path).path
        seen["options"] = parse_qs(urlsplit(socket.request.path).query)
        seen["key"] = socket.request.headers["Authorization"]
        seen["messages"] = [await socket.recv()]
        while seen["messages"][-1] != '{"type": "CloseStream"}':
            seen["messages"].append(await socket.recv())

    async with fake_deepgram(monkeypatch, handler), SpeechToText(pause_ms=200) as ears:
        await ears.send(VOICE[:300])  # less than a packet, but it must not be lost
        await ears.finish()
        assert [event async for event in ears.events()] == []

    assert (seen["path"], seen["key"]) == ("/v1/listen", "Token secret-key")
    *sound, last = seen["messages"]
    assert last == '{"type": "CloseStream"}'
    assert sound and all(isinstance(packet, bytes) for packet in sound)
    options = seen["options"]
    assert options["encoding"] == ["opus"]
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


async def test_a_long_answer_needs_few_flushes(monkeypatch):
    log = []
    async with fake_deepgram(monkeypatch, fake_voice(log)), TextToSpeech(16000) as voice:
        for word in ("One.", "Two.", "Three.", "Four."):
            await voice.speak(word)
        assert await until_spoken(voice) == b"One.Two.Three.Four."

    assert [message["type"] for message in log] == ["Speak", "Flush", "Speak", "Speak", "Speak", "Flush"]


async def test_aria_is_not_silent_after_too_many_flushes(monkeypatch):
    monkeypatch.setattr(deepgram, "RETRY_SECONDS", 0.01)

    async def handler(socket):
        for reply in (['{"type": "Warning"}'], [b"Hello.", '{"type": "Flushed"}']):
            while json.loads(await socket.recv())["type"] != "Flush":
                pass
            for message in reply:
                await socket.send(message)

    async with fake_deepgram(monkeypatch, handler), TextToSpeech(16000) as voice:
        await voice.speak("Hello.")
        assert await until_spoken(voice) == b"Hello."


async def test_phrases_are_made_once(monkeypatch):
    log = []
    phrases = PhraseCache("Hello.", "One moment.")
    assert phrases.get("Hello.", 16000) is None

    async with fake_deepgram(monkeypatch, fake_voice(log)):
        await asyncio.gather(phrases.prepare(16000), phrases.prepare(16000))
        await phrases.prepare(16000)

    assert phrases.get("Hello.", 16000) == b"Hello."
    assert phrases.get("One moment.", 16000) == b"One moment."
    assert phrases.get("Hello.", 24000) is None
    assert [message["type"] for message in log] == ["Speak", "Flush"] * 2


async def test_phrases_may_fail_and_be_tried_again(monkeypatch):
    phrases = PhraseCache("Hello.")
    await phrases.prepare(16000)  # nothing is listening
    assert phrases.get("Hello.", 16000) is None

    async with fake_deepgram(monkeypatch, fake_voice()):
        await phrases.prepare(16000)
    assert phrases.get("Hello.", 16000) == b"Hello."


async def test_nothing_waits_after_an_interruption(monkeypatch):
    log = []
    async with fake_deepgram(monkeypatch, fake_voice(log)), TextToSpeech(16000) as voice:
        await voice.speak("One.")
        await voice.speak("Two.")
        await voice.clear()
        assert not voice.unspoken and not voice.buffered
        await voice.speak("Three.")
        await asyncio.sleep(0.05)

    assert [message["type"] for message in log][-3:] == ["Clear", "Speak", "Flush"]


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
            await ears.send(ROOM)


async def test_error_message_does_not_repeat_what_was_said(monkeypatch):
    error = {"type": "Error", "code": "DATA-0000", "description": "my number is 98765"}

    with pytest.raises(DeepgramError) as caught:
        await hear(monkeypatch, error)
    assert str(caught.value) == "error DATA-0000"


async def test_final_says_how_long_ago_the_guest_stopped(monkeypatch):
    message = results("Hello", is_final=True, speech_final=True)
    message["channel"]["alternatives"][0]["words"] = [{"word": "hello", "start": 0.1, "end": 0.5}]

    async def handler(socket):
        for _ in range(50):
            await socket.recv()
        await socket.send(json.dumps(message))

    async with fake_deepgram(monkeypatch, handler), SpeechToText(300) as ears:
        await ears.send(ROOM * 50)  # one second of sound
        [event] = [event async for event in ears.events()]

    assert event.ended_ms_ago == 500
