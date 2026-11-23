import json
import subprocess
import tempfile
from datetime import date
from types import SimpleNamespace

import pytest

from diction_diary.coach.base import CoachError, ReviewRequest
from diction_diary.coach.claude_code import ClaudeCodeProvider, parse_output
from diction_diary.coach.fake import fake_review
from diction_diary.coach.schema import review_json_schema
from diction_diary.models import AnalysisResult
from diction_diary.topics.bank import Topic
from diction_diary.transcribe.fake import fake_transcript

REQ = ReviewRequest(
    session_date=date(2026, 11, 9),
    attempt=1,
    topic=Topic(
        id="t1",
        prompt="Describe a trip you remember.",
        domain="travel",
        format="describe",
        familiarity="known",
        primer=None,
    ),
    transcript=fake_transcript(),
    analysis=AnalysisResult(metrics={"wpm": 150.0}, findings=[]),
    notebook=None,
    digest=None,
    recent=[],
    last_focus=None,
    previous_attempt=None,
)


def _envelope(**fields) -> str:
    return json.dumps({"type": "result", "is_error": False, **fields})


def _proc(stdout: str = "", returncode: int = 0, stderr: str = ""):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


class Runner:
    """A fake subprocess.run: returns (or raises) `outcomes` in order."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        nxt = self.outcomes.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


def ok_runner(review, times: int = 1) -> Runner:
    out = _envelope(structured_output=review.model_dump(mode="json"))
    return Runner(*[_proc(out) for _ in range(times)])


def test_command_shape():
    cmd = ClaudeCodeProvider(model="opus").build_command({"type": "object"})
    assert cmd[:2] == ["claude", "-p"]
    i = cmd.index("--model")
    assert cmd[i : i + 2] == ["--model", "opus"]
    assert cmd[i + 2 : i + 4] == ["--effort", "medium"]
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == {"type": "object"}
    assert "--no-session-persistence" in cmd
    i = cmd.index("--output-format")
    assert tuple(cmd[i : i + 2]) == ("--output-format", "json")
    # isolation: a bare model call, not the user's coding agent
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in cmd
    assert "--disable-slash-commands" in cmd
    system = cmd[cmd.index("--system-prompt") + 1]
    assert system and "\n" not in system
    assert "--bare" not in cmd


def test_command_uses_binary_and_model():
    cmd = ClaudeCodeProvider(model="sonnet", binary="/opt/claude").build_command({})
    assert cmd[0] == "/opt/claude"
    assert cmd[cmd.index("--model") + 1] == "sonnet"


def test_command_passes_custom_effort():
    cmd = ClaudeCodeProvider(effort="max").build_command({})
    assert cmd[cmd.index("--effort") + 1] == "max"


def test_prompt_sent_on_stdin():
    runner = ok_runner(fake_review())
    ClaudeCodeProvider(timeout_s=42, runner=runner).review(REQ)
    cmd, kw = runner.calls[0]
    assert "expect false positives" in kw["input"]
    assert kw["text"] is True and kw["capture_output"] is True
    assert kw["timeout"] == 42
    assert kw["cwd"] == tempfile.gettempdir()
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == review_json_schema()


def test_success():
    p = ClaudeCodeProvider(runner=ok_runner(fake_review()))
    assert p.name == "claude_code" and p.model == "opus"
    assert p.review(REQ).gist == fake_review().gist


def test_timeout_then_success():
    good = ok_runner(fake_review()).outcomes[0]
    runner = Runner(subprocess.TimeoutExpired(["claude"], 180), good)
    assert ClaudeCodeProvider(runner=runner).review(REQ).gist == fake_review().gist
    assert len(runner.calls) == 2


def test_timeout_twice_raises():
    runner = Runner(*[subprocess.TimeoutExpired(["claude"], 180) for _ in range(2)])
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert e.value.kind == "timeout"
    assert len(runner.calls) == 2


def test_invalid_twice_raises():
    runner = Runner(_proc('{"result": "not json"}'), _proc('{"result": "not json"}'))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert e.value.kind == "invalid"
    assert len(runner.calls) == 2


def test_nonzero_exit_kind():
    runner = Runner(_proc("", 1, "boom"), _proc("", 1, "boom"))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert e.value.kind == "exit"
    assert len(runner.calls) == 2


def test_nonzero_exit_with_empty_stderr_shows_stdout_tail():
    out = "x" * 600 + "STDOUT-END"
    runner = Runner(_proc(out, 2, ""), _proc(out, 2, ""))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    msg = str(e.value)
    assert e.value.kind == "exit" and "exit code 2" in msg
    assert "stdout" in msg and msg.endswith("STDOUT-END")
    assert "x" * 491 not in msg  # at most 500 characters of stdout


def test_nonzero_exit_prefers_stderr_over_stdout():
    runner = Runner(_proc("OUT", 1, "ERR"), _proc("OUT", 1, "ERR"))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert str(e.value).endswith("ERR") and "OUT" not in str(e.value)


def test_nonzero_exit_with_no_output_at_all():
    runner = Runner(_proc("", 1, ""), _proc("", 1, ""))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert "no output" in str(e.value)


def test_missing_binary_is_exit():
    runner = Runner(FileNotFoundError("claude"), FileNotFoundError("claude"))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert e.value.kind == "exit"


def test_is_error_carries_reason():
    # the logged-out shape: exit code 1, is_error true, the reason in `result`
    out = '{"is_error": true, "result": "OAuth session expired"}'
    runner = Runner(_proc(out, 1), _proc(out, 1))
    with pytest.raises(CoachError) as e:
        ClaudeCodeProvider(runner=runner).review(REQ)
    assert e.value.kind == "exit"
    assert "OAuth session expired" in str(e.value)


def test_is_error_with_zero_exit_is_exit():
    with pytest.raises(CoachError) as e:
        parse_output('{"is_error": true, "result": "OAuth session expired"}')
    assert e.value.kind == "exit" and "OAuth session expired" in str(e.value)


def test_parse_structured_output_field():
    out = _envelope(structured_output=fake_review().model_dump(mode="json"))
    assert parse_output(out) == fake_review()


def test_parse_result_as_json_string():
    out = _envelope(result=fake_review().model_dump_json())
    assert parse_output(out) == fake_review()


def test_parse_result_as_object():
    out = _envelope(result=fake_review().model_dump(mode="json"))
    assert parse_output(out) == fake_review()


def test_parse_prefers_structured_output_over_text_result():
    out = _envelope(
        result="Here is the review.",
        structured_output=fake_review().model_dump(mode="json"),
    )
    assert parse_output(out) == fake_review()


@pytest.mark.parametrize(
    "stdout",
    [
        "",
        "not json at all",
        "[1, 2]",
        _envelope(),
        _envelope(result=json.dumps({"gist": "missing everything else"})),
        _envelope(structured_output={**fake_review().model_dump(), "issues": []}),
    ],
)
def test_parse_invalid(stdout):
    with pytest.raises(CoachError) as e:
        parse_output(stdout)
    assert e.value.kind == "invalid"
