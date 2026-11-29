"""Builds the Robyn app from its dependencies."""

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from robyn import Robyn
from robyn.argument_parser import Config as RobynConfig

from diction_diary.api import routes
from diction_diary.api.handlers import sweep_uploads
from diction_diary.coach.base import CoachProvider
from diction_diary.config import Config
from diction_diary.health import LoginProbe, SkippedLoginProbe
from diction_diary.models import ModelStatus
from diction_diary.settings import SettingsService
from diction_diary.store.repo import Repo
from diction_diary.topics.today import TodayService
from diction_diary.transcribe.base import Transcriber
from diction_diary.worker.queue import Worker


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
    # The background Worker; the session routes are registered only with one
    # (and with `today`, which validates topic ids).
    worker: Worker | None = None
    transcriber: Transcriber | None = None
    coach: CoachProvider | None = None
    # GET/PUT /api/settings are registered only with one.
    settings: SettingsService | None = None
    # Starts a model load in the background; POST /api/model/load is registered
    # only with one (not under --dev-fakes, whose model is always ready).
    load_model: Callable[[], None] | None = None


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
    worker = deps.worker
    probe = deps.login_probe

    def on_startup() -> None:
        # Robyn keeps one startup handler per event, so everything starts here.
        sweep_uploads(deps.config.data_dir / "audio")  # before any new upload
        if worker is not None:
            worker.start()  # also re-queues sessions left mid-pipeline
        probe.start()

    app.startup_handler(on_startup)
    routes.register(app, deps)
    return app
