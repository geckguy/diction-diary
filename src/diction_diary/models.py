"""Shared domain models passed between the repository, pipeline and API."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Literal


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
    state: Literal["missing", "downloading", "loading", "ready", "error"]
    progress: float | None = None
