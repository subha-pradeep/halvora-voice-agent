"""Try the booking tools by hand: check, book, look up and cancel.

Run it from the backend folder with: .venv/bin/python try_booking.py
It uses your local database, so the booking is saved there.
"""

import asyncio
import json
from datetime import timedelta

from app import db
from app.pricing import now_in_india
from app.sessions import ChatSession
from app.tools import run_tool


async def use(name: str, arguments: dict, session: ChatSession) -> dict:
    print(f"\n> {name} {json.dumps(arguments)}")
    result = await run_tool(name, arguments, session)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


async def main() -> None:
    db.create_tables()
    session = ChatSession()
    session.start_turn()

    check_in = now_in_india().date() + timedelta(days=30)
    stay = {
        "hotel": "mumbai",
        "check_in": check_in.isoformat(),
        "check_out": (check_in + timedelta(days=2)).isoformat(),
    }
    await use("check_availability", stay, session)

    guest = {"guests": 2, "guest_name": "Test Guest", "phone": "9876543210"}
    room = {"room_type": "harbour", "rate_plan": "saver"}
    booking = await use("create_booking", stay | room | guest, session)
    if "error" in booking:
        return

    who = {"confirmation_code": booking["confirmation_code"], "phone_last4": "3210"}
    await use("lookup_booking", who | {"phone_last4": "0000"}, session)
    quote = await use("cancel_booking", who, session)

    print("\nTrying to cancel before the guest has answered:")
    await use("cancel_booking", who | {"confirm": True}, session)

    answer = input(f"\nThe fee is ₹{quote['cancellation_fee']}. Cancel the booking? (y/n) ")
    session.start_turn()
    if answer.strip().lower() == "y":
        await use("cancel_booking", who | {"confirm": True}, session)
    await use("lookup_booking", who, session)


if __name__ == "__main__":
    asyncio.run(main())
