"""Opt-in: one real `claude -p` review. Run with `uv run pytest -m live tests/coach`."""

from datetime import date

import pytest

from diction_diary.coach.base import ReviewRequest
from diction_diary.coach.claude_code import ClaudeCodeProvider
from diction_diary.models import AnalysisResult
from diction_diary.topics.bank import Topic
from diction_diary.transcribe.fake import fake_transcript

SMALL_REAL_REQ = ReviewRequest(
    session_date=date(2026, 11, 9),
    attempt=1,
    topic=Topic(
        id="t1",
        prompt="Describe a trip you remember.",
        domain="travel",
        format="describe",
        familiarity="known",
        primer=None,
    ),
    transcript=fake_transcript(),
    analysis=AnalysisResult(metrics={"wpm": 150.0}, findings=[]),
    notebook=None,
    digest=None,
    recent=[],
    last_focus=None,
    previous_attempt=None,
)


@pytest.mark.live
def test_live_review():
    review = ClaudeCodeProvider().review(SMALL_REAL_REQ)
    assert 1 <= review.rubric.clarity <= 5
