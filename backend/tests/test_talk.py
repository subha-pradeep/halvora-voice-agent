"""Live conversations, with fake ears and a fake voice.

The fake ears read what they "hear" from the microphone bytes, so a test can
send b"final:Hello" and Aria hears "Hello". The fake voice turns each sentence
into its own letters.
"""

import asyncio
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect

from app import brain, tools
from app.config import PROFILES, settings
from app.deepgram import DeepgramError, Final, Interim, SpeechStarted, Spoken
from app.llm import LLMError, ToolCall, get_llms
from app.main import app
from app.pipelines import cascade
from app.pipelines.cascade import APOLOGY, FILLER, GREETING
from app.routers import agent
from app.security import TalkSlots
from app.sessions import ChatSession, PendingCancellation, Turn

pytestmark = pytest.mark.usefixtures("database", "clock")

ORIGIN = {"origin": settings.public_base_url}
BOOKING = {
    "hotel": "mumbai",
    "check_in": "2027-02-10",
    "check_out": "2027-02-12",
    "room_type": "harbour",
    "guests": 2,
    "rate_plan": "saver",
    "guest_name": "Asha Rao",
    "phone": "9876543210",
}


class FakeSpeech:
    """What the ears and the voice have in common."""

    def __init__(self, **options):
        self.options = options
        self.queue = asyncio.Queue()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def events(self):
        while True:
            event = await self.queue.get()
            if isinstance(event, Exception):
                raise event
            yield event


class FakeEars(FakeSpeech):
    async def send(self, sound):
        kind, _, text = sound.decode().partition(":")
        self.queue.put_nowait(
            {
                "started": SpeechStarted(),
                "interim": Interim(text),
                "final": Final(text, ended_ms_ago=300),
                "broken": DeepgramError("connection lost"),
            }[kind]
        )


class FakeVoice(FakeSpeech):
    unspoken = 0
    clears = 0

    async def speak(self, text):
        self.unspoken += 1
        self.queue.put_nowait(text.encode())

    async def events(self):
        async for sound in super().events():
            yield sound
            self.unspoken -= 1
            if self.unspoken == 0:
                yield Spoken()

    async def clear(self):
        FakeVoice.clears += 1


@pytest.fixture(autouse=True)
def fake_speech(monkeypatch):
    monkeypatch.setattr(cascade, "SpeechToText", FakeEars)
    monkeypatch.setattr(cascade, "TextToSpeech", FakeVoice)
    monkeypatch.setattr(FakeVoice, "clears", 0)
    monkeypatch.setattr(agent, "talk_slots", TalkSlots(per_visitor=2))


@pytest.fixture
def aria(fake_llm):
    llms = {}
    app.dependency_overrides[get_llms] = lambda: llms

    def prepare(*answers):
        llms["gemini"] = fake_llm("gemini", *answers)
        return llms["gemini"]

    return prepare


class Call:
    """A browser that is talking to Aria."""

    def __init__(self, socket):
        self.socket = socket

    def until(self, kind):
        """Collects everything up to the first message of this kind."""
        got = []
        while not got or got[-1]["type"] != kind:
            message = self.socket.receive()
            if message["type"] == "websocket.close":
                raise AssertionError(f"closed before {kind}: {got}")
            if message.get("bytes") is not None:
                got.append({"type": "sound", "text": message["bytes"].decode()})
            else:
                got.append(cascade.read_message(message["text"]))
        return got

    def until_sound(self, text):
        got = []
        while not got or got[-1].get("text") != text:
            got += self.until("sound")
        return got

    def say(self, text):
        self.socket.send_bytes(f"final:{text}".encode())


@pytest.fixture
def call(aria):
    client = TestClient(app)
    with client.websocket_connect("/ws/talk", headers=ORIGIN) as socket:
        socket.send_json({"type": "start"})
        call = Call(socket)
        call.until_sound(GREETING)
        yield call


def said(messages):
    return [m["text"] for m in messages if m["type"] == "agent_text"]


# --- A normal conversation --------------------------------------------------


def test_aria_greets_first():
    with TestClient(app).websocket_connect("/ws/talk?profile=low", headers=ORIGIN) as socket:
        socket.send_json({"type": "start"})
        got = Call(socket).until("sound")

    assert got == [
        {"type": "ready", "sample_rate": 16000},
        {"type": "agent_text", "text": GREETING},
        {"type": "sound", "text": GREETING},
    ]


