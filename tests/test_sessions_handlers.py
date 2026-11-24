"""Session API handlers, called directly with plain values (no server)."""

from datetime import date, datetime, timedelta, timezone

import pytest

from diction_diary.__main__ import local_today
from diction_diary.api import handlers
from diction_diary.api.handlers import ApiError, audio_ext
from diction_diary.app import AppDeps
from diction_diary.config import Config
from diction_diary.models import SessionStatus
from diction_diary.topics.bank import Topic
from diction_diary.topics.today import TodayService

S = SessionStatus
TOPIC = Topic("t0001", "Describe a trip.", "travel", "describe", "known", None)
D = date(2026, 11, 9)


class RecordingWorker:
    def __init__(self):
        self.queued = []

    def enqueue(self, sid):
        self.queued.append(sid)

    def is_alive(self):
        return True


@pytest.fixture
def deps(tmp_path, repo):
    return _deps(tmp_path, repo, lambda: D)


def _deps(tmp_path, repo, clock):
    return AppDeps(
        config=Config(data_dir=tmp_path / "data", web_dir=tmp_path),
        repo=repo,
        clock=clock,
        today=TodayService(repo, [TOPIC], clock),
        worker=RecordingWorker(),
    )


def _create(deps, files=None, **form):
    files = {"a.webm": b"audio-bytes"} if files is None else files
    form.setdefault("topic_id", "t0001")
    return handlers.create_session(deps, files, form)


def _error(fn, *a):
    with pytest.raises(ApiError) as e:
        fn(*a)
    return e.value.status, e.value.code


def test_audio_ext_ignores_media_type_parameters():
    assert audio_ext("audio/webm;codecs=opus", "blob") == "webm"
    assert audio_ext("audio/mp4;codecs=mp4a.40.2", "blob") == "mp4"
    assert audio_ext(" Audio/OGG ; codecs=opus", "blob") == "ogg"
    assert audio_ext("audio/x-m4a", "x") == "m4a"
    assert audio_ext("audio/wav", "x") == "wav"
    assert audio_ext("text/plain", "a.webm") is None  # an explicit type wins
    assert audio_ext(None, "clip.WEBM") == "webm"
    assert audio_ext("", "clip.m4a") == "m4a"
    assert audio_ext(None, "blob") is None
    assert audio_ext(None, "notes.txt") is None


def test_create_saves_audio_and_enqueues(deps, tmp_path):
    status, body = _create(deps, content_type="audio/webm;codecs=opus")
    assert status == 201
    sid = body["id"]
    s = deps.repo.get_session(sid)
    assert (s.date, s.topic_id, s.attempt, s.parent_session_id) == (D, "t0001", 1, None)
    assert s.status == S.RECORDED
    path = tmp_path / "data" / "audio" / f"2026-11-09_s{sid:04d}.webm"
    assert s.audio_path == str(path) and path.read_bytes() == b"audio-bytes"
    assert deps.worker.queued == [sid]


def test_create_uses_the_local_date_at_2359(tmp_path, repo):
    # 23:59 local (UTC-5) is already the next day in UTC
    late = datetime(2026, 11, 9, 23, 59, tzinfo=timezone(timedelta(hours=-5)))
    deps = _deps(tmp_path, repo, lambda: local_today(lambda: late))
    _, body = _create(deps)
    s = repo.get_session(body["id"])
    assert s.date == date(2026, 11, 9)
    assert s.audio_path.endswith(f"2026-11-09_s{body['id']:04d}.webm")


