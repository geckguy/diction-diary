"""Dependency checks behind /api/health. Pure, given `which` and `run`."""

import json
import shutil
import subprocess
import tempfile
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

FFMPEG_FIX = "Install ffmpeg: `brew install ffmpeg`, then restart Diction Diary."
CLAUDE_INSTALL_FIX = (
    "Install Claude Code (https://docs.claude.com/en/docs/claude-code) "
    "and make sure `claude` is on your PATH."
)
CLAUDE_LOGIN_FIX = "Run `claude` once in a terminal to log in, then re-check."
MODEL_FIX = {
    "missing": "The transcription model is not available yet. It downloads on first start.",
    "downloading": "Wait for the transcription model to finish downloading.",
    "error": "The transcription model failed to load. Check the server log, then restart.",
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


def _transcriber(status: ModelStatus) -> HealthCheck:
    detail = status.state
    if status.state == "downloading" and status.progress is not None:
        detail = f"downloading {round(status.progress * 100)}%"
    ok = status.state in ("ready", "loading")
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
) -> HealthReport:
    checks = [
        _tool("ffmpeg", "ffmpeg", which, FFMPEG_FIX),
        _tool("claude", "claude_installed", which, CLAUDE_INSTALL_FIX),
    ]
    if deep:
        checks.append(_claude_login(checks[1].ok, run))
    checks.append(_transcriber(transcriber_status()))
    checks.append(_data_dir(config))
    return HealthReport(all(c.ok for c in checks), checks)
