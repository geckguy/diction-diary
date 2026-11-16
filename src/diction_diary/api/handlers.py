"""Request handlers: plain values in, plain values out. No Robyn types here."""

from pathlib import Path

from diction_diary.api.serialize import to_json
from diction_diary.health import check_health

NOT_FOUND = {"error": "not_found"}
SAFE_METHODS = frozenset({"GET", "HEAD"})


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


# Debug handlers, registered only with --dev-fakes.


def upload_size(files: dict[str, bytes], form: dict[str, str]) -> dict:
    return {
        "bytes": sum(len(b) for b in files.values()),
        "topic_id": form.get("topic_id"),
    }


def worker_alive(worker) -> dict:
    return {"alive": worker.is_alive()}