def test_create_rejects_bad_input(deps):
    assert _error(_create, deps, {}) == (400, "audio_required")
    two = {"a.webm": b"x", "b.webm": b"y"}
    assert _error(_create, deps, two) == (400, "audio_required")
    big = {"a.webm": b"x" * (handlers.MAX_UPLOAD_BYTES + 1)}
    assert _error(_create, deps, big)[0] == 413
    with pytest.raises(ApiError) as e:
        _create(deps, topic_id="nope")
    assert (e.value.status, e.value.code) == (400, "bad_topic")
    with pytest.raises(ApiError) as e:
        _create(deps, {"notes.txt": b"x"}, content_type="text/plain")
    assert e.value.status == 415
    with pytest.raises(ApiError) as e:
        _create(deps, parent_session_id="999")
    assert (e.value.status, e.value.code) == (400, "bad_parent")
    with pytest.raises(ApiError) as e:
        _create(deps, parent_session_id="x")
    assert (e.value.status, e.value.code) == (400, "bad_parent")
    assert deps.repo.sessions_on(D) == [] and deps.worker.queued == []


def test_try_again_takes_parent_attempt_and_topic(deps):
    _, first = _create(deps)
    _, second = _create(deps, topic_id="", parent_session_id=str(first["id"]))
    s = deps.repo.get_session(second["id"])
    assert (s.attempt, s.parent_session_id, s.topic_id) == (2, first["id"], "t0001")
    _, third = _create(deps, parent_session_id=str(second["id"]))
    assert deps.repo.get_session(third["id"]).attempt == 3


def test_record_again_after_no_speech_keeps_the_topic(deps):
    # Feedback's "Record again" posts the failed session as the parent, so the
    # new take is that topic's next attempt, whatever today's topic is.
    _, first = _create(deps)
    deps.repo.set_status(first["id"], S.FAILED, "no_speech")
    _, again = _create(deps, topic_id="", parent_session_id=str(first["id"]))
    s = deps.repo.get_session(again["id"])
    assert (s.attempt, s.parent_session_id, s.topic_id) == (2, first["id"], "t0001")


def test_get_session_shape(deps):
    _, body = _create(deps)
    sid = body["id"]
    deps.repo.replace_metrics(sid, "python", {"wpm": 120.0})
    deps.repo.replace_metrics(sid, "llm", {"rubric_clarity": 4.0})
    got = handlers.get_session(deps, sid)
    assert set(got) == {
        "id", "date", "attempt", "parent_session_id", "status", "error",
        "duration_s", "topic", "transcript", "findings", "metrics", "review",
    }  # fmt: skip
    assert got["metrics"] == {"python": {"wpm": 120.0}, "llm": {"rubric_clarity": 4.0}}
    assert got["status"] == "recorded" and got["date"] == "2026-11-09"
    assert got["topic"]["id"] == "t0001"
    assert got["transcript"] is None and got["review"] is None
    assert _error(handlers.get_session, deps, 999) == (404, "not_found")


@pytest.mark.parametrize(
    "status,error,expected",
    [
        (S.FAILED, "transcription", S.RECORDED),
        (S.FAILED, "internal", S.RECORDED),
        (S.COACH_PENDING, "coach_timeout", S.ANALYSING),
    ],
)
def test_retry_resets_and_enqueues(deps, status, error, expected):
    _, body = _create(deps)
    sid = body["id"]
    deps.repo.set_status(sid, status, error)
    code, out = handlers.retry_session(deps, sid)
    assert code == 202 and out["status"] == expected.value
    s = deps.repo.get_session(sid)
    assert (s.status, s.error) == (expected, None)
    assert deps.worker.queued == [sid, sid]


@pytest.mark.parametrize(
    "status,error",
    [(S.FAILED, "no_speech"), (S.DONE, None), (S.RECORDED, None), (S.ANALYSING, None)],
)
def test_retry_conflicts(deps, status, error):
    _, body = _create(deps)
    deps.repo.set_status(body["id"], status, error)
    assert _error(handlers.retry_session, deps, body["id"]) == (409, "cannot_retry")
    assert _error(handlers.retry_session, deps, 999) == (404, "not_found")


