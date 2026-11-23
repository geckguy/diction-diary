import json
import shutil
from datetime import date

import pytest

from diction_diary.coach.base import CoachError
from diction_diary.coach.fake import FakeCoachProvider, fake_review
from diction_diary.coach.schema import AddedFinding, FindingVerdict, ReviewResponse
from diction_diary.models import RUBRIC_DIMENSIONS, SessionStatus, Transcript, Word
from diction_diary.transcribe import AudioError, FakeTranscriber
from diction_diary.transcribe.audio import probe_duration

S = SessionStatus


def words_transcript(texts: list[str], spacing: float = 0.5) -> Transcript:
    words = [
        Word(i, t, i * spacing, i * spacing + spacing * 0.8, None)
        for i, t in enumerate(texts)
    ]
    return Transcript(" ".join(texts), words, "en")


def test_happy_path_stores_everything(pipe, repo, sid, tmp_path):
    pipe.process(sid)
    s = repo.get_session(sid)
    assert s.status == S.DONE and s.error is None
    assert repo.get_review_json(sid)
    assert repo.latest_notebook() == fake_review().notebook
    assert (tmp_path / "data" / "notebook.md").read_text() == fake_review().notebook
    m = repo.get_metrics(sid)
    assert "wpm" in m and "rubric_clarity" in m and "llm_fillers_confirmed_per_min" in m
    assert {f"rubric_{d}" for d in RUBRIC_DIMENSIONS} <= set(m)
    assert repo.topic_log()[-1].action == "done"
    assert (s.transcriber, s.provider, s.model) == ("fake", "fake", "fake")
    assert s.duration_s == pytest.approx(1.0, abs=0.1)
    assert repo.get_transcript(sid).words
    llm = [f for f in repo.get_findings(sid) if f.source == "llm"]
    assert [(f.kind, f.verdict) for f in llm] == [("restart", "added")]
    assert set(pipe.timings) == {"convert_s", "transcribe_s", "analyse_s", "coach_s"}


def test_no_speech_skips_coach(make_pipe, repo, sid, coach):
    t = words_transcript(["[breath]", "Hello", "there", "[laughter]", "friend."])
    make_pipe(FakeTranscriber(t), coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.FAILED, "no_speech") and coach.calls == []
    assert repo.get_transcript(sid) == t  # kept for the record


def test_five_breaths_are_no_speech(make_pipe, repo, sid, coach):
    t = words_transcript(["[breath]"] * 5 + ["hi"])
    make_pipe(FakeTranscriber(t), coach).process(sid)
    assert repo.get_session(sid).error == "no_speech" and coach.calls == []


def test_five_fillers_are_no_speech(make_pipe, repo, sid, coach):
    t = words_transcript(["[UM]", "[UH]", "[UM]", "um,", "Uh."])
    make_pipe(FakeTranscriber(t), coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.FAILED, "no_speech") and coach.calls == []


def test_five_real_words_among_fillers_are_speech(make_pipe, repo, sid):
    t = words_transcript(["[UM]", "I", "[UH]", "went", "there", "last", "year."])
    coach = FakeCoachProvider([fake_review().model_copy(update={"added_findings": []})])
    make_pipe(FakeTranscriber(t), coach).process(sid)
    assert repo.get_session(sid).status == S.DONE and len(coach.calls) == 1


def test_coach_failure_keeps_python_results(make_pipe, repo, sid):
    coach = FakeCoachProvider([CoachError("timeout", "slow")])
    make_pipe(coach=coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.COACH_PENDING, "coach_timeout")
    assert "wpm" in repo.get_metrics(sid)
    assert "rubric_clarity" not in repo.get_metrics(sid)
    assert repo.get_review_json(sid) is None
    assert repo.get_findings(sid) and repo.get_transcript(sid)
    assert repo.latest_notebook() is None
    assert [e.action for e in repo.topic_log()] == []


def _adoption(repo, session_id=1):
    """adopted_count of the suggestions made in `session_id`."""
    return repo.conn.execute(
        "SELECT adopted_count FROM suggestions WHERE session_id = ? ORDER BY id",
        (session_id,),
    ).fetchall()


