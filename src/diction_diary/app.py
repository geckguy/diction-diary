"""Builds the Robyn app from its dependencies."""

import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from robyn import Robyn
from robyn.argument_parser import Config as RobynConfig

from diction_diary.api import routes
from diction_diary.config import Config
from diction_diary.health import LoginProbe, SkippedLoginProbe
from diction_diary.models import ModelStatus
from diction_diary.store.repo import Repo
from diction_diary.topics.today import TodayService


@dataclass
class AppDeps:
    config: Config
    repo: Repo
    clock: Callable[[], date]
    transcriber_status: Callable[[], ModelStatus] = field(
        default=lambda: ModelStatus("missing")
    )
    dev_fakes: bool = False
    today: TodayService | None = None
    login_probe: LoginProbe | SkippedLoginProbe | None = None


class PlaceholderWorker:
    """Placeholder background thread; Task 15 replaces it with the real Worker.

    It only proves that a thread started from Robyn's startup handler stays alive.
    """

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._stop.wait, name="placeholder-worker", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def is_alive(self) -> bool:
        return self._thread.is_alive()


def _robyn_config() -> RobynConfig:
    """Robyn's own config: one process, one worker, no /docs, ignoring our argv."""
    argv, sys.argv = sys.argv, sys.argv[:1]
    try:
        c = RobynConfig()
    finally:
        sys.argv = argv
    c.processes = 1
    c.workers = 1
    c.disable_openapi = True
    c.log_level = "WARNING"
    return c


def build_app(deps: AppDeps) -> Robyn:
    app = Robyn(__file__, config=_robyn_config())
    if deps.login_probe is None:
        deps.login_probe = SkippedLoginProbe() if deps.dev_fakes else LoginProbe()
    worker = PlaceholderWorker()
    probe = deps.login_probe

    def on_startup() -> None:
        # Robyn keeps one startup handler per event, so everything starts here.
        worker.start()
        probe.start()

    app.startup_handler(on_startup)
    routes.register(app, deps, worker)
    return app
