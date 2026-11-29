import json
from datetime import date, timedelta

import pytest

from diction_diary.models import RUBRIC_DIMENSIONS, Finding, SessionStatus, Word
from diction_diary.stats.build import TREND_METRICS, build_stats
from diction_diary.topics.bank import Topic

TODAY = date(2026, 11, 23)
BANK = {
    "t1": Topic("t1", "Is boredom useful?", "philosophy", "opinion", "known", None),
    "t2": Topic("t2", "A trip you remember", "travel", "story", "known", None),
}


def _session(
    repo,
    d,
    *,
    topic="t1",
    python=None,
    llm=None,
    duration=120.0,
    status=SessionStatus.DONE,
    attempt=1,
    parent=None,
):
    sid = repo.create_session(d, topic, attempt, parent, "")
    repo.set_session_meta(sid, duration_s=duration)
    repo.set_status(sid, status)
    if python:
        repo.replace_metrics(sid, "python", python)
    if llm:
        repo.replace_metrics(sid, "llm", llm)
    return sid


def _rubric(score: float) -> dict[str, float]:
    return {f"rubric_{d}": score for d in RUBRIC_DIMENSIONS}


def _filler(term, verdict=None, source="python", kind="filler"):
    return Finding(kind, term, 0, 0, source, verdict=verdict)


def _words(text: str) -> list[Word]:
    return [
        Word(i, w, i * 0.5, i * 0.5 + 0.4, None) for i, w in enumerate(text.split())
    ]


def _transcript(repo, sid, text):
    from diction_diary.models import Transcript

    repo.save_transcript(sid, Transcript(text, _words(text), "en"))


def _roundtrip(stats):
    return json.loads(json.dumps(stats, allow_nan=False))


def _all_lists(value):
    if isinstance(value, list):
        yield value
        for v in value:
            yield from _all_lists(v)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _all_lists(v)


def test_empty_history(repo):
    stats = build_stats(repo, BANK, TODAY, "3m")
    assert _roundtrip(stats) == stats
    assert stats["range"] == "3m" and stats["today"] == "2026-11-23"
    for lst in _all_lists(stats):
        assert lst == []
    assert set(stats["trends"]["series"]) == set(TREND_METRICS)
    assert stats["trends"]["change"] == {}
    assert stats["focus"]["rate"] is None
    assert stats["retry_uplift"] == {"pairs": 0, "mean_delta": None}
    o = stats["overview"]
    assert o["total_minutes"] == 0 and o["total_sessions"] == 0
    assert o["current_streak"] == 0 and o["longest_streak"] == 0


@pytest.mark.parametrize("n", [1, 2])
def test_one_and_two_sessions(repo, n):
    for i in range(n):
        sid = _session(
            repo,
            TODAY - timedelta(days=i),
            python={"wpm": 140.0, "speaking_time_s": 0.0},
            llm=_rubric(3.0),
        )
        repo.replace_findings(sid, "python", [_filler("um", "confirmed")])
    stats = build_stats(repo, BANK, TODAY, "2w")
    assert _roundtrip(stats) == stats
    assert stats["trends"]["change"] == {}
    assert len(stats["trends"]["series"]["wpm"]) == n
    assert stats["fillers"]["retired"] == [] and stats["fillers"]["rising"] == []
    # speaking time 0 -> per_min is null, never a division error
    (term,) = stats["fillers"]["terms"]
    assert all(p["per_min"] is None for p in term["points"])
    assert stats["retry_uplift"]["mean_delta"] is None


def test_single_day_history(repo):
    _session(repo, TODAY, duration=90.0)
    _session(repo, TODAY, duration=30.0)
    _session(repo, TODAY, status=SessionStatus.FAILED)
    o = build_stats(repo, BANK, TODAY, "3m")["overview"]
    assert o["calendar"] == [{"date": "2026-11-23", "count": 2}]
    assert o["current_streak"] == 1 and o["longest_streak"] == 1
    assert o["total_sessions"] == 2
    assert o["total_minutes"] == 2.0


def test_streaks_are_all_time_but_totals_are_in_range(repo):
    for k in range(20, 30):  # a 10-day run, outside 2w
        _session(repo, TODAY - timedelta(days=k), duration=60.0)
    _session(repo, TODAY - timedelta(days=1), duration=45.0)
    o = build_stats(repo, BANK, TODAY, "2w")["overview"]
    assert o["longest_streak"] == 10 and o["current_streak"] == 1
    assert o["total_sessions"] == 1 and o["total_minutes"] == 0.8
    assert o["calendar"] == [{"date": "2026-11-22", "count": 1}]