def test_retry_from_coach_pending_is_idempotent(make_pipe, make_session, repo):
    # an earlier session suggested a word this transcript uses, so adoption counts
    earlier = make_session()
    assert earlier == 1
    repo.save_suggestions(earlier, [("very quiet", "quiet")])
    sid = make_session()
    coach = FakeCoachProvider([CoachError("exit", "logged out"), fake_review()])
    pipe = make_pipe(coach=coach)
    pipe.process(sid)
    assert repo.get_session(sid).status == S.COACH_PENDING
    python_before = len([f for f in repo.get_findings(sid) if f.source == "python"])
    assert [tuple(r) for r in _adoption(repo)] == [(0,)]

    repo.set_status(sid, S.ANALYSING)  # what POST /retry does
    pipe.process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.DONE, None)
    findings = repo.get_findings(sid)
    assert len([f for f in findings if f.source == "python"]) == python_before
    assert len([f for f in findings if f.source == "llm"]) == 1
    assert [tuple(r) for r in _adoption(repo)] == [(1,)]  # counted exactly once
    assert len(coach.calls) == 2
    # a verdict landed on a python finding id from this run
    assert any(f.verdict in ("confirmed", "rejected") for f in findings)

    pipe.process(sid)  # done: a stray re-enqueue changes nothing
    assert len(coach.calls) == 2 and [tuple(r) for r in _adoption(repo)] == [(1,)]
    assert len(repo.notebook_versions()) == 1
    assert len(repo.get_findings(sid)) == len(findings)


def test_retry_passes_previous_attempt(pipe, make_session, repo, coach):
    first = make_session()
    pipe.process(first)
    second = make_session(attempt=2, parent=first)
    pipe.process(second)
    assert coach.calls[0].previous_attempt is None
    stored = ReviewResponse.model_validate_json(repo.get_review_json(first))
    assert coach.calls[-1].previous_attempt == stored
    assert repo.get_session(second).status == S.DONE


def test_request_carries_history_and_repo_ids(pipe, make_session, repo, coach):
    first = make_session()
    pipe.process(first)
    second = make_session()
    pipe.process(second)
    req = coach.calls[-1]
    ids = {f.id for f in repo.get_findings(second) if f.source == "python"}
    assert {f.id for f in req.analysis.findings} == ids and None not in ids
    assert req.notebook == fake_review().notebook
    assert req.topic.id == "t0001"
    assert req.transcript == repo.get_transcript(second)


def test_rejected_filler_not_counted(make_pipe, repo, sid):
    # two certain fillers; speech runs from 0 s to 60 s
    texts = ["[UM]", "I", "went", "[UH]", "to", "the", "shop", "today."]
    words = [Word(i, t, i * 8.0, i * 8.0 + 0.5, None) for i, t in enumerate(texts)]
    words[-1] = Word(7, "today.", 59.0, 60.0, None)
    t = Transcript(" ".join(texts), words, "en")

    class Coach(FakeCoachProvider):
        def review(self, req):
            self.calls.append(req)
            fillers = [f.id for f in req.analysis.findings if f.kind == "filler"]
            assert len(fillers) == 2
            return fake_review().model_copy(
                update={
                    "finding_verdicts": [
                        FindingVerdict(finding_id=fillers[0], verdict="rejected"),
                        FindingVerdict(finding_id=fillers[1], verdict="confirmed"),
                        FindingVerdict(finding_id=9999, verdict="confirmed"),
                    ],
                    "added_findings": [],
                }
            )

    make_pipe(FakeTranscriber(t), Coach()).process(sid)
    m = repo.get_metrics(sid)
    assert m["speaking_time_s"] == 60.0
    assert m["llm_fillers_confirmed_per_min"] == 1.0
    verdicts = [f.verdict for f in repo.get_findings(sid) if f.kind == "filler"]
    assert verdicts == ["rejected", "confirmed"]


