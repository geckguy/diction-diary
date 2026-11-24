import json
from datetime import date

import pytest

from diction_diary.models import Finding, Focus, SessionStatus

D7, D8, D9 = date(2026, 11, 7), date(2026, 11, 8), date(2026, 11, 9)


def _session(repo, d=D9, topic="t0001"):
    return repo.create_session(d, topic, 1, None, "a.webm")


def _review(repo, sid, title, gist="g"):
    repo.save_review(sid, json.dumps({"gist": gist}), title, f"do {title}", "yes")


def test_replace_findings_only_touches_that_source(repo):
    sid = repo.create_session(date(2026, 11, 9), "t0001", 1, None, "a.webm")
    repo.replace_findings(
        sid, "python", [Finding("filler", "um", 0, 0, "python", "high")]
    )
    repo.replace_findings(
        sid, "llm", [Finding("filler", "like", 3, 3, "llm", verdict="added")]
    )
    repo.replace_findings(sid, "python", [])
    assert [f.term for f in repo.get_findings(sid)] == ["like"]


def test_last_focus_before_picks_latest_earlier_review(repo):
    _review(repo, _session(repo, D7), "a")
    _review(repo, _session(repo, D8), "b")
    assert repo.last_focus_before(D9) == Focus("b", "do b", D8)
    assert repo.last_focus_before(D8) == Focus("a", "do a", D7)


def test_completed_dates_only_done(repo):
    for d, status in [
        (D7, SessionStatus.DONE),
        (D8, SessionStatus.FAILED),
        (D9, SessionStatus.DONE),
        (D9, SessionStatus.DONE),
    ]:
        repo.set_status(_session(repo, d), status)
    assert repo.completed_dates() == [D7, D9]


def test_set_session_meta_rejects_unknown_field(repo):
    with pytest.raises(ValueError):
        repo.set_session_meta(_session(repo), status="done")


def test_metrics_replace_and_rows(repo):
    a, b = _session(repo, D7), _session(repo, D8)
    repo.replace_metrics(a, "python", {"wpm": 120.0, "word_count": 50.0})
    repo.replace_metrics(a, "llm", {"rubric_clarity": 3.0})
    repo.replace_metrics(a, "python", {"wpm": 130.0})
    assert repo.get_metrics(a) == {"wpm": 130.0, "rubric_clarity": 3.0}
    repo.replace_metrics(b, "python", {"wpm": 140.0})
    repo.set_status(a, SessionStatus.DONE)
    rows = repo.metric_rows(None)
    assert sorted(rows) == [
        (a, D7, "t0001", "rubric_clarity", 3.0, "llm"),
        (a, D7, "t0001", "wpm", 130.0, "python"),
    ]
    repo.set_status(b, SessionStatus.DONE)
    assert {r[0] for r in repo.metric_rows(D8)} == {b}


def test_review_json_and_summaries(repo):
    a, b, c = _session(repo, D7), _session(repo, D8, "t0002"), _session(repo, D9)
    assert repo.get_review_json(a) is None
    assert repo.last_focus_before(D7) is None
    _review(repo, a, "a", "first")
    repo.save_review(b, json.dumps({}), "b", "do b", "partly")
    _review(repo, c, "c", "third")
    assert json.loads(repo.get_review_json(a)) == {"gist": "first"}
    assert repo.recent_review_summaries(5, D9) == [
        {
            "date": D8,
            "topic_id": "t0002",
            "gist": "",
            "focus_title": "b",
            "focus_followed": "partly",
        },
        {
            "date": D7,
            "topic_id": "t0001",
            "gist": "first",
            "focus_title": "a",
            "focus_followed": "yes",
        },
    ]
    assert [s["date"] for s in repo.recent_review_summaries(1, D9)] == [D8]


def test_open_suggestions_only_earlier_sessions(repo):
    a, b = _session(repo), _session(repo)
    repo.save_suggestions(a, [("very big", "huge"), ("a lot", "plenty")])
    repo.save_suggestions(b, [("good", "solid")])
    assert [s for _, s in repo.open_suggestions(b)] == ["huge", "plenty"]
    assert [s for _, s in repo.open_suggestions(b + 1)] == ["huge", "plenty", "solid"]


def test_focus_followed_verdicts_done_sessions_until_date(repo):
    a, b, c = _session(repo, D7), _session(repo, D8), _session(repo, D9)
    for sid, followed in ((a, "yes"), (b, "partly"), (c, "no")):
        repo.save_review(sid, "{}", "t", "i", followed)
    repo.set_status(a, SessionStatus.DONE)
    repo.set_status(c, SessionStatus.DONE)
    assert repo.focus_followed_verdicts(D9) == ["yes", "no"]
    assert repo.focus_followed_verdicts(D8) == ["yes"]


def test_transaction_rolls_back_every_write_on_error(repo):
    sid = _session(repo)
    with pytest.raises(RuntimeError), repo.transaction():
        repo.replace_metrics(sid, "python", {"wpm": 120.0})
        repo.set_status(sid, SessionStatus.DONE)
        raise RuntimeError("boom")
    assert repo.get_metrics(sid) == {}
    assert repo.get_session(sid).status == SessionStatus.RECORDED
    repo.set_status(sid, SessionStatus.FAILED, "x")  # the repo still works after
    assert repo.get_session(sid).status == SessionStatus.FAILED


def test_transaction_nests_and_blocks_other_threads(repo):
    import threading

    sid = _session(repo)
    seen = []
    with repo.transaction():
        with repo.transaction():
            repo.set_status(sid, SessionStatus.ANALYSING)
        t = threading.Thread(target=lambda: seen.append(repo.get_session(sid).status))
        t.start()
        t.join(0.2)
        assert seen == []  # the reader waits for the transaction
        repo.set_status(sid, SessionStatus.DONE)
    t.join(5)
    assert seen == [SessionStatus.DONE]
