import json

import pytest
from pydantic import ValidationError

from diction_diary.coach.base import CoachError
from diction_diary.coach.fake import FakeCoachProvider, fake_review
from diction_diary.coach.schema import ReviewResponse, Rubric, review_json_schema
from diction_diary.models import RUBRIC_DIMENSIONS
from diction_diary.transcribe.fake import fake_transcript

rest = {"structure": 3, "concision": 3, "vocabulary": 3, "confidence": 3, "fluency": 3}


def test_rubric_bounds():
    with pytest.raises(ValidationError):
        Rubric(clarity=6, **rest)
    with pytest.raises(ValidationError):
        Rubric(clarity=0, **rest)
    assert Rubric(clarity=5, **rest).clarity == 5


def test_issue_count():
    for n in (0, 1, 4):
        with pytest.raises(ValidationError):
            ReviewResponse.model_validate(
                {
                    **fake_review().model_dump(),
                    "issues": [fake_review().issues[0].model_dump()] * n,
                }
            )
    for n in (2, 3):
        ReviewResponse.model_validate(
            {
                **fake_review().model_dump(),
                "issues": [fake_review().issues[0].model_dump()] * n,
            }
        )


def test_strength_count():
    for n in (0, 3):
        with pytest.raises(ValidationError):
            ReviewResponse.model_validate(
                {
                    **fake_review().model_dump(),
                    "strengths": [fake_review().strengths[0].model_dump()] * n,
                }
            )


def test_notebook_word_cap():
    with pytest.raises(ValidationError):
        ReviewResponse.model_validate(
            {**fake_review().model_dump(), "notebook": "word " * 701}
        )
    ReviewResponse.model_validate(
        {**fake_review().model_dump(), "notebook": "w " * 700}
    )


def test_enums_rejected():
    with pytest.raises(ValidationError):
        ReviewResponse.model_validate(
            {**fake_review().model_dump(), "focus_followed": "maybe"}
        )
    bad = fake_review().model_dump()
    bad["finding_verdicts"] = [{"finding_id": 1, "verdict": "unsure", "note": None}]
    with pytest.raises(ValidationError):
        ReviewResponse.model_validate(bad)


def test_schema_is_json():
    s = review_json_schema()
    json.dumps(s)
    assert s["properties"]["issues"]["minItems"] == 2
    assert s["properties"]["issues"]["maxItems"] == 3
    assert s["properties"]["strengths"]["minItems"] == 1
    assert s["properties"]["strengths"]["maxItems"] == 2
    assert set(s["$defs"]["Rubric"]["properties"]) == {
        "clarity",
        "structure",
        "concision",
        "vocabulary",
        "confidence",
        "fluency",
    }


def test_fake_review_spans_match_fake_transcript():
    words = fake_transcript().words
    r = fake_review()
    for i in r.issues:
        assert i.start_idx is not None and i.end_idx is not None
        assert 0 <= i.start_idx <= i.end_idx < len(words)
        span = " ".join(w.text for w in words[i.start_idx : i.end_idx + 1])
        assert span == i.quote
    for a in r.added_findings:
        assert 0 <= a.start_idx <= a.end_idx < len(words)


def test_fake_provider_in_order_and_records_calls():
    second = fake_review().model_copy(update={"gist": "second"})
    p = FakeCoachProvider([fake_review(), CoachError("invalid"), second])
    assert (p.name, p.model) == ("fake", "fake")
    assert p.review("r1") == fake_review()
    with pytest.raises(CoachError) as e:
        p.review("r2")
    assert e.value.kind == "invalid"
    assert p.review("r3").gist == "second"
    assert p.calls == ["r1", "r2", "r3"]
    with pytest.raises(IndexError):
        p.review("r4")


def test_fake_provider_default_repeats():
    p = FakeCoachProvider()
    assert p.review("a") == p.review("b") == fake_review()


def test_coach_error_kind_validated():
    for k in ("timeout", "exit", "invalid"):
        assert CoachError(k, "detail").kind == k
    with pytest.raises(ValueError):
        CoachError("weird")


def test_rubric_dimensions_match_the_schema():
    from diction_diary.memory.digest import DIGEST_METRICS
    from diction_diary.topics.today import RUBRIC_METRICS

    assert tuple(Rubric.model_fields) == RUBRIC_DIMENSIONS
    rubric_metrics = {f"rubric_{d}" for d in RUBRIC_DIMENSIONS}
    assert RUBRIC_METRICS == rubric_metrics
    assert rubric_metrics <= set(DIGEST_METRICS)


def test_fake_provider_default_echoes_request_finding_ids():
    from types import SimpleNamespace

    from diction_diary.models import Finding

    findings = [Finding("filler", "um", 0, 0, "python", id=i) for i in (41, 42, 43)]
    req = SimpleNamespace(analysis=SimpleNamespace(findings=findings))
    r = FakeCoachProvider().review(req)
    assert [v.finding_id for v in r.finding_verdicts] == [41, 42, 43]
    assert [v.verdict for v in r.finding_verdicts] == [
        "confirmed",
        "rejected",
        "rejected",
    ]


def test_fake_provider_notebook_uses_the_request_date():
    from datetime import date
    from types import SimpleNamespace

    req = SimpleNamespace(
        session_date=date(2026, 11, 16), analysis=SimpleNamespace(findings=[])
    )
    nb = FakeCoachProvider().review(req).notebook
    assert "(first seen 2026-11-16)" in nb and "today" not in nb
    assert nb == fake_review(date(2026, 11, 16)).notebook