def test_mean7_window(repo):
    for v in range(1, 9):
        _session(repo, TODAY - timedelta(days=8 - v), python={"wpm": float(v)})
    series = build_stats(repo, BANK, TODAY, "2w")["trends"]["series"]["wpm"]
    assert [p["value"] for p in series] == [float(v) for v in range(1, 9)]
    assert series[0]["mean7"] == 1.0
    assert series[-1]["mean7"] == 5.0  # mean of 2..8


def test_series_in_session_order_and_change(repo):
    # inserted out of date order: points still follow (date, id)
    _session(repo, TODAY, python={"mtld": 60.0})
    for k in range(6, 0, -1):
        _session(repo, TODAY - timedelta(days=k), python={"mtld": float(50 - k)})
    stats = build_stats(repo, BANK, TODAY, "2w")
    points = stats["trends"]["series"]["mtld"]
    assert [p["value"] for p in points] == [44.0, 45.0, 46.0, 47.0, 48.0, 49.0, 60.0]
    assert stats["trends"]["change"] == {
        "mtld": {"first": 46.0, "last": pytest.approx(50.0), "n": 7}
    }
    assert "wpm" not in stats["trends"]["change"]


def test_rubric_from_llm_and_wpm_from_python(repo):
    _session(repo, TODAY, python={"wpm": 150.0}, llm={"rubric_clarity": 4.0})
    series = build_stats(repo, BANK, TODAY, "2w")["trends"]["series"]
    assert series["wpm"][0]["value"] == 150.0
    assert series["rubric_clarity"][0]["value"] == 4.0
    assert series["rubric_fluency"] == []


def _filler_sessions(repo, counts_per_session):
    """One session per entry, oldest first; each entry maps term -> count."""
    n = len(counts_per_session)
    for i, counts in enumerate(counts_per_session):
        sid = _session(
            repo, TODAY - timedelta(days=n - 1 - i), python={"speaking_time_s": 60.0}
        )
        findings = [
            _filler(term, "confirmed") for term, c in counts.items() for _ in range(c)
        ]
        repo.replace_findings(sid, "python", findings)


def test_retired_and_rising_rules(repo):
    early = [{"basically": 2, "like": 1}, {"basically": 1, "like": 1}, {}, {}, {}]
    middle = [{"basically": 5, "literally": 5}] * 2
    late = [{"literally": 1, "like": 1}, {"literally": 2}, {}, {}, {"like": 1}]
    _filler_sessions(repo, early + middle + late)
    f = build_stats(repo, BANK, TODAY, "3m")["fillers"]
    assert f["retired"] == [
        {"term": "basically", "kind": "filler", "before": 3, "after": 0}
    ]
    assert f["rising"] == [
        {"term": "literally", "kind": "filler", "before": 0, "after": 3}
    ]


def test_retired_needs_ten_sessions(repo):
    _filler_sessions(repo, [{"basically": 3}] * 5 + [{}] * 4)
    f = build_stats(repo, BANK, TODAY, "3m")["fillers"]
    assert f["retired"] == [] and f["rising"] == []


def test_filler_points_per_session_in_range(repo):
    _filler_sessions(repo, [{"Like,": 2}, {}, {"like": 1}])
    stats = build_stats(repo, BANK, TODAY, "2w")
    (term,) = stats["fillers"]["terms"]
    assert term["term"] == "like" and term["kind"] == "filler"
    assert [p["count"] for p in term["points"]] == [2, 0, 1]
    assert [p["per_min"] for p in term["points"]] == [2.0, 0.0, 1.0]
    assert [p["date"] for p in term["points"]] == [
        "2026-11-21",
        "2026-11-22",
        "2026-11-23",
    ]


def test_rejected_findings_not_counted(repo):
    sid = _session(repo, TODAY, python={"speaking_time_s": 60.0})
    repo.replace_findings(
        sid,
        "python",
        [
            _filler("like", "rejected"),
            _filler("so", None),
            _filler("um", "confirmed"),
            _filler("kind of", "rejected", kind="hedge"),
            _filler("maybe", None, kind="hedge"),
            _filler("th- the", None, kind="restart"),
        ],
    )
    repo.replace_findings(sid, "llm", [_filler("you know", "added", source="llm")])
    terms = build_stats(repo, BANK, TODAY, "2w")["fillers"]["terms"]
    assert {t["term"]: t["kind"] for t in terms} == {
        "so": "filler",
        "um": "filler",
        "maybe": "hedge",
        "you know": "filler",
    }