def test_a_turn_from_words_to_voice(aria, call):
    llm = aria(["Goa has a pool. ", "Would you like ", "to stay there?"])
    call.socket.send_bytes(b"interim:is there")
    call.say("Is there a pool?")
    got = call.until("turn_metrics")

    assert {"type": "transcript_interim", "text": "is there"} in got
    assert {"type": "transcript_final", "text": "Is there a pool?"} in got
    assert said(got) == ["Goa has a pool.", "Would you like to stay there?"]
    assert [m["text"] for m in got if m["type"] == "sound"][-2:] == said(got)
    assert f"Aria: {GREETING}" in llm.prompts[0].user

    metrics = got[-1]
    assert metrics["end_of_turn_ms"] == 300
    assert metrics["provider"] == "gemini"
    assert 0 <= metrics["llm_ttft_ms"] <= metrics["response_ms"] < 2000


def test_a_tool_is_announced_and_silence_is_filled(aria, call):
    aria([ToolCall("1", "create_booking", BOOKING)], ["All booked."])
    call.say("Yes, book it")
    got = call.until("turn_metrics")

    assert said(got) == [FILLER, "All booked."]
    [tool] = [m for m in got if m["type"] == "tool_call"]
    assert (tool["name"], tool["ok"]) == ("create_booking", True)
    assert tool["confirmation_code"].startswith("HLV-")
    assert "9876543210" not in str(got)


def test_no_filler_if_the_model_already_said_something(aria, call):
    aria(["One second. ", ToolCall("1", "search_hotel_info", {"query": "spa"})], ["In Munnar."])
    call.say("Is there a spa?")

    assert said(call.until("turn_metrics")) == ["One second.", "In Munnar."]


def test_each_profile_has_its_own_speech_settings():
    session = cascade.CascadeSession(None, PROFILES["low"], {}, ChatSession())

    assert session.ears.options == {"pause_ms": 200}
    assert session.voice.options == {"sample_rate": 16000}


def test_aria_apologises_when_no_model_answers(aria, call):
    aria([LLMError("status 429")], ["Hello."])
    call.say("Hi")
    assert call.until("agent_text")[-1]["text"] == APOLOGY

    call.say("Hi again")
    assert call.until("agent_text")[-1]["text"] == "Hello."


# --- Interruptions ----------------------------------------------------------


def test_words_interrupt_aria(aria, call):
    llm = aria(["A very long answer. ", "SILENCE"], ["Sorry, go ahead."])
    call.say("Tell me about Goa")
    call.until_sound("A very long answer.")
    clears = FakeVoice.clears

    call.socket.send_bytes(b"interim:wait")
    assert [m["type"] for m in call.until("transcript_interim")][-2:] == ["clear", "transcript_interim"]
    assert FakeVoice.clears == clears + 1

    call.say("Wait")
    assert "Sorry, go ahead." in said(call.until_sound("Sorry, go ahead."))
    assert "Aria: A very long answer. (interrupted here)" in llm.prompts[1].user


def test_noise_does_not_interrupt(aria, call):
    aria(["Goa has a pool. ", "SILENCE"])
    call.say("Is there a pool?")
    call.until_sound("Goa has a pool.")
    clears = FakeVoice.clears
    call.socket.send_bytes(b"started:")
    call.socket.send_json({"type": "stop"})
    call.socket.receive()

    assert FakeVoice.clears == clears


async def test_booking_is_remembered_if_the_guest_interrupts_it(fake_llm, monkeypatch):
    real, started = tools.TOOLS["create_booking"], asyncio.Event()
    loop = asyncio.get_running_loop()

    def slow(data, session):
        loop.call_soon_threadsafe(started.set)
        time.sleep(0.1)
        return real.run(data, session)

    monkeypatch.setitem(tools.TOOLS, "create_booking", real._replace(run=slow))
    llm = fake_llm("gemini", [ToolCall("1", "create_booking", BOOKING)])
    session = ChatSession()

    async def answer():
        async for _ in brain.respond(session, "Yes", PROFILES["standard"], {"gemini": llm}):
            pass

    task = asyncio.create_task(answer())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    [note] = session.history[0].tool_notes
    assert note.startswith("used create_booking: confirmed HLV-")


def test_a_fee_that_was_cut_off_must_be_quoted_again(clock):
    def pending(turn):
        return PendingCancellation("HLV-7K2MQ", fee=0, turn=turn, expires_at=clock.now)

    session = ChatSession(turn=3, history=[Turn("Cancel it", "The fee is")])
    session.pending_cancellation = pending(turn=2)
    session.interrupted()
    assert session.pending_cancellation is not None

    session.pending_cancellation = pending(turn=3)
    session.interrupted()
    assert session.pending_cancellation is None


