import json
from decimal import Decimal

import pytest
from sqlmodel import select

from app import db
from app.models import Booking, CallbackRequest, RoomNight
from app.tools import run_tool

pytestmark = pytest.mark.usefixtures("database", "clock")

STAY = {"hotel": "mumbai", "check_in": "2027-02-10", "check_out": "2027-02-12"}
BOOKING = STAY | {
    "room_type": "harbour",
    "guests": 2,
    "rate_plan": "flexible",
    "guest_name": "Asha Rao",
    "phone": "98765 43210",
}


def rows(table):
    with db.open_session() as database:
        return database.exec(select(table)).all()


async def rooms_left(session, room_type, **changes):
    result = await run_tool("check_availability", STAY | changes, session)
    return {room["room_type"]: room["rooms_left"] for room in result["available"]}.get(room_type, 0)


async def test_book_look_up_and_cancel(session):
    assert await rooms_left(session, "harbour") == 8

    booking = await run_tool("create_booking", BOOKING, session)
    assert booking["status"] == "confirmed"
    assert (booking["subtotal"], booking["gst"], booking["total"]) == ("16000", "2880", "18880")
    assert await rooms_left(session, "harbour") == 7

    who = {"confirmation_code": booking["confirmation_code"], "phone_last4": "3210"}
    assert await run_tool("lookup_booking", who, session) == booking

    quote = await run_tool("cancel_booking", who, session)
    assert (quote["status"], quote["cancellation_fee"]) == ("not cancelled yet", "0")
    assert (await run_tool("lookup_booking", who, session))["status"] == "confirmed"

    session.start_turn()
    done = await run_tool("cancel_booking", who | {"confirm": True}, session)
    assert done["status"] == "cancelled"
    assert (await run_tool("lookup_booking", who, session))["status"] == "cancelled"
    assert await rooms_left(session, "harbour") == 8


async def test_booking_is_saved_correctly(session):
    result = await run_tool("create_booking", BOOKING | {"rate_plan": "saver"}, session)

    [booking] = rows(Booking)
    assert booking.confirmation_code == result["confirmation_code"]
    assert booking.phone == "+919876543210"
    assert booking.total == Decimal("14280.00")
    assert booking.nightly_breakdown == [
        {"date": "2027-02-10", "price": "6800.00", "gst_percent": 5, "tax": "340.00"},
        {"date": "2027-02-11", "price": "6800.00", "gst_percent": 5, "tax": "340.00"},
    ]
    assert [night.booked for night in rows(RoomNight)] == [1, 1]


async def test_availability_shows_totals_with_gst(session):
    result = await run_tool("check_availability", STAY, session)

    harbour = next(room for room in result["available"] if room["room_type"] == "harbour")
    assert result["nights"] == 2
    assert harbour["total_with_gst"] == {"flexible": "18880", "saver": "14280"}


async def test_availability_only_offers_rooms_that_fit(session):
    result = await run_tool("check_availability", STAY | {"guests": 3}, session)
    assert [room["room_type"] for room in result["available"]] == ["studio-suite"]

    result = await run_tool("check_availability", STAY | {"guests": 9}, session)
    assert "3 guests" in result["error"]


async def test_the_next_guest_can_arrive_on_check_out_day(session):
    suite = BOOKING | {"hotel": "udaipur", "room_type": "heritage-suite"}
    for _ in range(2):
        assert "error" not in await run_tool("create_booking", suite, session)

    sold_out = await run_tool("check_availability", STAY | {"hotel": "udaipur"}, session)
    assert sold_out["sold_out"] == ["Heritage Suite"]

    after = suite | {"check_in": "2027-02-12", "check_out": "2027-02-13"}
    assert "error" not in await run_tool("create_booking", after, session)


async def test_one_full_night_books_nothing(session):
    suite = BOOKING | {"hotel": "udaipur", "room_type": "heritage-suite"}
    middle = suite | {"check_in": "2027-02-11", "check_out": "2027-02-12"}
    for _ in range(2):
        await run_tool("create_booking", middle, session)

    longer = suite | {"check_in": "2027-02-10", "check_out": "2027-02-13"}
    result = await run_tool("create_booking", longer, session)

    assert "sold out on 2027-02-11" in result["error"]
    assert len(rows(Booking)) == 2
    assert {str(n.night): n.booked for n in rows(RoomNight) if n.booked} == {"2027-02-11": 2}


async def test_callback_is_saved(session):
    result = await run_tool(
        "request_callback",
        {"phone": "9876543210", "name": "Asha", "reason": "Wedding group of 20"},
        session,
    )

    assert result["status"] == "saved"
    [saved] = rows(CallbackRequest)
    assert (saved.phone, saved.reason, saved.ip, saved.status) == (
        "+919876543210",
        "Wedding group of 20",
        "203.0.113.7",
        "new",
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"hotel": "paris"}, "hotel"),
        ({"check_in": "2027-01-09"}, "in the past"),
        ({"check_in": "2027-02-12", "check_out": "2027-02-10"}, "after check-in"),
        ({"check_out": "2027-02-10"}, "after check-in"),
        ({"check_in": "10 February"}, "check_in"),
        ({"check_out": "2027-04-10"}, "at most 30 nights"),
        ({"check_in": "2028-02-10", "check_out": "2028-02-12"}, "one year ahead"),
        ({"room_type": "penthouse"}, "city, harbour, studio-suite"),
        ({"guests": 0}, "guests"),
        ({"guests": 3}, "up to 2 guests"),
        ({"rate_plan": "free"}, "rate_plan"),
        ({"guest_name": "   "}, "guest_name"),
        ({"phone": "12345"}, "10-digit"),
        ({"phone": "1234567890"}, "10-digit"),
        ({"phone": "+1 987 654 3210"}, "10-digit"),
    ],
)
async def test_bad_details_get_a_clear_error_and_book_nothing(session, changes, message):
    result = await run_tool("create_booking", BOOKING | changes, session)

    assert message in result["error"]
    assert rows(Booking) == []


@pytest.mark.parametrize(
    "phone", ["9876543210", "+91 98765 43210", "09876543210", "91-9876543210"]
)
async def test_common_ways_to_give_a_phone_number(session, phone):
    await run_tool("create_booking", BOOKING | {"phone": phone}, session)

    assert rows(Booking)[0].phone == "+919876543210"


async def test_a_stay_can_start_today(session):
    today = {"check_in": "2027-01-10", "check_out": "2027-01-11"}

    assert "error" not in await run_tool("create_booking", BOOKING | today, session)


async def test_missing_details_and_unknown_tools(session):
    missing = await run_tool("create_booking", STAY, session)
    assert "guest_name" in missing["error"] and "phone" in missing["error"]
    assert "Unknown tool" in (await run_tool("delete_everything", {}, session))["error"]


async def test_every_result_can_be_sent_to_the_language_model(session):
    booking = await run_tool("create_booking", BOOKING, session)
    availability = await run_tool("check_availability", STAY, session)

    assert json.dumps([booking, availability])
