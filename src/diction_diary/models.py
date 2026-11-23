"""Shared domain models passed between the repository, pipeline and API."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

# The coach's rubric, in schema order. coach/schema.Rubric defines the same
# fields (a test pins this), and the stored metrics are `rubric_<dimension>`.
RUBRIC_DIMENSIONS = (
    "clarity",
    "structure",
    "concision",
    "vocabulary",
    "confidence",
    "fluency",
)


class SessionStatus(StrEnum):
    RECORDED = "recorded"
    TRANSCRIBING = "transcribing"
    ANALYSING = "analysing"
    DONE = "done"
    COACH_PENDING = "coach_pending"
    FAILED = "failed"


@dataclass
class Word:
    index: int
    text: str
    start: float
    end: float
    confidence: float | None


@dataclass
class Transcript:
    text: str
    words: list[Word]
    language: str


@dataclass
class Finding:
    """A flagged span of words.

    kind: filler | hedge | repetition | restart | overused | starter | other
    source: python | llm
    confidence: high | candidate | None
    verdict: confirmed | rejected | added | None
    start_idx/end_idx are Word.index values; end_idx is inclusive.
    """

    kind: str
    term: str
    start_idx: int
    end_idx: int
    source: str
    confidence: str | None = None
    verdict: str | None = None
    note: str | None = None
    id: int | None = None


def counts_as_usage(f: Finding) -> bool:
    """Decision 5: a finding counts as a use of its term unless the coach rejected
    it. Python's confirmed or unreviewed findings and the coach's added ones count."""
    return f.verdict != "rejected"


@dataclass
class AnalysisResult:
    metrics: dict[str, float]
    findings: list[Finding]


@dataclass
class Session:
    id: int
    date: date
    topic_id: str
    attempt: int
    parent_session_id: int | None
    audio_path: str
    duration_s: float | None
    status: SessionStatus
    error: str | None
    transcriber: str | None
    provider: str | None
    model: str | None
    created_at: datetime


@dataclass
class TopicLogEntry:
    """action: shown | skipped | done"""

    date: date
    topic_id: str
    action: str
    at: datetime


@dataclass
class Focus:
    title: str
    instruction: str
    from_date: date


@dataclass
class ModelStatus:
    """`checking` until the loader has looked in the cache; `error` keeps why."""

    state: Literal["checking", "missing", "downloading", "loading", "ready", "error"]
    progress: float | None = None
    error: str | None = None


@dataclass
class WeekStats:
    """Mean metric values over the sessions of one week (Monday start)."""

    week_start: date
    sessions: int
    means: dict[str, float]


@dataclass
class TrendDigest:
    """Facts the coach may cite as progress (spec §4.5); built by Python.

    filler_terms maps a filler to its per-week counts, oldest week first.
    focus_follow_rate is the share of reviews whose focus was followed.
    """

    session_count: int
    weeks: list[WeekStats]
    first_week: WeekStats | None
    last_week: WeekStats | None
    filler_terms: dict[str, list[int]]
    focus_follow_rate: float | None
