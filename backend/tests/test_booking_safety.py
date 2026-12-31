from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy.exc import OperationalError
from sqlmodel import select

from app import db, tools
from app.models import Booking, RoomNight
from app.sessions import ChatSession
from app.tools import CancelInput, CreateBookingInput, ToolError, run_tool

pytestmark = pytest.mark.usefixtures("database", "clock")

# Udaipur has 2 Heritage Suites
SUITE = {
    "hotel": "udaipur",
    "room_type": "heritage-suite",
    "check_in": "2027-02-10",
    "check_out": "2027-02-13",
    "guests": 2,
    "rate_plan": "saver",
    "guest_name": "Asha Rao",
    "phone": "9876543210",
}


async def book(session, **changes):
    result = await run_tool("create_booking", SUITE | changes, session)
    return {"confirmation_code": result["confirmation_code"], "phone_last4": "3210"}


def booked_nights():
    with db.open_session() as database:
        return [night.booked for night in database.exec(select(RoomNight).order_by(RoomNight.night))]


def status_of(who):
    with db.open_session() as database:
        code = who["confirmation_code"]
        return database.exec(select(Booking.status).where(Booking.confirmation_code == code)).one()


def at_the_same_moment(jobs):
    """Runs every job in its own thread, all starting together."""
    barrier = Barrier(len(jobs))

    def run(job):
        barrier.wait()
        try:
            return job()
        except ToolError as error:
            return error

    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(run, jobs))


# --- Who is asking ----------------------------------------------------------


@pytest.mark.parametrize("tool", ["lookup_booking", "cancel_booking"])
async def test_wrong_code_and_wrong_digits_look_the_same(session, tool):
    who = await book(session)

    wrong_digits = await run_tool(tool, who | {"phone_last4": "0000"}, session)
    wrong_code = await run_tool(tool, who | {"confirmation_code": "HLV-ZZZZZ"}, session)

    assert wrong_digits == wrong_code
    assert "No booking found" in wrong_digits["error"]


async def test_five_failed_tries_block_both_tools(session):
    who = await book(session)
    for tool in ["lookup_booking", "cancel_booking"] * 2 + ["lookup_booking"]:
        result = await run_tool(tool, who | {"phone_last4": "0000"}, session)
        assert "No booking found" in result["error"]

    # Even the right details are refused now
    for tool in ("lookup_booking", "cancel_booking"):
        assert "Too many failed tries" in (await run_tool(tool, who, session))["error"]

    assert "error" not in await run_tool("lookup_booking", who, ChatSession())


async def test_a_successful_lookup_does_not_reset_the_count(session):
    who = await book(session)
    for _ in range(4):
        await run_tool("lookup_booking", who | {"phone_last4": "0000"}, session)
    await run_tool("lookup_booking", who, session)
    await run_tool("lookup_booking", who | {"phone_last4": "0000"}, session)

    assert "Too many" in (await run_tool("lookup_booking", who, session))["error"]


async def test_code_can_be_typed_loosely(session):
    who = await book(session)
    spoken = who["confirmation_code"].lower().replace("-", " ")

    assert "error" not in await run_tool("lookup_booking", who | {"confirmation_code": spoken}, session)


# --- Two-step cancellation --------------------------------------------------


async def test_confirm_without_step_one_is_refused(session):
    who = await book(session)
    session.start_turn()

    assert "Not cancelled" in (await run_tool("cancel_booking", who | {"confirm": True}, session))["error"]
    assert status_of(who) == "confirmed"


async def test_confirm_in_the_same_turn_is_refused(session):
    who = await book(session)
    await run_tool("cancel_booking", who, session)
    result = await run_tool("cancel_booking", who | {"confirm": True}, session)

    assert "wait for their reply" in result["error"]
    assert status_of(who) == "confirmed"

    session.start_turn()
    assert (await run_tool("cancel_booking", who | {"confirm": True}, session))["status"] == "cancelled"


async def test_confirm_after_five_minutes_is_refused(session, clock):
    who = await book(session)
    await run_tool("cancel_booking", who, session)
    session.start_turn()
    clock.now += timedelta(minutes=5)

    assert "Not cancelled" in (await run_tool("cancel_booking", who | {"confirm": True}, session))["error"]
    assert status_of(who) == "confirmed"


