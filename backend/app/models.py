"""Database tables."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Column, DateTime, Dialect, Numeric, String, UniqueConstraint
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel


class Money(TypeDecorator):
    """An exact amount with 2 decimal places.

    PostgreSQL has an exact number type. SQLite would turn the amount into a
    float, so there we store it as text.
    """

    impl = Numeric(12, 2)
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(16))
        return dialect.type_descriptor(Numeric(12, 2))

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        return str(value) if dialect.name == "sqlite" else value

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(value)


def utc_now() -> datetime:
    return datetime.now(UTC)


class Booking(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    confirmation_code: str = Field(unique=True, index=True, max_length=9)
    hotel: str
    room_type: str
    check_in: date
    check_out: date
    guests: int
    rate_plan: str
    guest_name: str
    phone: str
    # One entry a night: date, price, GST percent and tax
    nightly_breakdown: list[dict[str, Any]] = Field(sa_column=Column(JSON, nullable=False))
    subtotal: Decimal = Field(sa_type=Money)
    tax: Decimal = Field(sa_type=Money)
    total: Decimal = Field(sa_type=Money)
    status: str = "confirmed"  # or "cancelled"
    cancellation_fee: Decimal | None = Field(default=None, sa_type=Money)
    created_at: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class RoomNight(SQLModel, table=True):
    """How many rooms of one type are booked on one night."""

    __table_args__ = (UniqueConstraint("hotel", "room_type", "night"),)

    id: int | None = Field(default=None, primary_key=True)
    hotel: str
    room_type: str
    night: date
    booked: int = 0


class Metric(SQLModel, table=True):
    """Timings for one voice turn, in milliseconds."""

    id: int | None = Field(default=None, primary_key=True)
    platform: str
    mode: str
    voice_to_voice_ms: int | None = None
    end_of_turn_ms: int | None = None
    llm_ttft_ms: int | None = None
    tts_ttfb_ms: int | None = None
    response_ms: int | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    fallback_used: bool = False
    created_at: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class CallbackRequest(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    phone: str
    name: str
    reason: str
    ip: str
    status: str = "new"
    created_at: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))
