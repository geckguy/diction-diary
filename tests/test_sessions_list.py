"""GET /api/sessions and GET /api/notebook/versions/{id}, called as plain handlers."""

from datetime import date

import pytest

from diction_diary.api import handlers
from diction_diary.api.handlers import ApiError
from diction_diary.app import AppDeps
from diction_diary.config import Config
from diction_diary.models import RUBRIC_DIMENSIONS, SessionStatus
from diction_diary.topics.bank import Topic
from diction_diary.topics.today import TodayService

S = SessionStatus
TRAVEL = Topic("t0001", "Describe a trip.", "travel", "describe", "known", None)
PHILO = Topic("t0002", "Is free will real?", "philosophy", "opinion", "known", None)
D = date(2026, 11, 9)


@pytest.fixture
def deps(tmp_path, repo):
    return AppDeps(
        config=Config(data_dir=tmp_path / "data", web_dir=tmp_path),
        repo=repo,
        clock=lambda: D,
        today=TodayService(repo, [TRAVEL, PHILO], lambda: D),
        worker=None,
    )


def _add(
    deps,
    d=D,
    topic="t0001",
    status=S.DONE,
    duration=100.0,
    wpm=None,
    fillers=None,
    rubric=None,
):
    """One session. `rubric` is one score for every dimension, or None for none."""
    repo = deps.repo
    sid = repo.create_session(d, topic, 1, None, "")
    repo.set_session_meta(sid, duration_s=duration)
    repo.set_status(sid, status)
    if wpm is not None:
        repo.replace_metrics(sid, "python", {"wpm": wpm})
    llm = {}
    if fillers is not None:
        llm["llm_fillers_confirmed_per_min"] = fillers
    if rubric is not None:
        llm |= {f"rubric_{dim}": rubric for dim in RUBRIC_DIMENSIONS}
    if llm:
        repo.replace_metrics(sid, "llm", llm)
    return sid


def _list(deps, **params):
    return handlers.list_sessions(deps, params)


def _ids(body):
    return [item["id"] for item in body["items"]]


def test_list_empty(deps):
    assert _list(deps) == {"items": [], "total": 0, "page": 1, "per_page": 25}


def test_list_item_shape(deps):
    sid = _add(deps, wpm=151.0, fillers=2.4, rubric=3.5)
    repo = deps.repo
    repo.replace_metrics(sid, "llm", {"rubric_clarity": 3.0, "rubric_fluency": 4.0})
    gone = _add(deps, topic="t9999", status=S.COACH_PENDING, wpm=120.0)
    kept = _add(deps, fillers=2.4, rubric=3.0)
    body = _list(deps)
    assert body["total"] == 3
    by_id = {item["id"]: item for item in body["items"]}
    assert by_id[sid] == {
        "id": sid,
        "date": "2026-11-09",
        "attempt": 1,
        "parent_session_id": None,
        "status": "done",
        "duration_s": 100.0,
        "topic": {
            "id": "t0001",
            "prompt": "Describe a trip.",
            "format": "describe",
            "domain": "travel",
        },
        "wpm": 151.0,
        "fillers_per_min": None,  # replaced away above
        "rubric_mean": 3.5,  # the mean of the rubric values present
    }
    assert by_id[gone]["topic"] is None
    assert by_id[gone]["status"] == "coach_pending"
    assert by_id[gone]["fillers_per_min"] is None
    assert by_id[gone]["rubric_mean"] is None
    assert by_id[kept]["fillers_per_min"] == 2.4
    assert by_id[kept]["rubric_mean"] == 3.0


def test_list_filters_by_date_format_domain(deps):
    early = _add(deps, d=date(2026, 11, 1))
    mid = _add(deps, d=date(2026, 11, 5), topic="t0002")
    late = _add(deps, d=date(2026, 11, 9))
    gone = _add(deps, d=date(2026, 11, 5), topic="t9999")
    pending = _add(deps, d=date(2026, 11, 5), status=S.COACH_PENDING)

    assert _ids(_list(deps)) == [late, pending, gone, mid, early]
    body = _list(deps, **{"from": "2026-11-05", "to": "2026-11-05"})  # inclusive
    assert _ids(body) == [pending, gone, mid]
    assert _ids(_list(deps, **{"from": "2026-11-05"})) == [late, pending, gone, mid]
    assert _ids(_list(deps, to="2026-11-04")) == [early]
    assert _ids(_list(deps, format="opinion")) == [mid]
    assert _ids(_list(deps, domain="travel")) == [late, pending, early]
    assert _ids(_list(deps, domain="travel", format="opinion")) == []
    assert _ids(_list(deps, status="coach_pending")) == [pending]
    body = _list(deps, domain="travel", **{"from": "2026-11-02"})
    assert _ids(body) == [late, pending]
    assert body["total"] == 2


