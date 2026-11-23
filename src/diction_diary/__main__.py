"""Command line.

    diction-diary [serve] [--config PATH] [--dev-fakes]
    diction-diary process AUDIO [--topic ID] [--config PATH] [--dev-fakes]
    diction-diary seed --config PATH [--days N]

`process` runs one recording through the pipeline synchronously and prints the
review and the seconds spent in each stage. `seed` fills an empty database in
the data_dir of the required --config with made-up history (for working on the
screens). It refuses the default ./data and any database that has sessions.
"""

import argparse
import shutil
import sqlite3
import sys
import threading
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from diction_diary.config import ConfigError, load_config

DB_NAME = "diction.db"
DEFAULT_CONFIG = Path("config.toml")
DEFAULT_DATA_DIR = Path("data")  # config.Config.data_dir


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="diction-diary")
    p.add_argument(
        "command", nargs="?", default="serve", choices=["serve", "process", "seed"]
    )
    p.add_argument("audio", nargs="?", type=Path, help="process: the recording")
    p.add_argument("--topic", help="process: a topic id (default: today's topic)")
    p.add_argument(
        "--days",
        type=_positive_int,
        help="seed: days of history to write (default: 42)",
    )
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


def _positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {raw!r}") from None
    if not 1 <= value <= 3650:
        raise argparse.ArgumentTypeError("must be between 1 and 3650")
    return value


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


def make_coach(config, dev_fakes: bool):
    """The fake coach under --dev-fakes, else the provider config.toml names."""
    if dev_fakes:
        from diction_diary.coach.fake import FakeCoachProvider

        return FakeCoachProvider()
    if config.provider != "claude_code":
        raise ConfigError(
            f"unknown provider {config.provider!r}; expected one of: claude_code"
        )
    from diction_diary.coach.claude_code import ClaudeCodeProvider

    return ClaudeCodeProvider(
        model=config.model,
        effort=config.effort,
        timeout_s=config.coach_timeout_seconds,
    )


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
    if args.command == "process":
        if args.audio is None:
            _fail("process needs an audio file: diction-diary process AUDIO")
        if not args.audio.is_file():
            _fail(f"audio file not found: {args.audio}")
    elif args.audio is not None or args.topic is not None:
        _fail("AUDIO and --topic are only for `process`")
    if args.days is not None and args.command != "seed":
        _fail("--days is only for `seed`")

    from diction_diary.app import AppDeps, build_app
    from diction_diary.settings import SettingsService
    from diction_diary.store.db import connect, migrate
    from diction_diary.store.repo import Repo
    from diction_diary.topics.bank import load_bank
    from diction_diary.topics.today import TodayService
    from diction_diary.transcribe import FakeTranscriber, make_transcriber
    from diction_diary.worker.pipeline import Pipeline
    from diction_diary.worker.queue import Worker

    if args.command == "seed" and args.config is None:
        # Never fall back to ./config.toml: its data_dir is the real diary.
        _fail("seed needs --config PATH naming a scratch data_dir")
    try:
        config = load_config(config_path(args.config))
    except ConfigError as e:
        _fail(str(e))
    if args.command == "seed":
        _seed(config, args.days or 42)
        return
    try:
        transcriber = FakeTranscriber() if args.dev_fakes else make_transcriber(config)
        coach = make_coach(config, args.dev_fakes)
    except ConfigError as e:
        _fail(str(e))
    bank = load_bank()
    if args.command == "process":
        # Before any side effect: a failed load must not leave a `recorded`
        # session (or a topic_log row) behind for the next `serve` to pick up.
        _load_for_process(args, transcriber, bank)

    try:
        config.data_dir.mkdir(parents=True, exist_ok=True)
        conn = connect(config.data_dir / DB_NAME)
        migrate(conn)
    except (OSError, sqlite3.Error) as e:
        _fail(f"cannot open the database in {config.data_dir}: {e}")
    repo = Repo(conn)
    # Stored settings override config.toml; the coach gets them before any review.
    settings = SettingsService(repo, config)
    settings.apply_to(coach)
    today = TodayService(repo, bank, local_today)
    pipeline = Pipeline(
        repo, transcriber, coach, {t.id: t for t in bank}, config, local_today
    )

    if args.command == "process":
        _process(args, pipeline, today)
        return

    deps = AppDeps(
        config=config,
        repo=repo,
        clock=local_today,
        transcriber_status=transcriber.status,
        dev_fakes=args.dev_fakes,
        today=today,
        worker=Worker(pipeline),
        transcriber=transcriber,
        coach=coach,
        settings=settings,
        load_model=None if args.dev_fakes else lambda: _load_in_background(transcriber),
    )
    app = build_app(deps)
    if app.is_port_in_use(config.port):
        _fail(f"port {config.port} is already in use; set `port` in config.toml")
    _load_in_background(transcriber)
    app.start(host=config.host, port=config.port, _check_port=False)


