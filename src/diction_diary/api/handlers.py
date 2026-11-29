"""Request handlers: plain values in, plain values out. No Robyn types here.

A handler signals an HTTP error by raising ApiError; routes.py turns it into a
JSON `{"error": code}` response.
"""

import json
import os
import re
import uuid
from datetime import date
from pathlib import Path

from diction_diary.api.serialize import to_json
from diction_diary.health import check_health
from diction_diary.models import RUBRIC_DIMENSIONS, SessionStatus
from diction_diary.settings import SettingsError, settings_payload
from diction_diary.stats.build import RANGES, build_stats
from diction_diary.topics.bank import DOMAINS, FORMATS
from diction_diary.transcribe.audio import sniff_audio

NOT_FOUND = {"error": "not_found"}
SAFE_METHODS = frozenset({"GET", "HEAD"})
MAX_UPLOAD_BYTES = 25 * 1024 * 1024

# Media type -> file extension. Browsers add parameters (`;codecs=opus`).
AUDIO_TYPES = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/mp4": "mp4",
    "video/mp4": "mp4",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/wave": "wav",
    "audio/x-wav": "wav",
    "audio/vnd.wave": "wav",
}
AUDIO_EXTS = frozenset(AUDIO_TYPES.values())
EXT_TYPES = {"webm": "audio/webm", "mp4": "audio/mp4", "m4a": "audio/mp4",
             "ogg": "audio/ogg", "wav": "audio/wav"}  # fmt: skip


class ApiError(Exception):
    """`field`, when set, names the request field at fault (sent as "field")."""

    def __init__(self, status: int, code: str, field: str | None = None) -> None:
        super().__init__(f"{status} {code}" + (f" {field}" if field else ""))
        self.status = status
        self.code = code
        self.field = field


def audio_ext(content_type: str | None, filename: str) -> str | None:
    """The stored extension for an upload, or None when the type is unsupported.

    Robyn drops each multipart part's own Content-Type, so the client sends the
    recording's type (MediaRecorder's `blob.type`) as the `content_type` form
    field. Only the media type counts, not its parameters. Without that field the
    filename's extension decides; a browser names a bare FormData blob "blob".
    """
    if content_type and content_type.strip():
        media = content_type.split(";", 1)[0].strip().lower()
        return AUDIO_TYPES.get(media)
    ext = Path(filename).suffix.lower().lstrip(".")
    return ext if ext in AUDIO_EXTS else None


def request_guard(
    method: str, host: str | None, origin: str | None, port: int
) -> str | None:
    """An error code when a request must be refused, else None.

    Only `127.0.0.1:<port>` and `localhost:<port>` are accepted as Host, which
    stops DNS rebinding. Writes that carry an Origin must come from the same
    two origins, which stops cross-site form posts.
    """
    allowed = (f"127.0.0.1:{port}", f"localhost:{port}")
    if host not in allowed:
        return "bad_host"
    write = method.upper() not in SAFE_METHODS
    if write and origin is not None and origin not in [f"http://{h}" for h in allowed]:
        return "bad_origin"
    return None


def health(deps, deep: bool) -> dict:
    report = check_health(
        deps.config, deps.transcriber_status, deep=deep, login=deps.login_probe
    )
    return to_json(report)


def today(deps) -> dict:
    return to_json(deps.today.get_today())


def skip_today(deps) -> dict:
    return to_json(deps.today.skip())


def resolve_web_file(web_dir: Path, path: str) -> Path:
    """The file under `web_dir` that `path` names, else index.html (SPA fallback)."""
    root = web_dir.resolve()
    candidate = (root / path).resolve()
    if candidate.is_relative_to(root) and candidate.is_file():
        return candidate
    return web_dir / "index.html"


# Sessions


def _parent(deps, raw: str | None):
    if raw is None or not raw.strip():
        return None
    try:
        parent = deps.repo.get_session(int(raw))
    except ValueError:
        parent = None
    if parent is None:
        raise ApiError(400, "bad_parent")
    return parent


def sweep_uploads(audio_dir: Path) -> int:
    """Removes the temp files a crash mid-upload left behind; returns how many."""
    if not audio_dir.is_dir():
        return 0
    removed = 0
    for tmp in audio_dir.glob(".upload-*"):
        tmp.unlink(missing_ok=True)
        removed += 1
    return removed


