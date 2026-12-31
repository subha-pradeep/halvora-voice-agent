"""Chat with Aria in the terminal, with the real AI models.

Run it from the backend folder with: .venv/bin/python chat.py
Add the word low to use the faster mode: .venv/bin/python chat.py low
"""

import asyncio
import logging
import sys

from app import brain, db
from app.config import PROFILES
from app.llm import LLMError, get_llms
from app.sessions import ChatSession


async def main() -> None:
    profile = PROFILES[sys.argv[1] if len(sys.argv) > 1 else "standard"]
    llms = get_llms()
    if not llms:
        print("Add GEMINI_API_KEY or GROQ_API_KEY to the .env file first.")
        return

    logging.basicConfig(level=logging.WARNING, format="   (%(message)s)")
    db.create_tables()
    session = ChatSession()
    print("Say hello to Aria. Press Enter on an empty line to stop.")

    while message := input("\nYou:  ").strip():
        print("Aria: ", end="", flush=True)
        try:
            async for event in brain.respond(session, message, profile, llms):
                if isinstance(event, brain.Text):
                    print(event.text, end="", flush=True)
                elif isinstance(event, brain.ToolUsed):
                    print(f"\n   [{brain.tool_note(event.name, event.result)}]")
                else:
                    note = ", as a fallback" if event.fallback_used else ""
                    print(f"\n   [answered by {event.provider}{note}]")
        except LLMError as error:
            print(f"\n   [no answer: {error}]")


if __name__ == "__main__":
    asyncio.run(main())
