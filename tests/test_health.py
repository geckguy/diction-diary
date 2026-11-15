import json
import subprocess
from subprocess import CompletedProcess

from diction_diary.config import Config
from diction_diary.health import check_health
from diction_diary.models import ModelStatus

READY = ModelStatus("ready")


def cfg(tmp_path):
    return Config(data_dir=tmp_path / "data")


def all_found(name):
    return f"/bin/{name}"


def by_name(report, name):
    return next(c for c in report.checks if c.name == name)


def must_not_run(*a, **k):
    raise AssertionError("the deep probe must not run")


def test_missing_ffmpeg_gives_fix(tmp_path):
    r = check_health(
        cfg(tmp_path),
        lambda: READY,
        which=lambda n: None if n == "ffmpeg" else f"/bin/{n}",
        run=must_not_run,
    )
    ff = by_name(r, "ffmpeg")
    assert not ff.ok and "brew install ffmpeg" in ff.fix and r.ok is False


def test_all_ok_when_everything_present(tmp_path):
    r = check_health(cfg(tmp_path), lambda: READY, which=all_found, run=must_not_run)
    assert r.ok is True
    assert [c.name for c in r.checks] == [
        "ffmpeg",
        "claude_installed",
        "transcriber_model",
        "data_dir",
    ]
    assert all(c.fix is None for c in r.checks)


def test_claude_login_only_checked_when_deep(tmp_path):
    r = check_health(cfg(tmp_path), lambda: READY, which=all_found, run=must_not_run)
    assert "claude_login" not in [c.name for c in r.checks]


def test_claude_login_failure_fix_text(tmp_path):
    def run(*a, **k):
        return CompletedProcess(a, 1, stdout='{"is_error": true}', stderr="")

    r = check_health(cfg(tmp_path), lambda: READY, which=all_found, run=run, deep=True)
    login = by_name(r, "claude_login")
    assert not login.ok and "Run `claude` once in a terminal to log in" in login.fix


def test_claude_login_probe_command_and_success(tmp_path):
    calls = []

    def run(cmd, **k):
        calls.append((cmd, k))
        return CompletedProcess(cmd, 0, stdout=json.dumps({"result": "OK"}), stderr="")

    r = check_health(cfg(tmp_path), lambda: READY, which=all_found, run=run, deep=True)
    assert by_name(r, "claude_login").ok and r.ok
    [(cmd, kwargs)] = calls
    assert cmd == [
        "claude",
        "-p",
        "Reply with the single word OK.",
        "--model",
        "haiku",
        "--output-format",
        "json",
    ]
    assert kwargs["timeout"] == 30


def test_claude_login_is_error_with_zero_exit_is_not_ok(tmp_path):
    def run(cmd, **k):
        return CompletedProcess(cmd, 0, stdout='{"is_error": true}', stderr="")

    r = check_health(cfg(tmp_path), lambda: READY, which=all_found, run=run, deep=True)
    assert not by_name(r, "claude_login").ok


def test_claude_login_probe_errors_never_raise(tmp_path):
    def timeout(cmd, **k):
        raise subprocess.TimeoutExpired(cmd, 30)

    def oserror(cmd, **k):
        raise OSError("boom")

    def garbage(cmd, **k):
        return CompletedProcess(cmd, 0, stdout="not json", stderr="")

    for run in (timeout, oserror, garbage):
        r = check_health(
            cfg(tmp_path), lambda: READY, which=all_found, run=run, deep=True
        )
        login = by_name(r, "claude_login")
        assert not login.ok and "Run `claude` once" in login.fix


def test_claude_not_installed_skips_probe(tmp_path):
    r = check_health(
        cfg(tmp_path),
        lambda: READY,
        which=lambda n: None if n == "claude" else f"/bin/{n}",
        run=must_not_run,
        deep=True,
    )
    assert not by_name(r, "claude_installed").ok
    assert by_name(r, "claude_installed").fix
    assert not by_name(r, "claude_login").ok


def test_transcriber_model_states(tmp_path):
    def check(status):
        r = check_health(cfg(tmp_path), lambda: status, which=all_found)
        return by_name(r, "transcriber_model")

    assert check(ModelStatus("loading")).ok and check(ModelStatus("ready")).ok
    dl = check(ModelStatus("downloading", 0.42))
    assert not dl.ok and "42%" in dl.detail
    assert not check(ModelStatus("missing")).ok
    assert not check(ModelStatus("error")).ok
    assert check(ModelStatus("missing")).fix


def test_data_dir_created_when_missing(tmp_path):
    c = cfg(tmp_path)
    r = check_health(c, lambda: READY, which=all_found)
    assert by_name(r, "data_dir").ok and c.data_dir.is_dir()


def test_data_dir_not_writable(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    c = Config(data_dir=blocker / "data")
    r = check_health(c, lambda: READY, which=all_found)
    d = by_name(r, "data_dir")
    assert not d.ok and d.fix and r.ok is False
