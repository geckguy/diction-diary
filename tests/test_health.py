import json
import subprocess
import threading
from subprocess import CompletedProcess

from diction_diary.config import Config
from diction_diary.health import HealthCheck, LoginProbe, check_health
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
    assert not login.ok and "`claude auth login`" in login.fix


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
        assert not login.ok and "`claude auth login`" in login.fix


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

    assert check(ModelStatus("ready")).ok
    assert not check(ModelStatus("loading")).ok and check(ModelStatus("loading")).fix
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


# -- the cached login probe ----------------------------------------------------

OK_REPLY = json.dumps({"result": "OK"})


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def gated_run(gate, calls):
    def run(cmd, **k):
        calls.append(cmd)
        assert gate.wait(5)
        return CompletedProcess(cmd, 0, stdout=OK_REPLY, stderr="")

    return run


def sync_spawn(threads):
    def spawn(fn):
        t = threading.Thread(target=fn, daemon=True)
        threads.append(t)
        t.start()

    return spawn


def test_login_probe_reports_checking_until_the_first_probe_finishes():
    gate, calls, threads = threading.Event(), [], []
    probe = LoginProbe(
        which=all_found, run=gated_run(gate, calls), spawn=sync_spawn(threads)
    )
    probe.start()
    first = probe.result()  # returns at once, the probe is still running
    assert first.name == "claude_login" and not first.ok
    assert "checking" in first.detail and "in progress" in first.fix
    gate.set()
    threads[0].join(5)
    done = probe.result()
    assert done.ok and done.detail == "logged in"
    assert len(calls) == 1 and calls[0][:2] == ["claude", "-p"]


def test_login_probe_refreshes_once_when_stale_and_returns_cached_value():
    gate, calls, threads = threading.Event(), [], []
    clock = Clock()
    probe = LoginProbe(
        which=all_found,
        run=gated_run(gate, calls),
        clock=clock,
        spawn=sync_spawn(threads),
    )
    gate.set()
    probe.start()
    threads[0].join(5)
    clock.now = 59
    assert probe.result().ok and len(threads) == 1  # fresh: no refresh
    gate.clear()
    clock.now = 61
    assert probe.result().ok  # stale: cached value returned immediately
    assert probe.result().ok  # a second stale read starts no second probe
    assert len(threads) == 2
    gate.set()
    threads[1].join(5)
    assert len(calls) == 2


def test_login_probe_without_claude_never_runs_the_probe():
    threads = []
    probe = LoginProbe(
        which=lambda n: None, run=must_not_run, spawn=sync_spawn(threads)
    )
    probe.start()
    threads[0].join(5)
    r = probe.result()
    assert not r.ok and r.detail == "claude is not installed"


def test_login_probe_survives_an_unexpected_error():
    def boom(cmd, **k):
        raise RuntimeError("unexpected")

    threads = []
    probe = LoginProbe(which=all_found, run=boom, spawn=sync_spawn(threads))
    probe.start()
    threads[0].join(5)
    r = probe.result()
    assert not r.ok and r.fix
    probe.start()  # the in-flight flag was cleared
    assert len(threads) == 2


def test_check_health_deep_uses_the_cache_and_never_runs_inline(tmp_path):
    class Cached:
        def result(self):
            return HealthCheck("claude_login", True, "logged in", None)

    r = check_health(
        cfg(tmp_path),
        lambda: READY,
        which=all_found,
        run=must_not_run,
        deep=True,
        login=Cached(),
    )
    assert [c.name for c in r.checks] == [
        "ffmpeg",
        "claude_installed",
        "claude_login",
        "transcriber_model",
        "data_dir",
    ]
    assert r.ok


def test_transcriber_checking_and_error_reason(tmp_path):
    def check(status):
        r = check_health(cfg(tmp_path), lambda: status, which=all_found)
        return by_name(r, "transcriber_model")

    c = check(ModelStatus("checking"))
    assert not c.ok and c.detail == "checking" and "downloads" not in c.fix
    e = check(ModelStatus("error", error="RuntimeError: MPS out of memory"))
    assert not e.ok and "MPS out of memory" in e.detail and e.fix
    assert check(ModelStatus("error")).detail == "error"


def test_model_error_fix_points_to_try_loading_again(tmp_path):
    r = check_health(cfg(tmp_path), lambda: ModelStatus("error"), which=all_found)
    fix = by_name(r, "transcriber_model").fix
    assert "server log" in fix and "Try loading again" in fix
    assert "restart" not in fix
