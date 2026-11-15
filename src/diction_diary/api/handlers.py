"""Request handlers: plain values in, plain values out. No Robyn types here."""

from pathlib import Path

from diction_diary.api.serialize import to_json
from diction_diary.health import check_health

NOT_FOUND = {"error": "not_found"}


def health(deps, deep: bool) -> dict:
    return to_json(check_health(deps.config, deps.transcriber_status, deep=deep))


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
