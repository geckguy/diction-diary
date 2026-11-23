"""The coach via Claude Code: one isolated `claude -p` call per review.

The prompt goes in on stdin; the reply is the CLI's JSON envelope, with the
review validated against ReviewResponse. One automatic retry on any failure.

Isolation (all confirmed present in `claude --help`, 2.1.319). The coach must
be a bare model call, not a copy of the user's coding agent:
- `--tools ""`               no tools
- `--setting-sources ""`     no user/project/local settings: no hooks, plugins
- `--strict-mcp-config`      no MCP servers (none are passed via --mcp-config)
- `--disable-slash-commands` no skills or commands
- `--system-prompt <line>`   replaces the coding-agent system prompt
- `--effort <level>`         sets the reasoning effort (default medium, from config)
- cwd is the system temp dir, so no project CLAUDE.md is picked up
`--bare` is never used: it ignores the OAuth login and needs an API key.

CLI contract (verified 2026-11-23, claude 2.1.319, OAuth login, model opus):
- The review arrives as a dict in the envelope's `structured_output` field.
  `result` also carries the same JSON as a string. parse_output reads
  `structured_output` first and keeps the `result` fallback.
- The full review_json_schema() is accepted as --json-schema, including
  $defs/$ref, minItems/maxItems and minimum/maximum.
- All five isolation flags work with the normal OAuth login. One review of the
  same request:
  - with isolation: about 12k input tokens (mostly cache), $0.145, 41 s;
  - without isolation: about 41k input tokens, $0.394, 33 s.
  The reply was valid both ways, so keep every flag.
- Logged-out shape: exit code 1; stdout JSON with `is_error: true` and
  `result: "Failed to authenticate: OAuth session expired and could not be
  refreshed"`. This maps to CoachError(kind="exit") with the reason in the
  message. `claude auth status` shows `loggedIn: false`, and `claude auth login`
  is the fix.
"""

import json
import subprocess
import tempfile
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from diction_diary.coach.base import CoachError, ReviewRequest
from diction_diary.coach.prompt import render_prompt
from diction_diary.coach.schema import ReviewResponse, review_json_schema

SYSTEM_PROMPT = (
    "You are a speaking coach. Reply only with the JSON review the user's "
    "message asks for."
)

_STDERR_TAIL = 500


def _output_tail(stderr: str | None, stdout: str | None) -> str:
    """The end of stderr; when that is empty, the end of stdout instead, so a
    failure that only printed to stdout can still be diagnosed."""
    err = (stderr or "").strip()
    if err:
        return err[-_STDERR_TAIL:]
    out = (stdout or "").strip()
    if out:
        return f"no stderr; stdout: {out[-_STDERR_TAIL:]}"
    return "no output"


def _envelope(stdout: str) -> dict | None:
    try:
        env = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return None
    return env if isinstance(env, dict) else None


def _error_reason(env: dict) -> str:
    reason = env.get("result")
    return str(reason) if reason else "claude reported is_error"


def parse_output(stdout: str) -> ReviewResponse:
    """The review inside a `claude -p --output-format json` envelope.

    Raises CoachError(kind="exit") if the envelope says is_error, and
    CoachError(kind="invalid") for anything that is not a valid review.
    """
    env = _envelope(stdout)
    if env is None:
        raise CoachError("invalid", "stdout is not a JSON object")
    if env.get("is_error"):
        raise CoachError("exit", _error_reason(env))
    payload: Any = env.get("structured_output")
    if payload is None:
        payload = env.get("result")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as e:
            raise CoachError("invalid", f"result is not JSON: {e}") from e
    if not isinstance(payload, dict):
        raise CoachError("invalid", "no structured review in the reply")
    try:
        return ReviewResponse.model_validate(payload)
    except ValidationError as e:
        raise CoachError("invalid", str(e)) from e


class ClaudeCodeProvider:
    name = "claude_code"

    def __init__(
        self,
        model: str = "opus",
        effort: str = "medium",
        timeout_s: int = 180,
        binary: str = "claude",
        runner: Callable[..., Any] = subprocess.run,
    ) -> None:
        self.model = model
        self.effort = effort
        self.timeout_s = timeout_s
        self.binary = binary
        self._runner = runner

    def build_command(self, schema: dict) -> list[str]:
        return [
            self.binary,
            "-p",
            "--model",
            self.model,
            "--effort",
            self.effort,
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema),
            "--no-session-persistence",
            "--tools",
            "",
            "--setting-sources",
            "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--system-prompt",
            SYSTEM_PROMPT,
        ]

    def _run_once(self, cmd: list[str], prompt: str) -> ReviewResponse:
        try:
            proc = self._runner(
                cmd,
                input=prompt,
                text=True,
                capture_output=True,
                timeout=self.timeout_s,
                cwd=tempfile.gettempdir(),
            )
        except subprocess.TimeoutExpired as e:
            raise CoachError("timeout", f"no reply in {self.timeout_s}s") from e
        except OSError as e:  # e.g. the binary is not installed
            raise CoachError("exit", f"could not run {self.binary}: {e}") from e
        if proc.returncode != 0:
            env = _envelope(proc.stdout)
            if env is not None and env.get("is_error"):
                reason = _error_reason(env)
            else:
                reason = _output_tail(proc.stderr, proc.stdout)
            raise CoachError("exit", f"exit code {proc.returncode}: {reason}")
        return parse_output(proc.stdout)

    def review(self, req: ReviewRequest) -> ReviewResponse:
        cmd = self.build_command(review_json_schema())
        prompt = render_prompt(req)
        try:
            return self._run_once(cmd, prompt)
        except CoachError:
            return self._run_once(cmd, prompt)
