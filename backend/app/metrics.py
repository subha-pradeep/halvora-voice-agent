"""Latency measurements: checked, saved and summed up for the dashboard.

Only timings are kept, never what anyone said.
"""

import math
from datetime import UTC, datetime
from statistics import median
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlmodel import delete, select

from app import db
from app.models import Metric

ModeName = Literal["standard", "low"]
Answers = Literal["all", "preferred", "fallback"]

MODES: tuple[ModeName, ...] = ("standard", "low")
MAX_TURNS = 500  # in each mode, newest first
RECENT_TURNS = 20

# A minute is far longer than any real answer takes
Milliseconds = Annotated[int, Field(strict=True, ge=0, le=60_000)]


class NewMetric(BaseModel):
    """One turn, as the browser reports it."""

    model_config = ConfigDict(extra="forbid")

    platform: Literal["web"]
    mode: ModeName
    voice_to_voice_ms: Milliseconds  # from the guest's last sound to Aria's first
    end_of_turn_ms: Milliseconds
    llm_ttft_ms: Milliseconds
    tts_ttfb_ms: Milliseconds | None  # None if the first sound was ready-made
    response_ms: Milliseconds
    llm_provider: str
    llm_model: str
    fallback_used: Annotated[bool, Field(strict=True)]

    @model_validator(mode="after")
    def is_possible(self) -> Self:
        """Each time contains the next one, so it can't be shorter."""
        if not self.voice_to_voice_ms >= self.response_ms >= self.llm_ttft_ms:
            raise ValueError("these timings are impossible together")
        return self


class Stages(BaseModel):
    end_of_turn_ms: int | None
    llm_ttft_ms: int | None
    tts_ttfb_ms: int | None


class ModeSummary(BaseModel):
    """All times are None if there are no turns yet."""

    mode: ModeName
    turns: int
    fallback_turns: int
    median_ms: int | None
    p90_ms: int | None
    stages: Stages  # the median of each


class RecentTurn(BaseModel):
    id: int
    created_at: datetime
    mode: ModeName
    voice_to_voice_ms: int
    end_of_turn_ms: int
    llm_ttft_ms: int
    tts_ttfb_ms: int | None
    llm_provider: str
    llm_model: str
    fallback_used: bool


class Summary(BaseModel):
    modes: list[ModeSummary]
    recent: list[RecentTurn]


def save(new: NewMetric) -> None:
    with db.open_session() as session:
        session.add(Metric(**new.model_dump()))
        session.commit()


def clear() -> None:
    with db.open_session() as session:
        session.exec(delete(Metric))
        session.commit()


def summarise(answers: Answers) -> Summary:
    turns = {mode: newest(mode, answers) for mode in MODES}
    together = sorted((turn for each in turns.values() for turn in each), key=lambda t: -t.id)
    return Summary(
        modes=[summarise_mode(mode, turns[mode]) for mode in MODES],
        recent=[recent(turn) for turn in together[:RECENT_TURNS]],
    )


def newest(mode: ModeName, answers: Answers) -> list[Metric]:
    query = select(Metric).where(Metric.platform == "web", Metric.mode == mode)
    if answers != "all":
        query = query.where(Metric.fallback_used == (answers == "fallback"))
    with db.open_session() as session:
        return list(session.exec(query.order_by(Metric.id.desc()).limit(MAX_TURNS)))


def summarise_mode(mode: ModeName, turns: list[Metric]) -> ModeSummary:
    waits = [turn.voice_to_voice_ms for turn in turns]
    return ModeSummary(
        mode=mode,
        turns=len(turns),
        fallback_turns=sum(turn.fallback_used for turn in turns),
        median_ms=middle(waits),
        p90_ms=p90(waits),
        stages=Stages(
            end_of_turn_ms=middle([turn.end_of_turn_ms for turn in turns]),
            llm_ttft_ms=middle([turn.llm_ttft_ms for turn in turns]),
            tts_ttfb_ms=middle([turn.tts_ttfb_ms for turn in turns]),
        ),
    )


def middle(times: list[int | None]) -> int | None:
    known = [time for time in times if time is not None]
    return round(median(known)) if known else None


def p90(times: list[int]) -> int | None:
    """The time that 9 out of 10 turns stay within."""
    if not times:
        return None
    return sorted(times)[math.ceil(len(times) * 0.9) - 1]


def recent(turn: Metric) -> RecentTurn:
    values = turn.model_dump()
    # SQLite forgets the time zone. Everything we save is in UTC.
    if turn.created_at.tzinfo is None:
        values["created_at"] = turn.created_at.replace(tzinfo=UTC)
    return RecentTurn(**values)