def test_added_filler_counts_and_odd_kinds_are_normalised(make_pipe, repo, sid):
    texts = ["I", "went", "to", "the", "shop", "er", "today."]
    words = [Word(i, t, i * 10.0, i * 10.0 + 0.5, None) for i, t in enumerate(texts)]
    t = Transcript(" ".join(texts), words, "en")
    added = [
        AddedFinding(kind="Filler", term="er", start_idx=5, end_idx=5, note="n"),
        AddedFinding(kind="weird thing", term="shop", start_idx=4, end_idx=4, note="n"),
        AddedFinding(kind="filler", term="x", start_idx=6, end_idx=99, note="n"),
    ]
    review = fake_review().model_copy(
        update={"finding_verdicts": [], "added_findings": added}
    )
    make_pipe(FakeTranscriber(t), FakeCoachProvider([review])).process(sid)
    llm = [f for f in repo.get_findings(sid) if f.source == "llm"]
    assert [(f.kind, f.verdict) for f in llm] == [
        ("filler", "added"),
        ("other", "added"),
    ]
    # the python pass found "er" too (not rejected), plus one added: 2 per minute
    m = repo.get_metrics(sid)
    assert m["speaking_time_s"] == 60.5
    assert m["llm_fillers_confirmed_per_min"] == pytest.approx(2 / (60.5 / 60))


def test_issue_spans_checked_against_all_stored_words(make_pipe, repo, sid):
    # a [breath] means the speech word count is lower than the stored word count;
    # a span on the last stored word must survive
    texts = ["[breath]", "One", "two", "three", "four", "five", "six."]
    t = words_transcript(texts)
    review = fake_review()
    issue = review.issues[0].model_copy(update={"start_idx": 5, "end_idx": 6})
    review = review.model_copy(
        update={"issues": [issue, review.issues[1]], "added_findings": []}
    )
    make_pipe(FakeTranscriber(t), FakeCoachProvider([review])).process(sid)
    stored = json.loads(repo.get_review_json(sid))
    assert (stored["issues"][0]["start_idx"], stored["issues"][0]["end_idx"]) == (5, 6)


def test_audio_error_fails_as_transcription(make_pipe, repo, tmp_path, coach):
    bad = tmp_path / "bad.webm"
    bad.write_bytes(b"not audio")
    sid = repo.create_session(date(2026, 11, 9), "t0001", 1, None, str(bad))
    make_pipe(coach=coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.FAILED, "transcription") and coach.calls == []


def test_transcriber_exception_fails_as_transcription(make_pipe, repo, sid, coach):
    class Broken(FakeTranscriber):
        def transcribe(self, wav):
            raise RuntimeError("MPS out of memory")

    make_pipe(Broken(), coach).process(sid)
    assert (repo.get_session(sid).status, repo.get_session(sid).error) == (
        S.FAILED,
        "transcription",
    )


def test_transcribe_loads_the_model_first(make_pipe, repo, sid):
    loads = []

    class Lazy(FakeTranscriber):
        def ensure_model(self, progress=None):
            loads.append(1)

    make_pipe(Lazy()).process(sid)
    assert loads == [1] and repo.get_session(sid).status == S.DONE


def test_other_exception_fails_as_internal(make_pipe, repo, sid, caplog):
    class Odd(FakeCoachProvider):
        def review(self, req):
            raise KeyError("bug")

    make_pipe(coach=Odd()).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.FAILED, "internal")
    assert "Traceback" in caplog.text or any(r.exc_info for r in caplog.records)


def test_resume_from_analysing_skips_transcription(make_pipe, repo, sid, coach):
    make_pipe(coach=FakeCoachProvider([CoachError("invalid")])).process(sid)
    repo.set_status(sid, S.ANALYSING)

    class Never(FakeTranscriber):
        def transcribe(self, wav):
            raise AssertionError("transcribed again")

    make_pipe(Never(), coach).process(sid)
    assert repo.get_session(sid).status == S.DONE


def test_done_write_is_atomic(make_pipe, repo, sid, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(repo, "save_review", boom)
    make_pipe().process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.FAILED, "internal")
    m = repo.get_metrics(sid)
    assert "wpm" in m and "rubric_clarity" not in m  # llm writes rolled back
    assert [f for f in repo.get_findings(sid) if f.source == "llm"] == []
    assert repo.latest_notebook() is None


