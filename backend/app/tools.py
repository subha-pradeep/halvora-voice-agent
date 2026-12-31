"""The actions Aria can take for a guest.

Every tool checks its own inputs and returns a short dictionary. The language
model is never trusted: the safety rules are enforced here, in code.
"""

import asyncio
import logging
import re
import secrets
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from functools import cache
from typing import Annotated, Any, Literal, NamedTuple

from pydantic import AfterValidator, BaseModel, Field, ValidationError, model_validator
from sqlalchemy import func, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session, select

from app import db, kb
from app.data.hotel_data import HOTELS
from app.models import Booking, CallbackRequest, RoomNight
from app.pricing import (
    cancellation_fee,
    check_in_moment,
    now_in_india,
    price_stay,
    stay_nights,
)
from app.sessions import ChatSession, PendingCancellation

logger = logging.getLogger(__name__)

MAX_NIGHTS = 30
MAX_DAYS_AHEAD = 365
CANCEL_CONFIRM_MINUTES = 5

# No 0/O or 1/I/L, which are easy to mix up when read aloud
CODE_LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_ATTEMPTS = 5

HOTELS_BY_ID = {hotel["id"]: hotel for hotel in HOTELS}


class ToolError(Exception):
    """A problem we can explain to the guest."""


# --- Input checks -----------------------------------------------------------


def clean_phone(value: str) -> str:
    """'98765 43210' -> '+919876543210'"""
    digits = re.sub(r"[\s().-]", "", value)
    match = re.fullmatch(r"(?:\+?91|0)?([6-9]\d{9})", digits, re.ASCII)
    if not match:
        raise ValueError("Phone must be a 10-digit Indian mobile number")
    return f"+91{match[1]}"


def clean_code(value: str) -> str:
    """'hlv 7k2mq' -> 'HLV-7K2MQ'"""
    match = re.fullmatch(r"HLV([A-Z0-9]{5})", re.sub(r"[\s-]", "", value.upper()), re.ASCII)
    if not match:
        raise ValueError("Confirmation code must be HLV- followed by 5 letters or numbers")
    return f"HLV-{match[1]}"


def clean_last4(value: str) -> str:
    digits = re.sub(r"[\s-]", "", value)
    if not re.fullmatch(r"\d{4}", digits, re.ASCII):
        raise ValueError("Give the last 4 digits of the phone number")
    return digits


def clean_text(value: str) -> str:
    text = " ".join(value.split())
    if not text:
        raise ValueError("This can't be empty")
    return text


HotelId = Literal["goa", "udaipur", "munnar", "mumbai"]
Phone = Annotated[str, AfterValidator(clean_phone)]
Code = Annotated[str, AfterValidator(clean_code)]
Last4 = Annotated[str, AfterValidator(clean_last4)]
Name = Annotated[str, Field(max_length=80), AfterValidator(clean_text)]


class StayInput(BaseModel):
    hotel: HotelId
    check_in: date
    check_out: date

    @model_validator(mode="after")
    def check_dates(self) -> "StayInput":
        today = now_in_india().date()
        if self.check_in < today:
            raise ValueError(f"Check-in is in the past. Today is {today}")
        if self.check_out <= self.check_in:
            raise ValueError("Check-out must be after check-in")
        if (self.check_out - self.check_in).days > MAX_NIGHTS:
            raise ValueError(f"A stay can be at most {MAX_NIGHTS} nights")
        if self.check_in > today + timedelta(days=MAX_DAYS_AHEAD):
            raise ValueError("Check-in can be at most one year ahead")
        return self


class AvailabilityInput(StayInput):
    guests: int | None = Field(default=None, ge=1)


class CreateBookingInput(StayInput):
    room_type: str
    guests: int = Field(ge=1)
    rate_plan: Literal["flexible", "saver"]
    guest_name: Name
    phone: Phone


class LookupInput(BaseModel):
    confirmation_code: Code
    phone_last4: Last4


class CancelInput(LookupInput):
    confirm: bool = False


class CallbackInput(BaseModel):
    phone: Phone
    name: Name
    reason: Annotated[str, Field(max_length=300), AfterValidator(clean_text)]


class SearchInput(BaseModel):
    query: Annotated[str, Field(max_length=kb.MAX_QUERY_LENGTH), AfterValidator(clean_text)]


