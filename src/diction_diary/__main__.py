"""Command line: `diction-diary [serve] [--config PATH] [--dev-fakes]`."""

import argparse
import sqlite3
import sys
import threading
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from diction_diary.config import ConfigError, load_config

DB_NAME = "diction.db"
DEFAULT_CONFIG = Path("config.toml")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="diction-diary")
    p.add_argument("command", nargs="?", default="serve", choices=["serve"])
    p.add_argument(
        "--config",
        type=Path,
        help="path to a config.toml (default: ./config.toml if it exists)",
    )
    p.add_argument(
        "--dev-fakes",
        action="store_true",
        help="use fake transcriber and coach, and expose /api/_debug routes",
    )
    return p


def config_path(arg: Path | None) -> Path | None:
    """`--config` if given, else ./config.toml if it exists, else None (defaults)."""
    if arg is not None:
        return arg
    return DEFAULT_CONFIG if DEFAULT_CONFIG.is_file() else None


def local_today(now: Callable[[], datetime] | None = None) -> date:
    """Today's local date: the date of the local wall clock, never the UTC date.

    `now` returns a timezone-aware datetime (tests pass one in a chosen zone).
    """
    current = now() if now is not None else datetime.now().astimezone()
    return current.date()


def _fail(message: str) -> None:
    print(f"diction-diary: error: {message}", file=sys.stderr)
    raise SystemExit(1)


def _load_in_background(transcriber) -> None:
    """Load the model off the main thread so the server answers at once.

    Progress and failures show in /api/health; the reason is logged.
    """

    def run() -> None:
        from diction_diary.transcribe import TranscriberError

        try:
            transcriber.ensure_model()
        except TranscriberError:
            pass  # already logged, and the status is "error"

    threading.Thread(target=run, name="model-loader", daemon=True).start()


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(sys.argv[1:] if argv is None else argv)
    # Robyn parses sys.argv when it is imported and would misread or reject our
    # flags (it even has its own --help), so it only ever sees the program name.
    if argv is None:
        sys.argv = sys.argv[:1]

    from diction_diary.app import AppDeps, build_app
    from diction_diary.store.db import connect, migrate
    from diction_diary.store.repo import Repo
    from diction_diary.topics.bank import load_bank
    from diction_diary.topics.today import TodayService
    from diction_diary.transcribe import FakeTranscriber, make_transcriber

    try:
        config = load_config(config_path(args.config))
    except ConfigError as e:
        _fail(str(e))
    try:
        config.data_dir.mkdir(parents=True, exist_ok=True)
        conn = connect(config.data_dir / DB_NAME)
        migrate(conn)
    except (OSError, sqlite3.Error) as e:
        _fail(f"cannot open the database in {config.data_dir}: {e}")

    if args.dev_fakes:
        transcriber = FakeTranscriber()
    else:
        try:
            transcriber = make_transcriber(config)
        except ConfigError as e:
            _fail(str(e))
    repo = Repo(conn)

    deps = AppDeps(
        config=config,
        repo=repo,
        clock=local_today,
        transcriber_status=transcriber.status,
        dev_fakes=args.dev_fakes,
        today=TodayService(repo, load_bank(), local_today),
    )
    app = build_app(deps)
    if app.is_port_in_use(config.port):
        _fail(f"port {config.port} is already in use; set `port` in config.toml")
    _load_in_background(transcriber)
    app.start(host=config.host, port=config.port, _check_port=False)


if __name__ == "__main__":
    main()