def create_session(deps, files: dict[str, bytes], form: dict[str, str]):
    """POST /api/sessions. `files` is Robyn's dict keyed by uploaded filename."""
    if len(files) != 1:
        raise ApiError(400, "audio_required")
    [(filename, data)] = files.items()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "too_large")
    # The bytes first: a blob's `type` can be empty, and its name is "blob".
    ext = sniff_audio(data) or audio_ext(form.get("content_type"), filename)
    if ext is None:
        raise ApiError(415, "unsupported_type")
    parent = _parent(deps, form.get("parent_session_id"))
    if parent is not None:  # try again: same topic, next attempt
        topic_id, attempt = parent.topic_id, parent.attempt + 1
    else:
        topic_id, attempt = form.get("topic_id", ""), 1
        if deps.today.topic(topic_id) is None:
            raise ApiError(400, "bad_topic")

    d = deps.clock()  # the local date
    audio_dir = deps.config.data_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    # Write outside the transaction, which holds the Repo lock that every poll
    # waits on; inside it the file is only renamed to its session's name.
    tmp = audio_dir / f".upload-{uuid.uuid4().hex}.{ext}"
    path = None
    try:
        tmp.write_bytes(data)
        with deps.repo.transaction():
            sid = deps.repo.create_session(
                d, topic_id, attempt, parent.id if parent else None, ""
            )
            path = audio_dir / f"{d.isoformat()}_s{sid:04d}.{ext}"
            deps.repo.set_session_meta(sid, audio_path=str(path))
            os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        if path is not None:
            path.unlink(missing_ok=True)
        raise
    deps.worker.enqueue(sid)
    return 201, {"id": sid}


# POST /api/model/load (Decision 3): only a failed or missing load restarts.
_RELOADABLE = frozenset({"error", "missing"})


def load_model(deps):
    if deps.transcriber_status().state not in _RELOADABLE:
        raise ApiError(409, "not_needed")
    deps.load_model()
    return 202, {"state": "loading"}


def _session_or_404(deps, session_id: int):
    s = deps.repo.get_session(session_id)
    if s is None:
        raise ApiError(404, "not_found")
    return s


def get_session(deps, session_id: int) -> dict:
    s = _session_or_404(deps, session_id)
    repo = deps.repo
    metrics = repo.metrics_by_source(s.id)
    review = repo.get_review_json(s.id)
    topic = deps.today.topic(s.topic_id) if deps.today is not None else None
    return to_json(
        {
            "id": s.id,
            "date": s.date,
            "attempt": s.attempt,
            "parent_session_id": s.parent_session_id,
            "status": s.status,
            "error": s.error,
            "duration_s": s.duration_s,
            "topic": topic,
            "transcript": repo.get_transcript(s.id),
            "findings": repo.get_findings(s.id),
            "metrics": {
                "python": metrics.get("python", {}),
                "llm": metrics.get("llm", {}),
            },
            "review": json.loads(review) if review is not None else None,
        }
    )


# status -> where a retry restarts it
_RETRY_FROM = {
    SessionStatus.COACH_PENDING: SessionStatus.ANALYSING,
    SessionStatus.FAILED: SessionStatus.RECORDED,
}


def retry_session(deps, session_id: int):
    s = _session_or_404(deps, session_id)
    target = _RETRY_FROM.get(s.status)
    if target is None or s.error == "no_speech":
        raise ApiError(409, "cannot_retry")
    deps.repo.set_status(s.id, target)
    deps.worker.enqueue(s.id)
    return 202, {"id": s.id, "status": target.value}


def session_audio(deps, session_id: int) -> tuple[bytes, str]:
    s = _session_or_404(deps, session_id)
    path = Path(s.audio_path)
    if not path.is_file():
        raise ApiError(404, "not_found")
    ext = path.suffix.lower().lstrip(".")
    return path.read_bytes(), EXT_TYPES.get(ext, "application/octet-stream")


LIST_PARAMS = ("from", "to", "format", "domain", "status", "sort", "order",
               "page", "per_page")  # fmt: skip
_SORTS = ("date", "duration", "wpm", "fillers", "score")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DIGITS = re.compile(r"[0-9]+")


def _bad(field: str) -> ApiError:
    return ApiError(400, "bad_query", field=field)


def _date_param(params: dict, name: str) -> date | None:
    raw = params.get(name)
    if raw is None:
        return None
    if not _ISO_DATE.fullmatch(raw):
        raise _bad(name)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise _bad(name) from None


def _int_param(params: dict, name: str, default: int, lo: int, hi: int) -> int:
    raw = params.get(name)
    if raw is None:
        return default
    if not _DIGITS.fullmatch(raw) or not lo <= int(raw) <= hi:
        raise _bad(name)
    return int(raw)


def _choice_param(params: dict, name: str, choices, default=None):
    raw = params.get(name)
    if raw is None:
        return default
    if raw not in choices:
        raise _bad(name)
    return raw