def _seed(config, days: int) -> None:
    """Seed the configured data_dir, and only that; refuse if it has sessions."""
    from diction_diary.devtools.seed import SeedRefused, seed_history
    from diction_diary.memory.notebook import write_notebook_file
    from diction_diary.store.db import connect, migrate
    from diction_diary.store.repo import Repo
    from diction_diary.topics.bank import load_bank

    data_dir = config.data_dir.resolve()
    if config.data_dir == DEFAULT_DATA_DIR or data_dir == DEFAULT_DATA_DIR.resolve():
        # Checked before anything is created, connected or migrated.
        _fail(
            f"refusing to seed {data_dir}: it is the default data_dir, where the "
            "real diary lives; point --config at a scratch data_dir"
        )
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        conn = connect(data_dir / DB_NAME)
        migrate(conn)
    except (OSError, sqlite3.Error) as e:
        _fail(f"cannot open the database in {data_dir}: {e}")
    repo = Repo(conn)
    try:
        n = seed_history(repo, load_bank(), local_today(), days=days)
    except SeedRefused:
        _fail(
            f"the database in {data_dir} already has sessions; "
            "seed only an empty data_dir (set data_dir with --config)"
        )
    notebook = repo.latest_notebook()
    if notebook is not None:
        write_notebook_file(data_dir, notebook)
    conn.close()
    print(f"Seeded {n} sessions over {days} days into {data_dir}")


def _load_for_process(args, transcriber, bank) -> None:
    """Check --topic and load the model, before `process` touches the data dir."""
    from diction_diary.transcribe import TranscriberError

    if args.topic is not None and args.topic not in {t.id for t in bank}:
        _fail(f"unknown topic {args.topic!r}")
    print(f"Loading the transcription model ({transcriber.name})...")
    try:
        transcriber.ensure_model()  # transcribe() raises without a load
    except TranscriberError as e:
        _fail(str(e))


def _process(args, pipeline, today) -> None:
    """Store the recording as a new session, run it, print the review.

    The model is already loaded (_load_for_process).
    """
    repo = pipeline.repo
    topic_id = args.topic if args.topic is not None else today.get_today().topic.id
    d = local_today()
    ext = args.audio.suffix.lower().lstrip(".") or "audio"
    audio_dir = pipeline.config.data_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    with repo.transaction():
        sid = repo.create_session(d, topic_id, 1, None, "")
        dst = audio_dir / f"{d.isoformat()}_s{sid:04d}.{ext}"
        shutil.copyfile(args.audio, dst)
        repo.set_session_meta(sid, audio_path=str(dst))

    pipeline.process(sid)
    _print_result(repo, sid, topic_id, pipeline.timings)


def _print_result(repo, sid: int, topic_id: str, timings: dict[str, float]) -> None:
    import json

    s = repo.get_session(sid)
    status = s.status.value + (f" ({s.error})" if s.error else "")
    print(f"Session {sid} ({s.date.isoformat()}, topic {topic_id}): {status}")
    raw = repo.get_review_json(sid)
    if raw is not None:
        r = json.loads(raw)
        print(f"\nGist: {r['gist']}\n\nIssues:")
        for n, i in enumerate(r["issues"], 1):
            print(f'  {n}. {i["title"]}\n     "{i["quote"]}"')
            print(f"     Why: {i['why']}\n     Better: {i['better_version']}")
        f = r["focus_next"]
        print(f"\nFocus next: {f['title']}: {f['instruction']}")
        print("Rubric: " + ", ".join(f"{k} {v}" for k, v in r["rubric"].items()))
    stages = ", ".join(
        f"{name} {timings[f'{name}_s']:.2f} s"
        for name in ("convert", "transcribe", "analyse", "coach")
        if f"{name}_s" in timings
    )
    print(f"\nStages: {stages or 'none ran'}")
    if s.status.value != "done":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
