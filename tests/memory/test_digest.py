import json
from datetime import date, timedelta

import pytest

from diction_diary.memory.digest import DIGEST_METRICS, build_digest
from diction_diary.models import Finding, SessionStatus

D = date(2026, 11, 15)  # a Sunday; its ISO week starts Monday 2026-11-09
WEEK_B = date(2026, 11, 9)
WEEK_A = date(2026, 11, 2)


def _done(repo, d, metrics=None, status=SessionStatus.DONE):
    sid = repo.create_session(d, "t0001", 1, None, "a.webm")
    repo.set_status(sid, status)
    if metrics:
        repo.replace_metrics(sid, "python", metrics)
    return sid


def _review(repo, sid, followed):
    repo.save_review(sid, json.dumps({"gist": "g"}), "f", "do f", followed)


def test_digest_none_when_empty(repo):
    assert build_digest(repo, D) is None


def test_digest_none_when_no_done_sessions(repo):
    _done(repo, WEEK_B, {"wpm": 100.0}, status=SessionStatus.FAILED)
    assert build_digest(repo, D) is None


def test_digest_weekly_means(repo):
    _done(repo, WEEK_A, {"wpm": 120.0})
    _done(repo, WEEK_A + timedelta(days=6), {"wpm": 140.0})  # Sunday, same week
    _done(repo, WEEK_B + timedelta(days=2), {"wpm": 150.0})
    d = build_digest(repo, D)
    assert [w.means["wpm"] for w in d.weeks] == [130.0, 150.0]
    assert [w.week_start for w in d.weeks] == [WEEK_A, WEEK_B]
    assert [w.sessions for w in d.weeks] == [2, 1]
    assert d.first_week.week_start < d.last_week.week_start
    assert d.session_count == 3


def test_digest_means_only_digest_metrics_and_skip_absent(repo):
    _done(repo, WEEK_B, {"wpm": 100.0, "word_count": 300.0})
    sid = _done(repo, WEEK_B, {"wpm": 120.0})
    repo.replace_metrics(sid, "llm", {"rubric_clarity": 4.0})
    (week,) = build_digest(repo, D).weeks
    # rubric_clarity is averaged over the one session that has it
    assert week.means == {"wpm": 110.0, "rubric_clarity": 4.0}
    assert set(week.means) <= set(DIGEST_METRICS)


def test_digest_counts_session_without_metrics(repo):
    _done(repo, WEEK_B)
    d = build_digest(repo, D)
    assert d.session_count == 1 and d.weeks[0].sessions == 1
    assert d.weeks[0].means == {}


def test_digest_ignores_non_done_and_future_sessions(repo):
    _done(repo, WEEK_B, {"wpm": 100.0})
    _done(repo, WEEK_B, {"wpm": 500.0}, status=SessionStatus.COACH_PENDING)
    _done(repo, D + timedelta(days=1), {"wpm": 900.0})
    d = build_digest(repo, D)
    assert d.session_count == 1
    assert [w.means["wpm"] for w in d.weeks] == [100.0]


def test_digest_keeps_last_8_weeks_but_first_week_is_all_time(repo):
    starts = [WEEK_B - timedelta(weeks=k) for k in range(10)][::-1]
    for i, s in enumerate(starts):
        _done(repo, s, {"wpm": float(100 + i)})
    d = build_digest(repo, D)
    assert [w.week_start for w in d.weeks] == starts[-8:]
    assert d.first_week.week_start == starts[0]
    assert d.first_week.means["wpm"] == 100.0
    assert d.last_week.week_start == WEEK_B
    assert d.session_count == 10


def test_filler_terms_aligned_with_weeks(repo):
    a = _done(repo, WEEK_A, {"wpm": 1.0})
    _done(repo, WEEK_B, {"wpm": 1.0})
    c = _done(repo, WEEK_B, {"wpm": 1.0})
    repo.replace_findings(
        a,
        "python",
        [
            Finding("filler", "um", 0, 0, "python", "high", verdict="confirmed"),
            Finding("filler", "um", 3, 3, "python", "high", verdict="confirmed"),
            Finding("filler", "like", 5, 5, "python", "candidate", "rejected"),
            Finding("filler", "so", 6, 6, "python", "candidate", None),
            Finding("hedge", "kind of", 7, 8, "python", verdict="confirmed"),
        ],
    )
    repo.replace_findings(
        c,
        "llm",
        [
            Finding("filler", "You Know,", 1, 2, "llm", verdict="added"),
            Finding("filler", "um", 4, 4, "llm", verdict="added"),
            Finding("restart", "th-", 6, 6, "llm", verdict="added"),
        ],
    )
    # One rule (Decision 5): anything not rejected counts, unreviewed "so" too.
    assert build_digest(repo, D).filler_terms == {
        "um": [2, 1],
        "so": [1, 0],
        "you know": [0, 1],
    }


def test_digest_counts_unreviewed_python_filler(repo):
    sid = _done(repo, WEEK_B, {"wpm": 1.0})
    repo.replace_findings(
        sid,
        "python",
        [
            Finding("filler", "um", 0, 0, "python", "high", verdict=None),
            Finding("filler", "like", 1, 1, "python", "candidate", verdict=None),
            Finding("filler", "so", 2, 2, "python", "candidate", verdict="rejected"),
        ],
    )
    assert build_digest(repo, D).filler_terms == {"um": [1], "like": [1]}


def test_focus_follow_rate(repo):
    for followed in ("yes", "partly", "no", "n/a"):
        _review(repo, _done(repo, WEEK_B, {"wpm": 1.0}), followed)
    # a non-done session's review does not count
    _review(repo, _done(repo, WEEK_B, status=SessionStatus.FAILED), "yes")
    assert build_digest(repo, D).focus_follow_rate == pytest.approx(0.5)


def test_focus_follow_rate_none_when_only_na(repo):
    _review(repo, _done(repo, WEEK_B), "n/a")
    assert build_digest(repo, D).focus_follow_rate is None