def _list_item(deps, s, metrics: dict[str, dict[str, float]]) -> dict:
    python, llm = metrics.get("python", {}), metrics.get("llm", {})
    rubric = [llm[f"rubric_{d}"] for d in RUBRIC_DIMENSIONS if f"rubric_{d}" in llm]
    topic = deps.today.topic(s.topic_id)
    return {
        "id": s.id,
        "date": s.date.isoformat(),
        "attempt": s.attempt,
        "parent_session_id": s.parent_session_id,
        "status": s.status.value,
        "duration_s": s.duration_s,
        "topic": None
        if topic is None
        else {
            "id": topic.id,
            "prompt": topic.prompt,
            "format": topic.format,
            "domain": topic.domain,
        },
        "wpm": python.get("wpm"),
        "fillers_per_min": llm.get("llm_fillers_confirmed_per_min"),
        "rubric_mean": sum(rubric) / len(rubric) if rubric else None,
    }


_SORT_KEYS = {
    "date": lambda item: item["date"],
    "duration": lambda item: item["duration_s"],
    "wpm": lambda item: item["wpm"],
    "fillers": lambda item: item["fillers_per_min"],
    "score": lambda item: item["rubric_mean"],
}


def list_sessions(deps, params: dict[str, str | None]) -> dict:
    """GET /api/sessions. `params` maps LIST_PARAMS names to raw values (None if
    absent). Any bad value -> 400 bad_query naming the parameter."""
    since = _date_param(params, "from")
    until = _date_param(params, "to")
    fmt = _choice_param(params, "format", FORMATS)
    domain = _choice_param(params, "domain", DOMAINS)
    status = _choice_param(params, "status", [s.value for s in SessionStatus])
    sort = _choice_param(params, "sort", _SORTS, "date")
    order = _choice_param(params, "order", ("asc", "desc"), "desc")
    page = _int_param(params, "page", 1, 1, 10**9)
    per_page = _int_param(params, "per_page", 25, 1, 100)

    rows = deps.repo.list_sessions(
        since, until, SessionStatus(status) if status else None
    )
    items = [_list_item(deps, s, m) for s, m in rows]
    # Topics aren't in the DB: format and domain go through the bank.
    if fmt is not None:
        items = [i for i in items if i["topic"] and i["topic"]["format"] == fmt]
    if domain is not None:
        items = [i for i in items if i["topic"] and i["topic"]["domain"] == domain]

    # Ties by id descending; nulls last in either order. sort() is stable, also
    # with reverse=True, so the id order survives among equal keys.
    key = _SORT_KEYS[sort]
    items.sort(key=lambda i: i["id"], reverse=True)
    present = [i for i in items if key(i) is not None]
    present.sort(key=key, reverse=order == "desc")
    ordered = present + [i for i in items if key(i) is None]

    start = (page - 1) * per_page
    return {
        "items": ordered[start : start + per_page],
        "total": len(ordered),
        "page": page,
        "per_page": per_page,
    }


def stats(deps, raw_range: str | None) -> dict:
    """GET /api/stats?range=2w|3m|all (default 3m); a bad range -> 400 bad_query."""
    range_ = _choice_param({"range": raw_range}, "range", RANGES, "3m")
    bank_by_id = {t.id: t for t in deps.today.bank}
    return build_stats(deps.repo, bank_by_id, deps.clock(), range_)


def notebook_version(deps, version_id: int) -> dict:
    row = deps.repo.notebook_version(version_id)
    if row is None:
        raise ApiError(404, "not_found")
    vid, sid, created_at, content = row
    return to_json(
        {"id": vid, "session_id": sid, "created_at": created_at, "content": content}
    )


def notebook(deps) -> dict:
    return to_json(
        {
            "content": deps.repo.latest_notebook(),
            "versions": [
                {"id": vid, "session_id": sid, "created_at": at}
                for vid, sid, at in deps.repo.notebook_versions()
            ],
        }
    )


# Settings


def get_settings(deps) -> dict:
    return settings_payload(deps.settings)


def put_settings(deps, body: str) -> dict:
    """PUT /api/settings: any subset of the settings keys, as a JSON object."""
    try:
        patch = json.loads(body)
    except (TypeError, ValueError):
        raise ApiError(400, "bad_json") from None
    if not isinstance(patch, dict):
        raise ApiError(400, "bad_json")
    try:
        deps.settings.update(patch)
    except SettingsError as e:
        raise ApiError(400, e.code, field=e.field) from None
    return settings_payload(deps.settings)


# Debug handlers, registered only with --dev-fakes.


def worker_alive(worker) -> dict:
    return {"alive": worker is not None and worker.is_alive()}
