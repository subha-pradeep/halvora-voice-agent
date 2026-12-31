"""What we remember about one conversation, for the safety rules."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

MAX_FAILED_LOOKUPS = 5


@dataclass(frozen=True)
class PendingCancellation:
    """A cancellation whose fee the guest has been told, but not yet agreed to."""

    confirmation_code: str
    fee: Decimal
    turn: int
    expires_at: datetime


@dataclass
class ChatSession:
    ip: str = "unknown"
    turn: int = 0  # goes up by one each time the guest speaks
    failed_lookups: int = 0
    pending_cancellation: PendingCancellation | None = None

    def start_turn(self) -> None:
        self.turn += 1

    @property
    def lookups_blocked(self) -> bool:
        return self.failed_lookups >= MAX_FAILED_LOOKUPS
