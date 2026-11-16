"""Adapts Robyn requests and responses to the plain handlers in handlers.py."""

import json
import mimetypes

from robyn import Request, Response, Robyn

from diction_diary.api import handlers


def _json(status: int, body) -> Response:
    return Response(status, {"Content-Type": "application/json"}, json.dumps(body))


def register(app: Robyn, deps, worker) -> None:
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
    def health(request: Request):
        return handlers.health(deps, deep=request.query_params.get("deep", None) == "1")

    if deps.today is not None:

        @app.get("/api/today")
        def today(request: Request):
            return handlers.today(deps)

        @app.post("/api/today/skip")
        def skip_today(request: Request):
            return handlers.skip_today(deps)

    if deps.dev_fakes:

        @app.post("/api/_debug/upload-size")
        def upload_size(request: Request):
            # Robyn keys request.files by the uploaded file's name, not the form field.
            return handlers.upload_size(request.files, request.form_data)

        @app.get("/api/_debug/worker-alive")
        def worker_alive(request: Request):
            return handlers.worker_alive(worker)

    @app.get("/api/*rest")
    def api_not_found_get(request: Request):
        return _json(404, handlers.NOT_FOUND)

    @app.post("/api/*rest")
    def api_not_found_post(request: Request):
        return _json(404, handlers.NOT_FOUND)

    def web(path: str) -> Response:
        file = handlers.resolve_web_file(deps.config.web_dir, path)
        if not file.is_file():
            return Response(
                404,
                {"Content-Type": "text/plain"},
                f"Web UI not built: {file} is missing. Run `npm run build` in web/.",
            )
        kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        return Response(200, {"Content-Type": kind}, file.read_bytes())

    @app.get("/")
    def index(request: Request):
        return web("")

    @app.get("/*path")
    def spa(request: Request):
        return web(request.path_params["path"])