def explain(error: ValidationError) -> str:
    """Turns Pydantic's error list into one short message, without the values."""
    messages = []
    for item in error.errors(include_input=False, include_url=False):
        field = ".".join(str(part) for part in item["loc"])
        message = item["msg"].removeprefix("Value error, ")
        messages.append(f"{field}: {message}" if field else message)
    return "; ".join(messages)


# --- Shared helpers ---------------------------------------------------------


def money(amount: Decimal) -> str:
    """Rupees as text, without needless zeros: '9440' or '9440.50'"""
    return f"{amount:.0f}" if amount == amount.to_integral_value() else f"{amount:.2f}"


def find_room(hotel_id: str, room_type: str) -> dict[str, Any]:
    """Finds a room by its id or its name."""
    rooms = HOTELS_BY_ID[hotel_id]["rooms"]
    wanted = room_type.strip().lower()
    for room in rooms:
        if wanted in (room["id"], room["name"].lower()):
            return room
    choices = ", ".join(room["id"] for room in rooms)
    raise ToolError(f"room_type must be one of: {choices}")


def booking_summary(booking: Booking) -> dict[str, Any]:
    room = find_room(booking.hotel, booking.room_type)
    summary = {
        "confirmation_code": booking.confirmation_code,
        "status": booking.status,
        "hotel": HOTELS_BY_ID[booking.hotel]["name"],
        "room": room["name"],
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "guests": booking.guests,
        "rate_plan": booking.rate_plan,
        "subtotal": money(booking.subtotal),
        "gst": money(booking.tax),
        "total": money(booking.total),
    }
    if booking.cancellation_fee is not None:
        summary["cancellation_fee"] = money(booking.cancellation_fee)
    return summary


# --- Tools ------------------------------------------------------------------


def check_availability(data: AvailabilityInput, session: ChatSession) -> dict[str, Any]:
    hotel = HOTELS_BY_ID[data.hotel]
    rooms = [r for r in hotel["rooms"] if data.guests is None or r["max_guests"] >= data.guests]
    if not rooms:
        largest = max(room["max_guests"] for room in hotel["rooms"])
        raise ToolError(f"The largest room here is for {largest} guests. Suggest booking two rooms")

    # The busiest night decides how many rooms are free for the whole stay
    busiest = (
        select(RoomNight.room_type, func.max(RoomNight.booked))
        .where(
            RoomNight.hotel == data.hotel,
            RoomNight.night >= data.check_in,
            RoomNight.night < data.check_out,
        )
        .group_by(RoomNight.room_type)
    )
    with db.open_session() as database:
        booked = dict(database.exec(busiest).all())

    available, sold_out = [], []
    for room in rooms:
        left = room["total_rooms"] - booked.get(room["id"], 0)
        if left <= 0:
            sold_out.append(room["name"])
            continue
        totals = {
            plan: money(price_stay(room["base_price"], data.check_in, data.check_out, plan).total)
            for plan in ("flexible", "saver")
        }
        available.append(
            {
                "room_type": room["id"],
                "name": room["name"],
                "max_guests": room["max_guests"],
                "rooms_left": left,
                "total_with_gst": totals,
            }
        )
    return {
        "hotel": hotel["name"],
        "nights": (data.check_out - data.check_in).days,
        "available": available,
        "sold_out": sold_out,
    }


def reserve_night(database: Session, hotel: str, room: dict[str, Any], night: date) -> None:
    """Takes one room for one night, or raises ToolError if none is left."""
    # Make sure the row exists. If two bookings try at once, one is ignored.
    insert = postgresql.insert if database.get_bind().dialect.name == "postgresql" else sqlite.insert
    database.exec(
        insert(RoomNight)
        .values(hotel=hotel, room_type=room["id"], night=night, booked=0)
        .on_conflict_do_nothing(index_elements=["hotel", "room_type", "night"])
    )
    # The check and the change are one statement, so nobody can get in between
    result = database.exec(
        update(RoomNight)
        .where(
            RoomNight.hotel == hotel,
            RoomNight.room_type == room["id"],
            RoomNight.night == night,
            RoomNight.booked < room["total_rooms"],
        )
        .values(booked=RoomNight.booked + 1)
    )
    if result.rowcount == 0:
        raise ToolError(f"{room['name']} is sold out on {night}. Nothing was booked")


