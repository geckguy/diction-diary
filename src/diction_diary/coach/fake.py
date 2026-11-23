"""A canned coach for --dev-fakes and tests; spans fit fake_transcript()."""

import copy
from datetime import date

from diction_diary.coach.base import CoachError, ReviewRequest
from diction_diary.coach.schema import (
    AddedFinding,
    FindingVerdict,
    Issue,
    NextFocus,
    ReviewResponse,
    Rubric,
    Strength,
    Suggestion,
)

_NOTEBOOK = """## Habits (first seen)
- Opens with "um, so" before the first idea (first seen {first_seen}).
- Restarts mid-sentence: "I I think th- the thing".

## Wins
- Concrete sensory detail: "gold on the snow".

## Current focus
- Start on the point: first sentence with no filler.

## Tried & results
- Nothing tried yet.
"""


# The first-seen date fake_review() writes when no session date is given.
SAMPLE_DATE = date(2026, 11, 9)


def fake_review(first_seen: date = SAMPLE_DATE) -> ReviewResponse:
    """A canned review; its notebook dates its new habit `first_seen`."""
    return ReviewResponse(
        finding_verdicts=[
            FindingVerdict(finding_id=1, verdict="confirmed", note=None),
            FindingVerdict(
                finding_id=2, verdict="rejected", note="'So' starts the story here."
            ),
        ],
        added_findings=[
            AddedFinding(
                kind="restart",
                term="th- the",
                start_idx=33,
                end_idx=34,
                note="Cut-off word restarted.",
            )
        ],
        gist="A warm, vivid memory of a mountain trip, slowed by a hesitant start.",
        issues=[
            Issue(
                title="Restart before the key idea",
                quote="I I think th- the thing",
                start_idx=30,
                end_idx=35,
                why="The stumble lands right where the listener expects your main point.",
                better_version="What I remember most is the morning light.",
            ),
            Issue(
                title="'Like' as a softener",
                quote="It was, like, really quiet",
                start_idx=14,
                end_idx=18,
                why="'Like' dilutes an image that is strong on its own.",
                better_version="It was utterly quiet up there.",
            ),
        ],
        strengths=[
            Strength(
                title="Vivid closing image",
                quote="gold on the snow",
                note="A specific colour and surface make the scene easy to see.",
            )
        ],
        progress="",
        focus_followed="n/a",
        focus_next=NextFocus(
            title="Clean first sentence",
            instruction=(
                "Before you speak, take one breath, then say your main point in "
                "your first sentence with no 'um' or 'so'."
            ),
        ),
        suggestions=[Suggestion(original="really quiet", suggested="hushed")],
        rubric=Rubric(
            clarity=4, structure=3, concision=3, vocabulary=3, confidence=3, fluency=2
        ),
        notebook=_NOTEBOOK.format(first_seen=first_seen.isoformat()),
    )


def _echo_ids(r: ReviewResponse, req) -> ReviewResponse:
    """Verdicts on the request's own findings: the first filler confirmed, every
    other filler rejected, and other kinds left unreviewed (a null verdict), so
    dev-fakes shows all three states."""
    analysis = getattr(req, "analysis", None)
    if analysis is None:  # not a real request: keep the canned verdicts
        return r
    fillers = [
        f.id
        for f in getattr(analysis, "findings", [])
        if f.kind == "filler" and f.id is not None
    ]
    verdicts = [
        FindingVerdict(finding_id=fid, verdict="confirmed", note=None)
        if n == 0
        else FindingVerdict(
            finding_id=fid, verdict="rejected", note="Starts the sentence here."
        )
        for n, fid in enumerate(fillers)
    ]
    return r.model_copy(update={"finding_verdicts": verdicts})


class FakeCoachProvider:
    """Returns (or raises) `responses` in order and records each request.

    With no list it returns fake_review(req.session_date) on every call: its
    notebook dated by the request, and its verdicts on the request's own
    finding ids (see _echo_ids). An explicit list is returned as given and
    raises IndexError once exhausted.
    """

    name = "fake"
    model = "fake"
    # SettingsService.apply_to leaves it alone: sessions record "fake"/"fake".
    takes_settings = False

    def __init__(self, responses: list[ReviewResponse | CoachError] | None = None):
        self._responses = None if responses is None else list(responses)
        self.calls: list[ReviewRequest] = []

    def review(self, req: ReviewRequest) -> ReviewResponse:
        self.calls.append(req)
        if self._responses is None:
            # the request's date, as a real coach dates a habit it first sees
            first_seen = getattr(req, "session_date", None) or SAMPLE_DATE
            return _echo_ids(fake_review(first_seen), req)
        if not self._responses:
            raise IndexError("FakeCoachProvider has no responses left")
        nxt = self._responses.pop(0)
        if isinstance(nxt, CoachError):
            raise nxt
        return copy.deepcopy(nxt)
