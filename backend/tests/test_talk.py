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
from app.deepgram import DeepgramError, Final, Interim, PhraseCache, SpeechStarted, Spoken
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
    seconds_behind = 0

    def __init__(self, **options):
        super().__init__(**options)
        self.quiet = asyncio.Event()
        self.quiet.set()

    async def send(self, sound):
        kind, _, text = sound.decode().partition(":")
        self.queue.put_nowait(
            {
                "started": SpeechStarted(),
                "interim": Interim(text),
                "final": Final(text, ended_ms_ago=300),
                # The turn has ended, but the guest is already talking again
                "half": Final(text, ended_ms_ago=0),
                "broken": DeepgramError("connection lost"),
            }[kind]
        )

    async def events(self):
        async for event in super().events():
            if isinstance(event, Final):
                self.quiet.set() if event.ended_ms_ago else self.quiet.clear()
            yield event


class FakeVoice(FakeSpeech):
    unspoken = False
    waiting = 0
    finishes = True
    clears = 0

    async def speak(self, text):
        self.unspoken = True
        self.waiting += 1
        self.queue.put_nowait(text.encode())

    async def events(self):
        async for sound in super().events():
            yield sound
            self.waiting -= 1
            if self.waiting == 0 and self.finishes:
                self.unspoken = False
                yield Spoken()

    async def clear(self):
        FakeVoice.clears += 1


@pytest.fixture(autouse=True)
def fake_speech(monkeypatch):
    monkeypatch.setattr(cascade, "SpeechToText", FakeEars)
    monkeypatch.setattr(cascade, "TextToSpeech", FakeVoice)
    monkeypatch.setattr(FakeVoice, "clears", 0)
    monkeypatch.setattr(cascade, "phrases", PhraseCache(GREETING, FILLER, APOLOGY))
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

    def until_turn_ends(self, last_sound):
        """The timings can arrive before, between or after the sounds."""
        got = self.until("turn_metrics")
        if {"type": "sound", "text": last_sound} not in got:
            got += self.until_sound(last_sound)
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
    got = call.until_turn_ends("Would you like to stay there?")

    assert {"type": "transcript_interim", "text": "is there"} in got
    assert {"type": "transcript_final", "text": "Is there a pool?"} in got
    assert said(got) == ["Goa has a pool.", "Would you like to stay there?"]
    assert [m["text"] for m in got if m["type"] == "sound"][-2:] == said(got)
    assert f"Aria: {GREETING}" in llm.prompts[0].user

    [metrics] = [m for m in got if m["type"] == "turn_metrics"]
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


def test_timings_do_not_wait_for_the_voice_to_finish(aria, call, monkeypatch):
    # The guest may interrupt or hang up before that
    monkeypatch.setattr(FakeVoice, "finishes", False)
    aria(["Goa has a pool."])
    call.say("Is there a pool?")

    assert len([m for m in call.until("turn_metrics") if m["type"] == "turn_metrics"]) == 1


def test_timings_wait_for_the_end_of_the_answer(aria, call, monkeypatch):
    async def slow(prompt):
        yield "Goa has a pool. "
        await asyncio.sleep(0.05)
        yield " "

    monkeypatch.setattr(aria(), "stream", slow)
    call.say("Is there a pool?")
    got = call.until("turn_metrics")

    assert {"type": "sound", "text": "Goa has a pool."} in got
    assert got[-1]["provider"] == "gemini"


def test_timings_wait_for_the_first_sound(aria, call, monkeypatch):
    play = cascade.CascadeSession.play

    async def late(self, sound):
        await asyncio.sleep(0.05)
        await play(self, sound)

    monkeypatch.setattr(cascade.CascadeSession, "play", late)
    aria(["Goa has a pool."])
    call.say("Is there a pool?")

    assert call.until("turn_metrics")[-1]["response_ms"] >= 50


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


def wait_until(condition):
    for _ in range(200):
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("it never happened")


def test_a_pause_in_the_middle_of_a_sentence(aria, call):
    llm = aria(["SILENCE"], ["Two nights in Goa."], ["You're welcome."])
    call.say("I'd like a room in Goa.")
    wait_until(lambda: llm.prompts)
    call.say("For two nights.")
    call.until_sound("Two nights in Goa.")

    user = llm.prompts[1].user
    assert "The guest now says: I'd like a room in Goa. For two nights." in user
    assert "Guest: I'd like" not in user

    call.say("Thank you.")
    call.until_sound("You're welcome.")
    assert "The guest now says: Thank you." in llm.prompts[2].user


def test_aria_does_not_start_while_the_guest_is_talking(aria, call):
    llm = aria(["No problem."], ["No pets there."])
    call.socket.send_bytes(b"half:Sorry.")
    wait_until(lambda: llm.prompts)
    time.sleep(0.05)
    call.say("What about Mumbai?")
    got = call.until_sound("No pets there.")

    assert [m["text"] for m in got if m["type"] == "sound"] == ["No pets there."]
    assert "The guest now says: Sorry. What about Mumbai?" in llm.prompts[1].user


def test_noise_does_not_silence_aria(aria, call, monkeypatch):
    monkeypatch.setattr(cascade, "MAX_HOLD_SECONDS", 0.05)
    aria(["Goa has a pool."])
    call.socket.send_bytes(b"half:Is there a pool?")

    call.until_sound("Goa has a pool.")