# --- Limits and problems ----------------------------------------------------


@pytest.mark.parametrize("headers", [{}, {"origin": "https://evil.example"}])
def test_other_websites_cannot_connect(headers):
    with pytest.raises(WebSocketDisconnect):
        with TestClient(app).websocket_connect("/ws/talk", headers=headers):
            pass


def error_of(socket):
    socket.send_json({"type": "start"})
    return Call(socket).until("error")[-1]["code"]


def test_only_two_conversations_for_each_visitor():
    client = TestClient(app)
    with client.websocket_connect("/ws/talk", headers=ORIGIN):
        with client.websocket_connect("/ws/talk", headers=ORIGIN) as second:
            with client.websocket_connect("/ws/talk", headers=ORIGIN) as third:
                assert error_of(third) == "busy"
            second.close()


def test_places_are_limited_and_freed():
    slots = TalkSlots(per_visitor=2)
    with slots.take("a", 2) as first, slots.take("b", 2) as second, slots.take("c", 2) as third:
        assert (first, second, third) == (True, True, False)
    with pytest.raises(RuntimeError), slots.take("a", 1):
        raise RuntimeError
    with slots.take("c", 1) as again:
        assert again
    assert not slots.active


def test_sound_cannot_arrive_faster_than_real_time(call):
    call.socket.send_bytes(b"\0" * 32000 * 6)

    assert call.until("error")[-1]["code"] == "too_fast"


def test_conversation_ends_when_the_time_is_up(monkeypatch):
    monkeypatch.setattr(cascade, "MAX_CONVERSATION_SECONDS", 0.05)
    with TestClient(app).websocket_connect("/ws/talk", headers=ORIGIN) as socket:
        assert error_of(socket) == "time_limit"


def test_guest_is_told_when_speech_breaks(call):
    call.socket.send_bytes(b"broken:")

    assert call.until("error")[-1]["code"] == "speech"


def test_guest_is_told_when_speech_cannot_start(monkeypatch):
    async def refuse(self):
        raise DeepgramError("status 402")

    monkeypatch.setattr(FakeEars, "__aenter__", refuse)
    with TestClient(app).websocket_connect("/ws/talk", headers=ORIGIN) as socket:
        assert error_of(socket) == "speech"


def test_stop_ends_the_conversation_quietly(call):
    call.socket.send_text("not json")
    call.socket.send_json({"type": "stop"})

    assert call.socket.receive()["type"] == "websocket.close"


def test_nothing_starts_before_the_browser_is_ready(monkeypatch):
    monkeypatch.setattr(agent, "START_SECONDS", 0.05)
    with TestClient(app).websocket_connect("/ws/talk", headers=ORIGIN) as socket:
        assert socket.receive()["type"] == "websocket.close"


def test_config_shows_what_is_available(aria, monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(settings, "deepgram_api_key", SecretStr("secret-key"))
    assert [m["enabled"] for m in client.get("/api/config").json()["modes"]] == [False, False]

    aria()
    response = client.get("/api/config")
    assert [(m["id"], m["enabled"]) for m in response.json()["modes"]] == [("standard", True), ("low", True)]
    assert response.json()["max_minutes"] == 15
    assert "secret-key" not in response.text

    monkeypatch.setattr(settings, "deepgram_api_key", SecretStr(""))
    assert [m["enabled"] for m in client.get("/api/config").json()["modes"]] == [False, False]


# --- Sentences --------------------------------------------------------------


def split(*pieces):
    splitter = brain.SentenceSplitter()
    return [s for piece in pieces for s in splitter.add(piece)] + [splitter.rest()]


@pytest.mark.parametrize(
    ("pieces", "sentences"),
    [
        (["Hel", "lo. How", " are you?"], ["Hello.", "How are you?"]),
        (["Check-in is at 2 p.m. and", " it's ₹14,280.50 in all."], ["Check-in is at 2 p.m. and it's ₹14,280.50 in all."]),
        (["Hello Mr. Rao. Welcome!\nTea?"], ["Hello Mr. Rao.", "Welcome!", "Tea?"]),
        (['She said "yes." Good.'], ['She said "yes."', "Good."]),
        ([], [""]),
    ],
)
def test_text_is_cut_into_sentences(pieces, sentences):
    assert split(*pieces) == sentences