def test_filler_and_hedge_with_one_term_stay_apart(repo):
    sid = _session(repo, TODAY, python={"speaking_time_s": 60.0})
    repo.replace_findings(
        sid, "python", [_filler("like", None), _filler("like", None, kind="hedge")]
    )
    terms = build_stats(repo, BANK, TODAY, "2w")["fillers"]["terms"]
    assert sorted((t["term"], t["kind"], t["points"][0]["count"]) for t in terms) == [
        ("like", "filler", 1),
        ("like", "hedge", 1),
    ]


def test_overused_needs_three_sessions(repo):
    for k, terms in enumerate([["really", "Really"], ["really"], ["really", "very"]]):
        sid = _session(repo, TODAY - timedelta(days=k))
        repo.replace_findings(
            sid, "llm", [_filler(t, "added", "llm", "overused") for t in terms]
        )
    sid = _session(repo, TODAY - timedelta(days=3))
    repo.replace_findings(sid, "llm", [_filler("very", "added", "llm", "overused")] * 2)
    v = build_stats(repo, BANK, TODAY, "2w")["vocabulary"]
    assert v["overused"] == [{"term": "really", "sessions": 3}]


def test_first_time_words_only_first_use(repo):
    old = _session(repo, TODAY - timedelta(days=30))
    _transcript(repo, old, "The pivotal moment [breath] came")
    a = _session(repo, TODAY - timedelta(days=5))
    _transcript(repo, a, "A pivotal and serendipitous [laughter] day, um [UM]")
    b = _session(repo, TODAY - timedelta(days=2))
    _transcript(repo, b, "Serendipitous again, then ubiquitous; the house was big")
    failed = _session(repo, TODAY - timedelta(days=40), status=SessionStatus.FAILED)
    _transcript(repo, failed, "ubiquitous")
    words = build_stats(repo, BANK, TODAY, "2w")["vocabulary"]["first_time_words"]
    assert words == [
        {"word": "ubiquitous", "date": "2026-11-21", "session_id": b},
        {"word": "serendipitous", "date": "2026-11-18", "session_id": a},
    ]


def test_first_time_words_newest_30(repo):
    import wordfreq

    rare = [
        w
        for w in wordfreq.top_n_list("en", 60000)[30000:]
        if w.isalpha() and len(w) >= 4 and wordfreq.zipf_frequency(w, "en") < 4.0
    ][:40]
    for k, w in enumerate(rare):
        sid = _session(repo, TODAY - timedelta(days=40 - k))
        _transcript(repo, sid, w)
    words = build_stats(repo, BANK, TODAY, "all")["vocabulary"]["first_time_words"]
    assert [w["word"] for w in words] == rare[::-1][:30]


def test_suggestions_in_range_newest_first(repo):
    old = _session(repo, TODAY - timedelta(days=20))
    repo.save_suggestions(old, [("big", "vast")])
    a = _session(repo, TODAY - timedelta(days=3))
    repo.save_suggestions(a, [("very big", "vast"), ("important", "pivotal")])
    b = _session(repo, TODAY - timedelta(days=1))
    repo.save_suggestions(b, [("good", "apt")])
    (_, _), (pivotal_id, _) = repo.open_suggestions(b)[1:3]
    repo.record_adoption(pivotal_id, b)
    repo.record_adoption(pivotal_id, b)
    s = build_stats(repo, BANK, TODAY, "2w")["vocabulary"]["suggestions"]
    assert [x["suggested"] for x in s] == ["apt", "pivotal", "vast"]
    assert s[1] == {
        "original": "important",
        "suggested": "pivotal",
        "suggested_on": "2026-11-20",
        "adopted_count": 2,
        "first_adopted_on": "2026-11-22",
    }
    assert s[0]["first_adopted_on"] is None and s[0]["adopted_count"] == 0


def _review(repo, sid, followed, title="t"):
    repo.save_review(sid, json.dumps({"gist": "g"}), title, f"do {title}", followed)


