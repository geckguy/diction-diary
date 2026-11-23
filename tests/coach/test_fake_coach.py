from datetime import date

from diction_diary.coach.fake import FakeCoachProvider
from diction_diary.models import AnalysisResult, Finding
from diction_diary.transcribe import fake_transcript


def _req(findings):
    """Only the fields the fake reads; a ReviewRequest has more."""

    class Req:
        session_date = date(2026, 11, 9)
        analysis = AnalysisResult(metrics={}, findings=findings)
        transcript = fake_transcript()

    return Req()


def _finding(fid, kind):
    f = Finding(kind, "um", 0, 0, "python", "high")
    f.id = fid
    return f


def test_fake_coach_verdicts_use_request_ids():
    findings = [
        _finding(41, "hedge"),
        _finding(42, "filler"),
        _finding(43, "starter"),
        _finding(44, "filler"),
        _finding(45, "filler"),
    ]
    r = FakeCoachProvider().review(_req(findings))
    got = [(v.finding_id, v.verdict) for v in r.finding_verdicts]
    # first filler confirmed, the other fillers rejected, other kinds left out
    # (null), so dev-fakes shows the "not reviewed" state too
    assert got == [(42, "confirmed"), (44, "rejected"), (45, "rejected")]


def test_fake_coach_without_fillers_gives_no_verdicts():
    r = FakeCoachProvider().review(_req([_finding(7, "hedge")]))
    assert r.finding_verdicts == []
    assert FakeCoachProvider().review(_req([])).finding_verdicts == []