def create_booking(data: CreateBookingInput, session: ChatSession) -> dict[str, Any]:
    room = find_room(data.hotel, data.room_type)
    if data.guests > room["max_guests"]:
        raise ToolError(f"{room['name']} is for up to {room['max_guests']} guests")

    price = price_stay(room["base_price"], data.check_in, data.check_out, data.rate_plan)
    breakdown = [
        {
            "date": night.night.isoformat(),
            "price": str(night.price),
            "gst_percent": night.gst_percent,
            "tax": str(night.tax),
        }
        for night in price.nights
    ]

    for _ in range(CODE_ATTEMPTS):
        code = "HLV-" + "".join(secrets.choice(CODE_LETTERS) for _ in range(5))
        # Leaving this block without a commit undoes everything in it
        with db.open_session() as database:
            for night in stay_nights(data.check_in, data.check_out):
                reserve_night(database, data.hotel, room, night)
            booking = Booking(
                confirmation_code=code,
                hotel=data.hotel,
                room_type=room["id"],
                check_in=data.check_in,
                check_out=data.check_out,
                guests=data.guests,
                rate_plan=data.rate_plan,
                guest_name=data.guest_name,
                phone=data.phone,
                nightly_breakdown=breakdown,
                subtotal=price.subtotal,
                tax=price.tax,
                total=price.total,
            )
            database.add(booking)
            try:
                database.commit()
            except IntegrityError:
                continue  # this code is already taken, so try another
            return booking_summary(booking)
    raise RuntimeError("Could not find a free confirmation code")


def find_booking(database: Session, data: LookupInput, session: ChatSession) -> Booking:
    """Finds a booking only if both the code and the phone digits match."""
    if session.lookups_blocked:
        raise ToolError("Too many failed tries. Bookings can't be opened in this conversation")

    booking = database.exec(
        select(Booking).where(Booking.confirmation_code == data.confirmation_code)
    ).first()
    if booking is None or not secrets.compare_digest(booking.phone[-4:], data.phone_last4):
        session.failed_lookups += 1
        # The same message for both, so nobody learns which part was right
        raise ToolError("No booking found with that code and those phone digits")
    return booking


def lookup_booking(data: LookupInput, session: ChatSession) -> dict[str, Any]:
    with db.open_session() as database:
        return booking_summary(find_booking(database, data, session))


def cancel_booking(data: CancelInput, session: ChatSession) -> dict[str, Any]:
    now = now_in_india()
    with db.open_session() as database:
        booking = find_booking(database, data, session)
        if booking.status == "cancelled":
            raise ToolError("This booking is already cancelled")
        if now >= check_in_moment(booking.check_in):
            raise ToolError("This stay has already started, so only the hotel can change it")

        if not data.confirm:
            return quote_cancellation(booking, session)

        pending = session.pending_cancellation
        if (
            pending is None
            or pending.confirmation_code != booking.confirmation_code
            or now >= pending.expires_at
        ):
            raise ToolError("Not cancelled. First call this without confirm and tell the guest the fee")
        if pending.turn >= session.turn:
            raise ToolError("Not cancelled. Tell the guest the fee and wait for their reply")

        release_rooms(database, booking, pending.fee)
        database.commit()
        session.pending_cancellation = None
        return {
            "confirmation_code": booking.confirmation_code,
            "status": "cancelled",
            "cancellation_fee": money(pending.fee),
        }


def quote_cancellation(booking: Booking, session: ChatSession) -> dict[str, Any]:
    """Step 1: works out the fee and remembers it. Changes nothing."""
    now = now_in_india()
    first = booking.nightly_breakdown[0]
    fee = cancellation_fee(
        booking.rate_plan,
        booking.check_in,
        first_night=Decimal(first["price"]) + Decimal(first["tax"]),
        total=booking.total,
        now=now,
    )
    session.pending_cancellation = PendingCancellation(
        confirmation_code=booking.confirmation_code,
        fee=fee,
        turn=session.turn,
        expires_at=now + timedelta(minutes=CANCEL_CONFIRM_MINUTES),
    )
    return {
        "confirmation_code": booking.confirmation_code,
        "status": "not cancelled yet",
        "cancellation_fee": money(fee),
        "next": "Tell the guest the fee. Only if they agree, call again with confirm=true",
    }