def test_audio_bytes_and_type(deps):
    _, body = _create(deps, {"blob": b"m4a-bytes"}, content_type="audio/mp4")
    data, kind = handlers.session_audio(deps, body["id"])
    assert (data, kind) == (b"m4a-bytes", "audio/mp4")
    assert _error(handlers.session_audio, deps, 999) == (404, "not_found")


def test_notebook(deps):
    assert handlers.notebook(deps) == {"content": None, "versions": []}
    _, body = _create(deps)
    v = deps.repo.save_notebook_version(body["id"], "# nb")
    out = handlers.notebook(deps)
    assert out["content"] == "# nb"
    [ver] = out["versions"]
    assert (ver["id"], ver["session_id"]) == (v, body["id"])
    datetime.fromisoformat(ver["created_at"])


# Upload sniffing (Review Focus 2): the bytes decide before the declared type.

WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 28
MP4 = b"\x00\x00\x00\x1cftypM4A " + b"\x00" * 20


def _stored_ext(deps, body) -> str:
    return deps.repo.get_session(body["id"]).audio_path.rsplit(".", 1)[1]


def test_upload_with_empty_type_and_blob_name_accepted_by_sniff(deps):
    # a FormData blob with an empty `type`: no content type, named "blob"
    status, body = _create(deps, {"blob": WEBM}, content_type="")
    assert status == 201 and _stored_ext(deps, body) == "webm"
    status, body = _create(deps, {"blob": WEBM})  # no content_type field at all
    assert status == 201 and _stored_ext(deps, body) == "webm"
    assert len(deps.worker.queued) == 2


def test_upload_mp4_with_safari_type(deps):
    status, body = _create(
        deps, {"blob": MP4}, content_type="audio/mp4;codecs=mp4a.40.2"
    )
    assert status == 201 and _stored_ext(deps, body) == "mp4"


def test_sniffed_container_beats_declared_type(deps):
    # Chrome can record webm under a mislabelled type; the bytes win
    _, body = _create(deps, {"a.mp4": WEBM}, content_type="audio/mp4")
    assert _stored_ext(deps, body) == "webm"


def test_upload_garbage_415(deps):
    assert _error(_create, deps, {"blob": b"garbage bytes"}) == (
        415,
        "unsupported_type",
    )
    with pytest.raises(ApiError) as e:
        _create(deps, {"blob": b"garbage bytes"}, content_type="")
    assert (e.value.status, e.value.code) == (415, "unsupported_type")
    assert deps.repo.sessions_on(D) == [] and deps.worker.queued == []
    assert not list((deps.config.data_dir / "audio").glob("*"))


def test_create_write_failure_leaves_no_session_or_file(deps, monkeypatch):
    from pathlib import Path

    real = Path.write_bytes

    def full(self, data):
        real(self, data[:3])  # a partial file, then the disk fills
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_bytes", full)
    with pytest.raises(OSError):
        _create(deps, {"blob": WEBM})
    assert deps.repo.sessions_on(D) == [] and deps.worker.queued == []
    assert not list((deps.config.data_dir / "audio").glob("*"))


def test_audio_is_written_outside_the_transaction(deps, monkeypatch):
    from pathlib import Path

    seen = []
    real = Path.write_bytes

    def spy(self, data):
        seen.append(deps.repo._tx_depth)
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", spy)
    _create(deps, {"blob": WEBM})
    assert seen == [0]


# POST /api/model/load (Decision 3)


@pytest.mark.parametrize("state", ["error", "missing"])
def test_model_load_202_on_error_and_409_when_ready(deps, state):
    from diction_diary.models import ModelStatus

    current = {"state": state}
    loads = []
    deps.transcriber_status = lambda: ModelStatus(current["state"])
    deps.load_model = lambda: loads.append(1)
    assert handlers.load_model(deps) == (202, {"state": "loading"})
    assert loads == [1]
    for busy in ("checking", "downloading", "loading", "ready"):
        current["state"] = busy
        assert _error(handlers.load_model, deps) == (409, "not_needed")
    assert loads == [1]