def test_live_browser_webm_reaches_done(make_pipe, repo, live_webm, coach, tmp_path):
    """Chrome's MediaRecorder WebM has no duration in its header (I1)."""
    audio = tmp_path / "live.webm"  # a copy: the pipeline remuxes it in place
    shutil.copyfile(live_webm, audio)
    with pytest.raises(AudioError):
        probe_duration(audio)  # the fixture really is header-less
    sid = repo.create_session(date(2026, 11, 9), "t0001", 1, None, str(audio))
    make_pipe(coach=coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.DONE, None)
    assert s.duration_s == pytest.approx(2.0, abs=0.1)
    assert len(coach.calls) == 1
    # remuxed for playback: the stored file now has a duration (Decision 7)
    assert probe_duration(audio) == pytest.approx(2.0, abs=0.1)


def test_remux_failure_not_fatal(make_pipe, repo, sid, coach, monkeypatch, caplog):
    from diction_diary.worker import pipeline

    def broken(path):
        raise AudioError("ffmpeg remux failed")

    monkeypatch.setattr(pipeline, "remux_webm", broken)
    make_pipe(coach=coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.DONE, None)
    assert "remux" in caplog.text


def test_ensure_model_failure_fails_as_transcription(make_pipe, repo, sid, coach):
    class Unloadable(FakeTranscriber):
        def ensure_model(self, progress=None):
            raise RuntimeError("model files missing")

    make_pipe(Unloadable(), coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.FAILED, "transcription")
    assert coach.calls == [] and repo.get_transcript(sid) is None


def test_request_carries_session_date_and_attempt(pipe, make_session, repo, coach):
    first = make_session(d=date(2026, 11, 8))
    pipe.process(first)
    second = make_session(attempt=2, parent=first, d=date(2026, 11, 9))
    pipe.process(second)
    assert [(r.session_date, r.attempt) for r in coach.calls] == [
        (date(2026, 11, 8), 1),
        (date(2026, 11, 9), 2),
    ]
    assert "(first seen 2026-11-09)" in repo.latest_notebook()


def test_post_commit_failure_keeps_done(make_pipe, repo, sid, monkeypatch, caplog):
    """The review is committed; a broken notebook.md mirror must not undo `done`."""
    import diction_diary.worker.pipeline as pipeline_mod

    def boom(*a, **k):
        raise ValueError("unexpected mirror bug")

    monkeypatch.setattr(pipeline_mod, "write_notebook_file", boom)
    make_pipe().process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.DONE, None)
    assert repo.get_review_json(sid) and repo.latest_notebook()
    rec = [r for r in caplog.records if "notebook.md" in r.getMessage()]
    assert rec and rec[0].exc_info is not None


def _counts(repo, coach):
    return (
        len(coach.calls),
        [tuple(r) for r in _adoption(repo)],
        repo.conn.execute("SELECT COUNT(*) FROM suggestions").fetchone()[0],
        len(repo.notebook_versions()),
        [e.action for e in repo.topic_log()].count("done"),
        len(repo.get_findings(2)),
    )


@pytest.mark.parametrize("resume_from", [S.RECORDED, S.TRANSCRIBING, S.ANALYSING])
def test_stored_review_is_never_reviewed_again(
    make_pipe, make_session, repo, resume_from
):
    # adoption only counts when an earlier session suggested a word used here
    earlier = make_session()
    repo.save_suggestions(earlier, [("very quiet", "quiet")])
    sid = make_session()
    coach = FakeCoachProvider()
    make_pipe(coach=coach).process(sid)
    assert repo.get_session(sid).status == S.DONE
    before = _counts(repo, coach)
    assert before[1] == [(1,)]

    # an older build flipped a reviewed session to failed/internal; the user
    # retries it (failed -> recorded), or the worker re-queues it on start
    repo.set_status(sid, S.FAILED, "internal")
    repo.set_status(sid, resume_from)

    class Never(FakeTranscriber):
        def ensure_model(self, progress=None):
            raise AssertionError("loaded the model again")

        def transcribe(self, wav):
            raise AssertionError("transcribed again")

    make_pipe(Never(), coach).process(sid)
    s = repo.get_session(sid)
    assert (s.status, s.error) == (S.DONE, None)
    assert _counts(repo, coach) == before