async def test_confirm_for_a_different_booking_is_refused(session):
    first, second = await book(session), await book(session)
    await run_tool("cancel_booking", first, session)
    session.start_turn()

    assert "Not cancelled" in (await run_tool("cancel_booking", second | {"confirm": True}, session))["error"]
    assert status_of(second) == "confirmed"


async def test_confirm_from_another_conversation_is_refused(session):
    who = await book(session)
    await run_tool("cancel_booking", who, session)
    other = ChatSession(turn=9)

    assert "Not cancelled" in (await run_tool("cancel_booking", who | {"confirm": True}, other))["error"]


async def test_fee_is_quoted_charged_and_saved(session):
    # Saver, a month ahead: half of 3 nights at 16,000 less 15%, plus 18% GST
    who = await book(session)
    quote = await run_tool("cancel_booking", who, session)
    session.start_turn()
    done = await run_tool("cancel_booking", who | {"confirm": True}, session)

    assert quote["cancellation_fee"] == done["cancellation_fee"] == "24072"
    assert (await run_tool("lookup_booking", who, session))["cancellation_fee"] == "24072"


async def test_a_stay_that_has_started_cannot_be_cancelled(session, clock):
    who = await book(session)
    clock.now = clock.now.replace(month=2, day=10, hour=14)

    assert "already started" in (await run_tool("cancel_booking", who, session))["error"]


async def test_cancelling_twice_frees_the_room_once(session):
    who = await book(session)
    await book(session)
    assert booked_nights() == [2, 2, 2]

    await run_tool("cancel_booking", who, session)
    session.start_turn()
    await run_tool("cancel_booking", who | {"confirm": True}, session)
    again = await run_tool("cancel_booking", who | {"confirm": True}, session)

    assert "already cancelled" in again["error"]
    assert booked_nights() == [1, 1, 1]


# --- Two guests at the same moment ------------------------------------------


@pytest.mark.parametrize("already_booked", [0, 1])
async def test_only_as_many_bookings_as_rooms(session, already_booked):
    for _ in range(already_booked):
        await book(session)
    data = CreateBookingInput.model_validate(SUITE)

    results = at_the_same_moment([lambda: tools.create_booking(data, ChatSession())] * 6)

    won = [r for r in results if isinstance(r, dict)]
    lost = [r for r in results if isinstance(r, ToolError)]
    assert len(won) == 2 - already_booked
    assert len(won) + len(lost) == 6
    assert all("sold out" in str(error) for error in lost)
    assert booked_nights() == [2, 2, 2]


async def test_two_cancellations_at_once_free_the_room_once(session):
    who = await book(session)
    await book(session)
    guests = [ChatSession(turn=1), ChatSession(turn=1)]
    for guest in guests:
        await run_tool("cancel_booking", who, guest)
        guest.start_turn()
    data = CancelInput(**who, confirm=True)

    results = at_the_same_moment([lambda g=guest: tools.cancel_booking(data, g) for guest in guests])

    assert sum(isinstance(r, dict) for r in results) == 1
    assert booked_nights() == [1, 1, 1]


# --- When something breaks --------------------------------------------------


async def test_a_used_confirmation_code_is_replaced(session, monkeypatch):
    letters = iter("AAAAA" + "AAAAA" + "BBBBB")
    monkeypatch.setattr(tools.secrets, "choice", lambda _: next(letters))

    assert (await book(session))["confirmation_code"] == "HLV-AAAAA"
    assert (await book(session))["confirmation_code"] == "HLV-BBBBB"
    assert booked_nights() == [2, 2, 2]


async def test_database_errors_are_hidden_from_guests_and_logs(session, monkeypatch, caplog):
    def broken(data, session):
        with db.open_session() as database:
            database.connection().exec_driver_sql("INSERT INTO nowhere VALUES (?)", (data.phone,))

    tool = tools.TOOLS["request_callback"]._replace(run=broken)
    monkeypatch.setitem(tools.TOOLS, "request_callback", tool)
    result = await run_tool(
        "request_callback", {"phone": "9876543210", "name": "Asha", "reason": "Hi"}, session
    )

    assert result == {"error": "Something went wrong on our side. Nothing was changed"}
    assert OperationalError.__name__ in caplog.text
    assert "9876543210" not in caplog.text
