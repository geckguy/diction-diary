"""The coach interface: the request it reviews, its errors and the protocol."""

from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol, get_args

from diction_diary.coach.schema import ReviewResponse
from diction_diary.models import AnalysisResult, Focus, Transcript, TrendDigest
from diction_diary.topics.bank import Topic

CoachErrorKind = Literal["timeout", "exit", "invalid"]


@dataclass
class ReviewRequest:
    """Everything the coach sees for one review.

    analysis.findings carry repo ids. Each `recent` entry is a dict as returned
    by Repo.recent_review_summaries: date, topic_id, gist, focus_title,
    focus_followed (newest first). session_date is the session's local date,
    which the coach uses as the first-seen date of new notebook habits.
    """

    session_date: date
    attempt: int
    topic: Topic
    transcript: Transcript
    analysis: AnalysisResult
    notebook: str | None
    digest: TrendDigest | None
    recent: list[dict]
    last_focus: Focus | None
    previous_attempt: ReviewResponse | None


class CoachError(Exception):
    """A failed review. kind: timeout | exit | invalid."""

    def __init__(self, kind: CoachErrorKind, message: str = "") -> None:
        if kind not in get_args(CoachErrorKind):
            raise ValueError(f"unknown CoachError kind {kind!r}")
        super().__init__(f"{kind}: {message}" if message else kind)
        self.kind = kind


class CoachProvider(Protocol):
    name: str
    model: str

    def review(self, req: ReviewRequest) -> ReviewResponse: ...
