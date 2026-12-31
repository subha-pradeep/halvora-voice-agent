"""What we remember about each conversation. Kept in memory only."""

import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

MAX_FAILED_LOOKUPS = 5
MAX_HISTORY_TURNS = 12


@dataclass(frozen=True)
class PendingCancellation:
    """A cancellation whose fee the guest has been told, but not yet agreed to."""

    confirmation_code: str
    fee: Decimal
    turn: int
    expires_at: datetime


@dataclass
class Turn:
    guest: str
    aria: str = ""
    tool_notes: list[str] = field(default_factory=list)


@dataclass
class ChatSession:
    ip: str = "unknown"
    turn: int = 0  # goes up by one each time the guest speaks
    failed_lookups: int = 0
    pending_cancellation: PendingCancellation | None = None
    history: list[Turn] = field(default_factory=list)
    busy: bool = False  # Aria is answering right now
    last_used: float = 0.0

    def start_turn(self) -> None:
        self.turn += 1

    def remember(self, turn: Turn) -> None:
        self.history.append(turn)
        del self.history[:-MAX_HISTORY_TURNS]

    def interrupted(self) -> None:
        """The guest spoke before Aria had finished."""
        if self.history:
            last = self.history[-1]
            last.aria = f"{last.aria.strip()} (interrupted here)".strip()
        # The guest may not have heard the fee, so it has to be quoted again
        pending = self.pending_cancellation
        if pending and pending.turn == self.turn:
            self.pending_cancellation = None

    def take_back(self, turn_before: int) -> bool:
        """The guest was only pausing, and Aria hasn't made a sound yet.

        Forgets the half turn, so that the whole sentence can be answered.
        Not if a tool was used, because that has really happened.
        """
        if self.turn == turn_before:  # she hadn't even started
            return True
        if self.history[-1].tool_notes:
            return False
        self.history.pop()
        return True

    @property
    def lookups_blocked(self) -> bool:
        return self.failed_lookups >= MAX_FAILED_LOOKUPS


class SessionStore:
    """All open conversations. Forgets quiet ones, so memory can't fill up."""

    def __init__(self, max_sessions: int = 1000, idle_seconds: int = 30 * 60) -> None:
        self.max_sessions = max_sessions
        self.idle_seconds = idle_seconds
        self.sessions: dict[str, ChatSession] = {}

    def open(self, session_id: str | None, ip: str) -> tuple[str, ChatSession]:
        """Continues a conversation, or starts one if the id is unknown.

        We always choose the id ourselves. If visitors could, someone might
        pick an easy one, and others could join their conversation.
        """
        now = time.monotonic()
        oldest = now - self.idle_seconds
        self.sessions = {
            key: chat for key, chat in self.sessions.items() if chat.last_used > oldest or chat.busy
        }
        if session_id not in self.sessions:
            if len(self.sessions) >= self.max_sessions:
                del self.sessions[min(self.sessions, key=lambda key: self.sessions[key].last_used)]
            session_id = secrets.token_urlsafe(16)
            self.sessions[session_id] = ChatSession(ip=ip)
        session = self.sessions[session_id]
        session.last_used = now
        return session_id, session