def release_rooms(database: Session, booking: Booking, fee: Decimal) -> None:
    """Step 2: marks the booking as cancelled and frees its nights."""
    # Only one request can change "confirmed", so the rooms are freed only once
    result = database.exec(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == "confirmed")
        .values(status="cancelled", cancellation_fee=fee)
    )
    if result.rowcount == 0:
        raise ToolError("This booking is already cancelled")

    # In date order, the same as booking, so the two can't block each other
    for night in stay_nights(booking.check_in, booking.check_out):
        database.exec(
            update(RoomNight)
            .where(
                RoomNight.hotel == booking.hotel,
                RoomNight.room_type == booking.room_type,
                RoomNight.night == night,
                RoomNight.booked > 0,
            )
            .values(booked=RoomNight.booked - 1)
        )


def request_callback(data: CallbackInput, session: ChatSession) -> dict[str, Any]:
    with db.open_session() as database:
        database.add(
            CallbackRequest(phone=data.phone, name=data.name, reason=data.reason, ip=session.ip)
        )
        database.commit()
    return {"status": "saved", "next": "Say that the team will call back"}


def search_hotel_info(data: SearchInput, session: ChatSession) -> dict[str, Any]:
    chunks = kb.search(data.query)
    if not chunks:
        return {"results": [], "next": "Say that you don't have this information. Don't guess"}
    return {"results": [{"title": chunk.title, "text": chunk.text} for chunk in chunks]}


class Tool(NamedTuple):
    input_model: type[BaseModel]
    run: Callable[..., dict[str, Any]]
    description: str  # tells the language model when to use it


TOOLS = {
    "check_availability": Tool(
        AvailabilityInput,
        check_availability,
        "Free rooms and total prices for a hotel and dates.",
    ),
    "create_booking": Tool(
        CreateBookingInput,
        create_booking,
        "Books a room. Only after the guest has said yes to every detail and the total. "
        "room_type is the id from check_availability.",
    ),
    "lookup_booking": Tool(LookupInput, lookup_booking, "Finds a booking."),
    "cancel_booking": Tool(
        CancelInput,
        cancel_booking,
        "Without confirm: returns the fee and changes nothing. With confirm true: cancels. "
        "Only after the guest has heard the fee and agreed.",
    ),
    "search_hotel_info": Tool(
        SearchInput,
        search_hotel_info,
        "Searches policies, amenities, dining, packages, local tips and FAQs.",
    ),
    "request_callback": Tool(
        CallbackInput, request_callback, "Asks the hotel team to phone the guest."
    ),
}

# The parts of a schema that a model needs. The rest only costs tokens.
SCHEMA_KEYS = ("type", "enum", "format")


@cache
def tool_schemas() -> list[dict[str, Any]]:
    """Describes the tools to a language model, from the same input checks."""
    schemas = []
    for name, tool in TOOLS.items():
        full = tool.input_model.model_json_schema()
        properties = {}
        for field, details in full["properties"].items():
            # An optional field is listed as [its type, null]
            details = details.get("anyOf", [details])[0]
            properties[field] = {key: details[key] for key in SCHEMA_KEYS if key in details}
        parameters = {
            "type": "object",
            "properties": properties,
            "required": full.get("required", []),
        }
        schemas.append({"name": name, "description": tool.description, "parameters": parameters})
    return schemas


async def run_tool(name: str, arguments: dict[str, Any], session: ChatSession) -> dict[str, Any]:
    """Runs one tool. Problems come back as {"error": ...}, never as exceptions."""
    if name not in TOOLS:
        return {"error": f"Unknown tool: {name}"}
    tool = TOOLS[name]
    try:
        data = tool.input_model.model_validate(arguments)
        # In a separate thread, so the database never holds up live audio
        return await asyncio.to_thread(tool.run, data, session)
    except ValidationError as error:
        return {"error": explain(error)}
    except ToolError as error:
        return {"error": str(error)}
    except (SQLAlchemyError, RuntimeError):
        logger.exception("Tool %s failed", name)
        return {"error": "Something went wrong on our side. Nothing was changed"}
