"""Dependency checks behind /api/health. Pure, given `which` and `run`.

The `claude -p` login probe can take up to 30 s, and Robyn serialises sync
handlers, so the server never runs it inside a request: `LoginProbe` runs it in
a background thread and the handler reads the cached result.
"""

import json
import logging
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from diction_diary.config import Config
from diction_diary.models import ModelStatus

LOGIN_PROBE = [
    "claude",
    "-p",
    "Reply with the single word OK.",
    "--model",
    "haiku",
    "--output-format",
    "json",
]
LOGIN_TIMEOUT_S = 30
LOGIN_MAX_AGE_S = 60

log = logging.getLogger(__name__)

FFMPEG_FIX = "Install ffmpeg: `brew install ffmpeg`, then restart Diction Diary."
CLAUDE_INSTALL_FIX = (
    "Install Claude Code (https://docs.claude.com/en/docs/claude-code) "
    "and make sure `claude` is on your PATH."
)
CLAUDE_LOGIN_FIX = (
    "Run `claude auth login` in a terminal, then re-check. Opening `claude` on its "
    "own does not log the CLI in."
)
CLAUDE_CHECKING_DETAIL = "checking whether claude is logged in"
CLAUDE_CHECKING_FIX = (
    f"The Claude login check is in progress (it can take up to {LOGIN_TIMEOUT_S} s). "
    "Re-check in a moment."
)
MODEL_FIX = {
    "checking": "Looking for the speech model on this Mac. This takes a moment.",
    "missing": "The speech model is not on this Mac yet. It downloads on first start.",
    "downloading": "Wait for the speech model to finish downloading.",
    "loading": "Loading the speech model into memory. This takes a moment.",
    "error": (
        "The speech model failed to load. Try loading again; the server log has "
        "the full reason."
    ),
}


@dataclass
class HealthCheck:
    name: str
    ok: bool
    detail: str
    fix: str | None


@dataclass
class HealthReport:
    ok: bool
    checks: list[HealthCheck]


def _tool(name: str, check_name: str, which, fix: str) -> HealthCheck:
    path = which(name)
    if path:
        return HealthCheck(check_name, True, path, None)
    return HealthCheck(check_name, False, f"`{name}` not found on PATH", fix)


def _claude_login(installed: bool, run) -> HealthCheck:
    def failed(detail: str) -> HealthCheck:
        return HealthCheck("claude_login", False, detail, CLAUDE_LOGIN_FIX)

    if not installed:
        return failed("claude is not installed")
    try:
        proc = run(LOGIN_PROBE, capture_output=True, text=True, timeout=LOGIN_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return failed(f"claude did not answer within {LOGIN_TIMEOUT_S} s")
    except OSError as e:
        return failed(f"could not run claude: {e}")
    if proc.returncode != 0:
        return failed(f"claude exited with code {proc.returncode}")
    try:
        reply = json.loads(proc.stdout)
    except (TypeError, ValueError):
        reply = None
    if not isinstance(reply, dict) or reply.get("is_error") is True:
        return failed("claude returned an error")
    return HealthCheck("claude_login", True, "logged in", None)


def _spawn_daemon(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="claude-login-probe", daemon=True).start()


class LoginProbe:
    """Runs the login probe in the background and caches its result.

    `start()` begins a probe unless one is already in flight. `result()` never
    blocks: it returns the cached check, or a "checking" one before the first
    probe finishes, and starts one background refresh when the cache is older
    than `max_age_s`.
    """

    def __init__(
        self,
        *,
        which=shutil.which,
        run=subprocess.run,
        clock: Callable[[], float] = time.monotonic,
        max_age_s: float = LOGIN_MAX_AGE_S,
        spawn: Callable[[Callable[[], None]], None] = _spawn_daemon,
    ) -> None:
        self._which = which
        self._run = run
        self._clock = clock
        self._max_age_s = max_age_s
        self._spawn = spawn
        self._lock = threading.Lock()
        self._result: HealthCheck | None = None
        self._at = 0.0
        self._in_flight = False

    def start(self) -> None:
        with self._lock:
            if self._in_flight:
                return
            self._in_flight = True
        try:
            self._spawn(self._probe)
        except Exception:
            with self._lock:
                self._in_flight = False
            raise

    def result(self) -> HealthCheck:
        with self._lock:
            current, at = self._result, self._at
        if current is None:
            self.start()  # a no-op while the startup probe is still running
            return HealthCheck(
                "claude_login", False, CLAUDE_CHECKING_DETAIL, CLAUDE_CHECKING_FIX
            )
        if self._clock() - at > self._max_age_s:
            self.start()
        return current

    def _probe(self) -> None:
        try:
            check = _claude_login(self._which("claude") is not None, self._run)
        except Exception as e:  # never leave the cache stuck on "checking"
            log.exception("claude login probe failed")
            check = HealthCheck(
                "claude_login", False, f"login check failed: {e}", CLAUDE_LOGIN_FIX
            )
        with self._lock:
            self._result, self._at = check, self._clock()
            self._in_flight = False


class SkippedLoginProbe:
    """For --dev-fakes: the fake coach needs no login, so claude is never run."""

    def start(self) -> None:
        return None

    def result(self) -> HealthCheck:
        return HealthCheck("claude_login", True, "not checked (--dev-fakes)", None)


def _transcriber(status: ModelStatus) -> HealthCheck:
    detail = status.state
    if status.state == "downloading" and status.progress is not None:
        detail = f"downloading {round(status.progress * 100)}%"
    elif status.state == "error" and status.error:
        detail = f"error: {status.error}"
    # Recording waits for a loaded model (Decision 2), so "loading" still gates.
    ok = status.state == "ready"
    return HealthCheck(
        "transcriber_model", ok, detail, None if ok else MODEL_FIX[status.state]
    )


def _data_dir(config: Config) -> HealthCheck:
    path = config.data_dir
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError as e:
        return HealthCheck(
            "data_dir",
            False,
            f"{path} is not writable: {e.strerror}",
            f"Make sure the data folder {path} exists and you can write to it, "
            "or set `data_dir` in config.toml.",
        )
    return HealthCheck("data_dir", True, str(path), None)


def check_health(
    config: Config,
    transcriber_status: Callable[[], ModelStatus],
    *,
    which=shutil.which,
    run=subprocess.run,
    deep: bool = False,
    login=None,
) -> HealthReport:
    """With `deep`, `login` (a `LoginProbe`) supplies the cached login check;
    without one the probe runs inline through `run` (unit tests only)."""
    checks = [
        _tool("ffmpeg", "ffmpeg", which, FFMPEG_FIX),
        _tool("claude", "claude_installed", which, CLAUDE_INSTALL_FIX),
    ]
    if deep:
        if login is not None:
            checks.append(login.result())
        else:
            checks.append(_claude_login(checks[1].ok, run))
    checks.append(_transcriber(transcriber_status()))
    checks.append(_data_dir(config))
    return HealthReport(all(c.ok for c in checks), checks)