def test_focus_verdict_is_next_reviews_followed(repo):
    before = _session(repo, TODAY - timedelta(days=20))
    _review(repo, before, "n/a", "old")
    a = _session(repo, TODAY - timedelta(days=3))
    c = _session(repo, TODAY - timedelta(days=1))
    b = _session(repo, TODAY - timedelta(days=3))  # same day as a, later id
    _review(repo, c, "no", "third")
    _review(repo, a, "yes", "first")
    _review(repo, b, "partly", "second")
    focus = build_stats(repo, BANK, TODAY, "2w")["focus"]
    assert focus["items"] == [
        {"date": "2026-11-20", "session_id": a, "title": "first",
         "instruction": "do first", "verdict": "partly"},
        {"date": "2026-11-20", "session_id": b, "title": "second",
         "instruction": "do second", "verdict": "no"},
        {"date": "2026-11-22", "session_id": c, "title": "third",
         "instruction": "do third", "verdict": None},
    ]  # fmt: skip
    assert focus["rate"] == 0.25  # partly 0.5, no 0, null excluded


def test_focus_rate_excludes_na(repo):
    a = _session(repo, TODAY - timedelta(days=2))
    b = _session(repo, TODAY - timedelta(days=1))
    _review(repo, a, "n/a")
    _review(repo, b, "n/a")
    focus = build_stats(repo, BANK, TODAY, "2w")["focus"]
    assert [i["verdict"] for i in focus["items"]] == ["n/a", None]
    assert focus["rate"] is None


def test_by_format_and_domain(repo):
    _session(repo, TODAY, topic="t1", llm=_rubric(3.0))
    _session(repo, TODAY, topic="t1", llm={**_rubric(4.0), "rubric_clarity": 5.0})
    _session(repo, TODAY, topic="t2", llm=_rubric(2.0))
    _session(repo, TODAY, topic="t2")  # no rubric: not counted
    _session(repo, TODAY, topic="gone", llm=_rubric(1.0))  # not in the bank
    stats = build_stats(repo, BANK, TODAY, "2w")
    opinion, story = stats["by_format"]
    assert [opinion["key"], story["key"]] == ["opinion", "story"]
    assert opinion["sessions"] == 2 and story["sessions"] == 1
    assert opinion["rubric"]["clarity"] == 4.0
    assert opinion["rubric"]["fluency"] == 3.5
    assert set(opinion["rubric"]) == set(RUBRIC_DIMENSIONS)
    assert [d["key"] for d in stats["by_domain"]] == ["philosophy", "travel"]


def test_retry_uplift(repo):
    p1 = _session(repo, TODAY - timedelta(days=2), llm=_rubric(3.0))
    _session(repo, TODAY - timedelta(days=2), llm=_rubric(4.0), attempt=2, parent=p1)
    p2 = _session(repo, TODAY - timedelta(days=1), llm=_rubric(4.0))
    _session(repo, TODAY - timedelta(days=1), llm=_rubric(3.5), attempt=2, parent=p2)
    # parent not done: skipped
    p3 = _session(repo, TODAY, llm=_rubric(1.0), status=SessionStatus.COACH_PENDING)
    _session(repo, TODAY, llm=_rubric(5.0), attempt=2, parent=p3)
    # child not done: skipped
    p4 = _session(repo, TODAY, llm=_rubric(1.0))
    _session(
        repo, TODAY, llm=_rubric(5.0), attempt=2, parent=p4, status=SessionStatus.FAILED
    )
    uplift = build_stats(repo, BANK, TODAY, "2w")["retry_uplift"]
    assert uplift["pairs"] == 2
    assert uplift["mean_delta"] == pytest.approx(0.25)


def test_retry_parent_outside_range_still_counts(repo):
    p = _session(repo, TODAY - timedelta(days=14), llm=_rubric(2.0))
    _session(repo, TODAY - timedelta(days=13), llm=_rubric(3.0), attempt=2, parent=p)
    uplift = build_stats(repo, BANK, TODAY, "2w")["retry_uplift"]
    assert uplift == {"pairs": 1, "mean_delta": 1.0}


@pytest.mark.parametrize(
    ("range_", "inside", "outside"), [("2w", 13, 14), ("3m", 90, 91)]
)
def test_range_bounds(repo, range_, inside, outside):
    _session(repo, TODAY - timedelta(days=inside), duration=60.0)
    _session(repo, TODAY - timedelta(days=outside), duration=60.0)
    o = build_stats(repo, BANK, TODAY, range_)["overview"]
    assert o["total_sessions"] == 1
    assert o["calendar"] == [
        {"date": (TODAY - timedelta(days=inside)).isoformat(), "count": 1}
    ]
    assert build_stats(repo, BANK, TODAY, "all")["overview"]["total_sessions"] == 2
