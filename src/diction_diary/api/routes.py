"""Adapts Robyn requests and responses to the plain handlers in handlers.py."""

import functools
import json
import logging
import mimetypes

from robyn import Request, Response, Robyn

from diction_diary.api import handlers
from diction_diary.api.handlers import ApiError

log = logging.getLogger(__name__)

# Non-`text/` types that are text, so they carry a charset.
_TEXT_TYPES = frozenset({"application/javascript"})


def _json(status: int, body) -> Response:
    return Response(status, {"Content-Type": "application/json"}, json.dumps(body))


def _safe(fn):
    """JSON bodies for errors: ApiError -> its status and code; anything else is
    logged and becomes 500 {"error": "internal"} instead of Robyn's text 500."""

    @functools.wraps(fn)
    def wrapper(request: Request):
        try:
            out = fn(request)
        except ApiError as e:
            body = {"error": e.code}
            if e.field is not None:
                body["field"] = e.field
            return _json(e.status, body)
        except Exception:
            log.exception("%s %s failed", request.method, request.url.path)
            return _json(500, {"error": "internal"})
        if isinstance(out, Response):
            return out
        if isinstance(out, tuple):
            return _json(*out)
        return _json(200, out)

    return wrapper


_MAX_ID = 2**63 - 1  # SQLite's INTEGER range; a larger id would overflow


def _path_id(request: Request) -> int:
    try:
        value = int(request.path_params["id"])
    except (KeyError, ValueError):
        raise ApiError(404, "not_found") from None
    if not 0 <= value <= _MAX_ID:
        raise ApiError(404, "not_found")
    return value


def register(app: Robyn, deps) -> None:
    @app.before_request()
    def guard(request: Request):
        error = handlers.request_guard(
            request.method,
            request.headers.get("host"),
            request.headers.get("origin"),
            deps.config.port,
        )
        if error is not None:
            return _json(403, {"error": error})
        return request

    @app.get("/api/health")
    @_safe
    def health(request: Request):
        return handlers.health(deps, deep=request.query_params.get("deep", None) == "1")

    if deps.today is not None:

        @app.get("/api/today")
        @_safe
        def today(request: Request):
            return handlers.today(deps)

        @app.post("/api/today/skip")
        @_safe
        def skip_today(request: Request):
            return handlers.skip_today(deps)

        @app.get("/api/stats")
        @_safe
        def stats(request: Request):
            return handlers.stats(deps, request.query_params.get("range", None))

    if deps.today is not None and deps.worker is not None:

        @app.get("/api/sessions")
        @_safe
        def list_sessions(request: Request):
            params = {
                name: request.query_params.get(name, None)
                for name in handlers.LIST_PARAMS
            }
            return handlers.list_sessions(deps, params)

        @app.post("/api/sessions")
        @_safe
        def create_session(request: Request):
            # Robyn keys request.files by the uploaded file's name, not the form
            # field, and drops each part's Content-Type (see handlers.audio_ext).
            return handlers.create_session(deps, request.files, request.form_data)

        @app.get("/api/sessions/:id")
        @_safe
        def get_session(request: Request):
            return handlers.get_session(deps, _path_id(request))

        @app.post("/api/sessions/:id/retry")
        @_safe
        def retry_session(request: Request):
            return handlers.retry_session(deps, _path_id(request))

        @app.get("/api/sessions/:id/audio")
        @_safe
        def session_audio(request: Request):
            data, kind = handlers.session_audio(deps, _path_id(request))
            return Response(200, {"Content-Type": kind}, data)

    @app.get("/api/notebook")
    @_safe
    def notebook(request: Request):
        return handlers.notebook(deps)

    @app.get("/api/notebook/versions/:id")
    @_safe
    def notebook_version(request: Request):
        return handlers.notebook_version(deps, _path_id(request))

    if deps.settings is not None:

        @app.get("/api/settings")
        @_safe
        def get_settings(request: Request):
            return handlers.get_settings(deps)

        @app.put("/api/settings")
        @_safe
        def put_settings(request: Request):
            return handlers.put_settings(deps, request.body)

    if deps.load_model is not None:

        @app.post("/api/model/load")
        @_safe
        def load_model(request: Request):
            return handlers.load_model(deps)

    if deps.dev_fakes:

        @app.post("/api/_debug/upload-size")
        @_safe
        def upload_size(request: Request):
            # Robyn keys request.files by the uploaded file's name, not the form field.
            return handlers.upload_size(request.files, request.form_data)

        @app.get("/api/_debug/worker-alive")
        @_safe
        def worker_alive(request: Request):
            return handlers.worker_alive(deps.worker)

    # Unknown /api paths get a JSON 404 for every method, never the SPA page.
    def api_not_found(request: Request):
        return _json(404, handlers.NOT_FOUND)

    for method in (app.get, app.post, app.put, app.patch, app.delete):
        method("/api")(api_not_found)  # Robyn normalizes "/api/" to "/api"
        method("/api/*rest")(api_not_found)

    def web(path: str) -> Response:
        file = handlers.resolve_web_file(deps.config.web_dir, path)
        if not file.is_file():
            return Response(
                404,
                {"Content-Type": "text/plain; charset=utf-8"},
                f"Web UI not built: {file} is missing. Run `pnpm build` in web/.",
            )
        kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in _TEXT_TYPES:
            kind += "; charset=utf-8"
        return Response(200, {"Content-Type": kind}, file.read_bytes())

    @app.get("/")
    def index(request: Request):
        return web("")

    @app.get("/*path")
    def spa(request: Request):
        return web(request.path_params["path"])