def test_list_sorts_nulls_last_both_orders(deps):
    low = _add(deps, wpm=120.0, rubric=2.0, fillers=1.0, duration=60.0)
    high = _add(deps, wpm=160.0, rubric=4.0, fillers=3.0, duration=170.0)
    pending = _add(deps, status=S.COACH_PENDING, wpm=140.0, duration=None)
    tie = _add(deps, wpm=120.0, rubric=2.0, fillers=1.0, duration=60.0)

    for order in ("asc", "desc"):
        ids = _ids(_list(deps, sort="score", order=order))
        assert ids[-1] == pending  # no rubric: last whatever the order
    assert _ids(_list(deps, sort="score")) == [high, tie, low, pending]
    assert _ids(_list(deps, sort="score", order="asc")) == [tie, low, high, pending]
    assert _ids(_list(deps, sort="fillers", order="asc")) == [tie, low, high, pending]
    assert _ids(_list(deps, sort="duration")) == [high, tie, low, pending]
    assert _ids(_list(deps, sort="duration", order="asc"))[-1] == pending
    assert _ids(_list(deps, sort="wpm")) == [high, pending, tie, low]
    assert _ids(_list(deps, sort="wpm", order="asc")) == [tie, low, pending, high]


def test_list_sorts_by_date_then_id(deps):
    a = _add(deps, d=date(2026, 11, 2))
    b = _add(deps, d=date(2026, 11, 1))
    c = _add(deps, d=date(2026, 11, 2))
    assert _ids(_list(deps)) == [c, a, b]
    assert _ids(_list(deps, sort="date", order="desc")) == [c, a, b]
    assert _ids(_list(deps, sort="date", order="asc")) == [b, c, a]


def test_list_paginates(deps):
    sids = [_add(deps) for _ in range(30)]
    newest_first = sids[::-1]
    body = _list(deps, per_page="25", page="2")
    assert body["total"] == 30
    assert (body["page"], body["per_page"]) == (2, 25)
    assert _ids(body) == newest_first[25:]
    assert len(body["items"]) == 5
    assert _ids(_list(deps)) == newest_first[:25]
    assert _ids(_list(deps, per_page="10", page="3")) == newest_first[20:]
    past = _list(deps, page="9")
    assert past["items"] == [] and past["total"] == 30


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("from", "2026-13-01"),
        ("from", "20261101"),
        ("to", "2026-W47-1"),
        ("to", ""),
        ("per_page", "0"),
        ("per_page", "101"),
        ("per_page", "+5"),
        ("sort", "nope"),
        ("order", "up"),
        ("page", "-1"),
        ("page", "0"),
        ("page", "1.5"),
        ("format", "poetry"),
        ("domain", "cooking"),
        ("status", "nope"),
    ],
)
def test_list_bad_query(deps, field, value):
    with pytest.raises(ApiError) as e:
        _list(deps, **{field: value})
    assert (e.value.status, e.value.code, e.value.field) == (400, "bad_query", field)


def test_list_accepts_bounds_and_ignores_none(deps):
    body = _list(deps, per_page="100", page="1", sort=None, order=None)
    assert (body["page"], body["per_page"]) == (1, 100)
    assert _list(deps, per_page="1")["per_page"] == 1


def test_notebook_version_found_and_404(deps):
    sid = _add(deps)
    deps.repo.save_notebook_version(None, "first")
    vid = deps.repo.save_notebook_version(sid, "second")
    body = handlers.notebook_version(deps, vid)
    assert set(body) == {"id", "session_id", "created_at", "content"}
    assert (body["id"], body["session_id"], body["content"]) == (vid, sid, "second")
    assert isinstance(body["created_at"], str)
    with pytest.raises(ApiError) as e:
        handlers.notebook_version(deps, vid + 1)
    assert (e.value.status, e.value.code) == (404, "not_found")
