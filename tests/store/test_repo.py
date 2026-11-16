import json
import sqlite3
from datetime import date, datetime

import pytest

from diction_diary.models import Finding, Focus, SessionStatus, Transcript, Word

D7, D8, D9 = date(2026, 11, 7), date(2026, 11, 8), date(2026, 11, 9)


def _session(repo, d=D9, topic="t0001"):
    return repo.create_session(d, topic, 1, None, "a.webm")


def _review(repo, sid, title, gist="g"):
    repo.save_review(sid, json.dumps({"gist": gist}), title, f"do {title}", "yes")


def test_transcript_round_trip(repo):
    sid = repo.create_session(date(2026, 11, 9), "t0001", 1, None, "a.webm")
    t = Transcript(
        "um hi", [Word(0, "um", 0.0, 0.2, 0.9), Word(1, "hi", 0.5, 0.7, None)], "en"
    )
    repo.save_transcript(sid, t)
    assert repo.get_transcript(sid) == t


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


def test_record_adoption_sets_first_once(repo):
    sids = [_session(repo) for _ in range(6)]
    assert sids[4:] == [5, 6]
    repo.save_suggestions(1, [("very big", "huge")])
    (sug_id, _), *_ = repo.open_suggestions(before_session_id=5)
    repo.record_adoption(sug_id, 5)
    repo.record_adoption(sug_id, 6)
    row = repo.conn.execute(
        "select adopted_count, first_adopted_session_id from suggestions where id=?",
        (sug_id,),
    ).fetchone()
    assert tuple(row) == (2, 5)


def test_completed_dates_only_done(repo):
    for d, status in [
        (D7, SessionStatus.DONE),
        (D8, SessionStatus.FAILED),
        (D9, SessionStatus.DONE),
        (D9, SessionStatus.DONE),
    ]:
        repo.set_status(_session(repo, d), status)
    assert repo.completed_dates() == [D7, D9]


def test_topic_log_ascending(repo):
    repo.log_topic(D9, "t0001", "shown")
    repo.log_topic(D9, "t0001", "skipped")
    log = repo.topic_log()
    assert [(e.date, e.topic_id, e.action) for e in log] == [
        (D9, "t0001", "shown"),
        (D9, "t0001", "skipped"),
    ]
    assert isinstance(log[0].at, datetime) and log[0].at.tzinfo is not None
    assert log[0].at <= log[1].at


def test_session_lifecycle(repo):
    sid = _session(repo)
    s = repo.get_session(sid)
    assert (s.date, s.topic_id, s.attempt, s.status) == (
        D9,
        "t0001",
        1,
        SessionStatus.RECORDED,
    )
    assert isinstance(s.status, SessionStatus) and s.created_at.tzinfo is not None
    retry = repo.create_session(D9, "t0001", 2, sid, "b.webm")
    assert repo.get_session(retry).parent_session_id == sid
    repo.set_status(sid, SessionStatus.FAILED, "no_speech")
    assert repo.get_session(sid).error == "no_speech"
    repo.set_session_meta(
        sid, duration_s=12.5, transcriber="x", provider="p", model="m"
    )
    s = repo.get_session(sid)
    assert (s.duration_s, s.transcriber, s.provider, s.model) == (12.5, "x", "p", "m")
    assert repo.get_session(999) is None
    assert [s.id for s in repo.sessions_with_status([SessionStatus.RECORDED])] == [
        retry
    ]
    assert [s.id for s in repo.sessions_on(D9)] == [sid, retry]
    assert repo.sessions_on(D8) == []


def test_set_session_meta_rejects_unknown_field(repo):
    with pytest.raises(ValueError):
        repo.set_session_meta(_session(repo), status="done")


def test_findings_ids_and_verdict(repo):
    sid = _session(repo)
    ids = repo.replace_findings(
        sid,
        "python",
        [
            Finding("filler", "um", 0, 0, "python", "high"),
            Finding("hedge", "kind of", 1, 2, "python"),
        ],
    )
    assert len(ids) == 2
    repo.set_verdict(ids[0], "confirmed", "clear filler")
    f = repo.get_findings(sid)[0]
    assert (f.id, f.verdict, f.note, f.confidence) == (
        ids[0],
        "confirmed",
        "clear filler",
        "high",
    )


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


def test_notebook_versions(repo):
    assert repo.latest_notebook() is None
    sid = _session(repo)
    v1 = repo.save_notebook_version(None, "# v1")
    v2 = repo.save_notebook_version(sid, "# v2")
    assert repo.latest_notebook() == "# v2"
    versions = repo.notebook_versions()
    assert [(v[0], v[1]) for v in versions] == [(v1, None), (v2, sid)]
    assert isinstance(versions[0][2], datetime)


def test_focus_followed_verdicts_done_sessions_until_date(repo):
    a, b, c = _session(repo, D7), _session(repo, D8), _session(repo, D9)
    for sid, followed in ((a, "yes"), (b, "partly"), (c, "no")):
        repo.save_review(sid, "{}", "t", "i", followed)
    repo.set_status(a, SessionStatus.DONE)
    repo.set_status(c, SessionStatus.DONE)
    assert repo.focus_followed_verdicts(D9) == ["yes", "no"]
    assert repo.focus_followed_verdicts(D8) == ["yes"]


def test_transaction_commits_all_writes_together(repo):
    sid = _session(repo)
    with repo.transaction():
        repo.replace_metrics(sid, "python", {"wpm": 120.0})
        repo.set_status(sid, SessionStatus.ANALYSING)
        # not committed yet: a second connection sees nothing
        other = sqlite3.connect(repo.conn.execute("PRAGMA database_list").fetchone()[2])
        assert other.execute("SELECT COUNT(*) FROM metrics").fetchone()[0] == 0
        other.close()
    assert repo.get_metrics(sid) == {"wpm": 120.0}
    assert repo.get_session(sid).status == SessionStatus.ANALYSING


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