def test_the_question_is_not_lost_if_a_word_was_nothing(aria, call):
    llm = aria(["SILENCE"], ["Yes, it does."])
    call.say("Does Goa have a pool?")
    wait_until(lambda: llm.prompts)
    call.socket.send_bytes(b"interim:uh")
    call.say("")
    call.until_sound("Yes, it does.")

    assert "The guest now says: Does Goa have a pool?" in llm.prompts[1].user


def test_nothing_is_answered_if_nothing_was_said(aria, call):
    llm = aria(["Yes."])
    call.say("")
    call.say("Is there a pool?")
    call.until_sound("Yes.")

    assert len(llm.prompts) == 1


def test_a_turn_with_a_tool_is_never_taken_back():
    session = ChatSession(turn=2, history=[Turn("Yes, book it", tool_notes=["used create_booking"])])

    assert not session.take_back(turn_before=1)
    assert len(session.history) == 1
    assert session.take_back(turn_before=2)  # the next turn hadn't started
    assert len(session.history) == 1


# --- Ready-made phrases -----------------------------------------------------


def test_ready_made_phrases_are_played_without_the_live_voice(aria, monkeypatch):
    for text, sound in ((GREETING, b"ready greeting"), (FILLER, b"ready filler")):
        cascade.phrases.sounds[text, 24000] = sound
    spoken = []
    speak = FakeVoice.speak

    async def listen_in(self, text):
        spoken.append(text)
        await speak(self, text)

    monkeypatch.setattr(FakeVoice, "speak", listen_in)
    aria([ToolCall("1", "search_hotel_info", {"query": "spa"})], ["In Munnar."])
    with TestClient(app).websocket_connect("/ws/talk", headers=ORIGIN) as socket:
        socket.send_json({"type": "start"})
        call = Call(socket)
        assert call.until("sound")[1:] == [
            {"type": "agent_text", "text": GREETING},
            {"type": "sound", "text": "ready greeting"},
        ]
        call.say("Is there a spa?")
        got = call.until_turn_ends("In Munnar.")

    assert [m["text"] for m in got if m["type"] == "sound"] == ["ready filler", "In Munnar."]
    assert spoken == ["In Munnar."]
    [metrics] = [m for m in got if m["type"] == "turn_metrics"]
    assert metrics["tts_ttfb_ms"] is None  # nothing had to be spoken live


async def test_a_ready_made_phrase_does_not_overtake_live_words():
    cascade.phrases.sounds[APOLOGY, 24000] = b"ready"
    session = cascade.CascadeSession(None, PROFILES["standard"], {}, ChatSession())
    session.tell = lambda *_, **__: asyncio.sleep(0)
    await session.say("Your room is")
    await session.say(APOLOGY)

    assert session.voice.queue.get_nowait() == b"Your room is"
    assert session.voice.queue.get_nowait() == APOLOGY.encode()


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


def test_guest_is_told_when_the_connection_is_slow(aria, monkeypatch):
    monkeypatch.setattr(cascade, "CHECK_SECONDS", 0.01)
    monkeypatch.setattr(cascade, "SLOW_MESSAGE_SECONDS", 0.2)
    monkeypatch.setattr(FakeEars, "seconds_behind", 2.9)
    with TestClient(app).websocket_connect("/ws/talk", headers=ORIGIN) as socket:
        socket.send_json({"type": "start"})
        call = Call(socket)
        call.until_sound(GREETING)
        time.sleep(0.1)
        socket.send_bytes(b"interim:Hi")
        assert "connection" not in [m["type"] for m in call.until("transcript_interim")]

        monkeypatch.setattr(FakeEars, "seconds_behind", 3.1)
        started = time.monotonic()
        assert call.until("connection") == [{"type": "connection", "slow": True}]

        time.sleep(0.1)
        monkeypatch.setattr(FakeEars, "seconds_behind", 0.4)
        assert call.until("connection") == [{"type": "connection", "slow": False}]
        assert time.monotonic() - started >= 0.29  # it didn't flicker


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


def split(*pieces, start_with_clause=False):
    chunker = brain.Chunker(start_with_clause)
    return [chunk for piece in pieces for chunk in chunker.add(piece)] + [chunker.rest()]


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


@pytest.mark.parametrize(
    ("pieces", "chunks"),
    [
        (["I'm sorry to say", ", but no", " pets. Sorry, really."], ["I'm sorry to say,", "but no pets.", "Sorry, really."]),
        (["Yes, you can bring a dog, up to 15 kg."], ["Yes, you can bring a dog,", "up to 15 kg."]),
        (["Yes, you can. Tea, or perhaps some coffee, now?"], ["Yes, you can.", "Tea, or perhaps some coffee, now?"]),
        (["That will be ₹14,280 in all."], ["That will be ₹14,280 in all."]),
        (["It opens at 7 a.m. and closes late, usually."], ["It opens at 7 a.m. and closes late,", "usually."]),
    ],
)
def test_low_latency_starts_with_a_clause(pieces, chunks):
    assert split(*pieces, start_with_clause=True) == chunks


def test_only_low_latency_starts_with_a_clause(aria):
    answer = "You can bring a dog, up to 15 kg."
    for profile, first in (("standard", answer), ("low", "You can bring a dog,")):
        llm = aria([answer])
        app.dependency_overrides[get_llms] = lambda llm=llm: {"gemini": llm}
        with TestClient(app).websocket_connect(f"/ws/talk?profile={profile}", headers=ORIGIN) as socket:
            socket.send_json({"type": "start"})
            call = Call(socket)
            call.until("sound")
            call.say("Pets?")
            assert said(call.until("agent_text")) == [first]
