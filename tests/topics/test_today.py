import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from synthetic import synthetic_bank

from diction_diary.models import SessionStatus
from diction_diary.topics.picker import FormatScore
from diction_diary.topics.today import (
    Streak,
    TodayService,
    compute_streak,
    format_scores,
)

D = date(2026, 11, 9)
RUBRIC = ("clarity", "structure", "concision", "vocabulary", "confidence", "fluency")


@pytest.fixture
def bank():
    return synthetic_bank()


@pytest.fixture
def svc(repo, bank):
    return TodayService(repo, bank, clock=lambda: D)


def test_topic_stable_across_calls(svc):
    assert svc.get_today().topic == svc.get_today().topic


def test_new_topic_after_local_midnight(repo, bank):
    days = iter([date(2026, 11, 9), date(2026, 11, 9), date(2026, 11, 10)])
    svc = TodayService(repo, bank, clock=lambda: next(days))
    a, b, c = svc.get_today(), svc.get_today(), svc.get_today()
    assert a.topic == b.topic != c.topic and c.date == date(2026, 11, 10)


def test_skip_logs_and_changes(svc, repo):
    first = svc.get_today().topic
    second = svc.skip().topic
    assert first != second
    assert [e.action for e in repo.topic_log()][-2:] == ["skipped", "shown"]
    assert svc.get_today().topic == second


def test_skip_as_first_request_of_the_day(svc, repo):
    view = svc.skip()
    log = repo.topic_log()
    assert [e.action for e in log] == ["shown", "skipped", "shown"]
    assert log[0].topic_id == log[1].topic_id != view.topic.id == log[2].topic_id


def test_streak():
    d = date(2026, 11, 9)
    assert compute_streak([d - timedelta(days=2), d - timedelta(days=1)], d) == Streak(
        2, 2
    )
    assert compute_streak([d - timedelta(days=3)], d) == Streak(0, 1)
    assert compute_streak(
        [d - timedelta(days=9), d - timedelta(days=8), d - timedelta(days=7), d], d
    ) == Streak(1, 3)


def test_streak_empty_and_unsorted():
    assert compute_streak([], D) == Streak(0, 0)
    days = [D, D - timedelta(days=1), D, D - timedelta(days=2)]
    assert compute_streak(days, D) == Streak(3, 3)


def test_last_focus_comes_from_latest_review(svc, repo):
    sid = repo.create_session(D - timedelta(days=1), "t0001", 1, None, "a.webm")
    repo.save_review(sid, "{}", "Land the ending", "Finish on one sentence.", "yes")
    view = svc.get_today()
    assert view.last_focus.title == "Land the ending"
    assert view.last_focus.from_date == D - timedelta(days=1)


def test_view_has_streak_and_sessions_today(svc, repo):
    y = repo.create_session(D - timedelta(days=1), "t0001", 1, None, "y.webm")
    repo.set_status(y, SessionStatus.DONE)
    t = repo.create_session(D, "t0002", 1, None, "t.webm")
    view = svc.get_today()
    assert view.date == D
    assert view.streak == Streak(1, 1)
    assert [s.id for s in view.sessions_today] == [t]


def test_entry_counts_days_before_today(svc, repo):
    assert svc.get_today().entry == 1
    for day, name, status in [
        (D - timedelta(days=1), "y1", SessionStatus.DONE),
        (D - timedelta(days=1), "y2", SessionStatus.DONE),
        (D, "t", SessionStatus.DONE),
        (D - timedelta(days=2), "f", SessionStatus.FAILED),
    ]:
        sid = repo.create_session(day, "t0001", 1, None, f"{name}.webm")
        repo.set_status(sid, status)
    assert svc.get_today().entry == 2


def test_concurrent_first_requests_agree_with_slow_log(svc, repo, monkeypatch):
    # Widen the read-then-write window so a missing service lock shows up reliably.
    read = repo.topic_log

    def slow_read():
        entries = read()
        time.sleep(0.01)
        return entries

    monkeypatch.setattr(repo, "topic_log", slow_read)
    with ThreadPoolExecutor(8) as ex:
        ids = {v.topic.id for v in ex.map(lambda _: svc.get_today(), range(8))}
    assert len(ids) == 1 and [e.action for e in read()] == ["shown"]


def test_stale_logged_topic_is_replaced(svc, repo):
    repo.log_topic(D, "gone-from-bank", "shown")
    view = svc.get_today()
    assert view.topic.id != "gone-from-bank"
    assert repo.topic_log()[-1].topic_id == view.topic.id
    assert svc.get_today().topic == view.topic


def _scored_session(repo, topic_id, rubric):
    sid = repo.create_session(D, topic_id, 1, None, "a.webm")
    repo.set_status(sid, SessionStatus.DONE)
    if rubric is not None:
        metrics = {f"rubric_{k}": v for k, v in zip(RUBRIC, rubric, strict=True)}
        metrics["llm_fillers_confirmed_per_min"] = 9.0
        repo.replace_metrics(sid, "llm", metrics)
    repo.replace_metrics(sid, "python", {"wpm": 140.0})
    return sid


def test_format_scores(repo, bank):
    by_id = {t.id: t for t in bank}
    opinion = [t.id for t in bank if t.format == "opinion"]
    story = next(t.id for t in bank if t.format == "story")
    _scored_session(repo, opinion[0], [3, 3, 3, 3, 3, 3])  # mean 3
    _scored_session(repo, opinion[1], [5, 5, 5, 5, 4, 4])  # mean 4.666...
    _scored_session(repo, story, [2, 2, 2, 2, 2, 2])
    _scored_session(repo, story, None)  # no rubric: skipped
    _scored_session(repo, "missing", [1, 1, 1, 1, 1, 1])  # not in bank: skipped
    pending = repo.create_session(D, story, 1, None, "p.webm")  # not done: skipped
    repo.replace_metrics(pending, "llm", {f"rubric_{k}": 1.0 for k in RUBRIC})

    scores = format_scores(repo, by_id)
    assert set(scores) == {"opinion", "story"}
    assert scores["opinion"].n == 2
    assert scores["opinion"].mean == pytest.approx((3 + 14 / 3) / 2)
    assert scores["story"] == FormatScore(2.0, 1)
