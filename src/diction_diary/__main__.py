"""Command line: `diction-diary [serve] [--config PATH] [--dev-fakes]`."""

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

from diction_diary.config import ConfigError, load_config
from diction_diary.models import ModelStatus

DB_NAME = "diction.db"


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="diction-diary")
    p.add_argument("command", nargs="?", default="serve", choices=["serve"])
    p.add_argument("--config", type=Path, help="path to a config.toml")
    p.add_argument(
        "--dev-fakes",
        action="store_true",
        help="use fake transcriber and coach, and expose /api/_debug routes",
    )
    return p


def _fail(message: str) -> None:
    print(f"diction-diary: error: {message}", file=sys.stderr)
    raise SystemExit(1)


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(sys.argv[1:] if argv is None else argv)
    # Robyn parses sys.argv when it is imported and would misread or reject our
    # flags (it even has its own --help), so it only ever sees the program name.
    if argv is None:
        sys.argv = sys.argv[:1]

    from diction_diary.app import AppDeps, build_app
    from diction_diary.store.db import connect, migrate
    from diction_diary.store.repo import Repo

    try:
        config = load_config(args.config)
    except ConfigError as e:
        _fail(str(e))
    try:
        config.data_dir.mkdir(parents=True, exist_ok=True)
        conn = connect(config.data_dir / DB_NAME)
        migrate(conn)
    except (OSError, sqlite3.Error) as e:
        _fail(f"cannot open the database in {config.data_dir}: {e}")

    status = ModelStatus("ready" if args.dev_fakes else "missing")
    deps = AppDeps(
        config=config,
        repo=Repo(conn),
        clock=date.today,
        transcriber_status=lambda: status,
        dev_fakes=args.dev_fakes,
    )
    app = build_app(deps)
    if app.is_port_in_use(config.port):
        _fail(f"port {config.port} is already in use; set `port` in config.toml")
    app.start(host=config.host, port=config.port, _check_port=False)


if __name__ == "__main__":
    main()
