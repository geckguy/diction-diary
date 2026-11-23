from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from diction_diary.__main__ import main
from diction_diary.api.handlers import resolve_web_file, upload_size
from diction_diary.api.serialize import to_json
from diction_diary.app import AppDeps, build_app
from diction_diary.config import Config
from diction_diary.models import ModelStatus, SessionStatus


@dataclass
class Thing:
    when: date
    status: SessionStatus
    where: Path
    tags: list[str]


def test_to_json_converts_nested_values():
    t = Thing(date(2026, 11, 9), SessionStatus.DONE, Path("data/a.webm"), ["x"])
    assert to_json({"thing": t, "at": datetime(2026, 11, 9, 8, 30)}) == {
        "thing": {
            "when": "2026-11-09",
            "status": "done",
            "where": "data/a.webm",
            "tags": ["x"],
        },
        "at": "2026-11-09T08:30:00",
    }


def test_resolve_web_file(tmp_path):
    (tmp_path / "index.html").write_text("DD-INDEX")
    (tmp_path / "_app").mkdir()
    (tmp_path / "_app" / "a.js").write_text("js")
    (tmp_path.parent / "secret.txt").write_text("no")
    assert resolve_web_file(tmp_path, "") == tmp_path / "index.html"
    assert resolve_web_file(tmp_path, "stats") == tmp_path / "index.html"
    assert resolve_web_file(tmp_path, "_app/a.js") == (tmp_path / "_app/a.js").resolve()
    assert resolve_web_file(tmp_path, "_app") == tmp_path / "index.html"
    assert resolve_web_file(tmp_path, "../secret.txt") == tmp_path / "index.html"


def test_upload_size_sums_file_bytes():
    assert upload_size({"a.webm": b"x" * 5}, {"topic_id": "t0001"}) == {
        "bytes": 5,
        "topic_id": "t0001",
    }


def _deps(tmp_path, repo, dev_fakes=False, today=None):
    return AppDeps(
        config=Config(data_dir=tmp_path, web_dir=tmp_path),
        repo=repo,
        clock=date.today,
        transcriber_status=lambda: ModelStatus("missing"),
        dev_fakes=dev_fakes,
        today=today,
    )


def _endpoints(dev_fakes, tmp_path, repo):
    deps = _deps(tmp_path, repo, dev_fakes)
    return {r.route for r in build_app(deps).router.get_routes()}


def test_debug_routes_only_with_dev_fakes(tmp_path, repo):
    without = _endpoints(False, tmp_path, repo)
    assert "/api/health" in without
    assert not [e for e in without if e.startswith("/api/_debug")]
    with_fakes = _endpoints(True, tmp_path, repo)
    assert {"/api/_debug/upload-size", "/api/_debug/worker-alive"} <= with_fakes


def test_cli_config_errors_exit_cleanly(tmp_path, capsys):
    bad = tmp_path / "config.toml"
    bad.write_text("port = = 1\n")
    for path in (tmp_path / "missing.toml", bad):
        with pytest.raises(SystemExit) as e:
            main(["serve", "--config", str(path)])
        assert e.value.code != 0
        err = capsys.readouterr().err
        assert err.startswith("diction-diary: error:") and err.count("\n") == 1


def test_today_routes_registered_with_service(tmp_path, repo):
    from diction_diary.topics.bank import Topic
    from diction_diary.topics.today import TodayService

    base = {r.route for r in build_app(_deps(tmp_path, repo)).router.get_routes()}
    assert "/api/today" not in base
    svc = TodayService(
        repo,
        [Topic("t1", "p", "food", "story", "known", None)],
        lambda: date(2026, 11, 9),
    )
    deps = _deps(tmp_path, repo, today=svc)
    routes = {r.route for r in build_app(deps).router.get_routes()}
    assert {"/api/today", "/api/today/skip"} <= routes


def test_config_path_defaults_to_config_toml_in_cwd(tmp_path, monkeypatch):
    from diction_diary.__main__ import config_path

    monkeypatch.chdir(tmp_path)
    assert config_path(None) is None  # no ./config.toml: use the defaults
    (tmp_path / "config.toml").write_text("port = 9001\n")
    assert config_path(None) == Path("config.toml")
    explicit = tmp_path / "other.toml"
    assert config_path(explicit) == explicit  # --config always wins


def test_cli_reads_config_toml_from_cwd(tmp_path, monkeypatch, capsys):
    import diction_diary.app

    def never(*a, **k):
        raise AssertionError("./config.toml was ignored; the server must not start")

    monkeypatch.setattr(diction_diary.app, "build_app", never)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.toml").write_text("port = = 1\n")
    with pytest.raises(SystemExit) as e:
        main(["serve"])
    assert e.value.code != 0
    assert "config.toml" in capsys.readouterr().err


def test_request_guard_checks_host_and_origin():
    from diction_diary.api.handlers import request_guard

    ok_hosts = ("127.0.0.1:8765", "localhost:8765")
    for host in ok_hosts:
        assert request_guard("GET", host, None, 8765) is None
        assert request_guard("POST", host, None, 8765) is None
        assert request_guard("POST", host, f"http://{host}", 8765) is None
    for host in (None, "", "evil.com", "evil.com:8765", "127.0.0.1:9999", "127.0.0.1"):
        assert request_guard("GET", host, None, 8765) == "bad_host"
    for origin in ("http://evil.com", "https://127.0.0.1:8765", "null"):
        assert request_guard("POST", "127.0.0.1:8765", origin, 8765) == "bad_origin"
        # reads are only Host-checked
        assert request_guard("GET", "127.0.0.1:8765", origin, 8765) is None
        assert request_guard("HEAD", "127.0.0.1:8765", origin, 8765) is None


def test_build_app_uses_one_startup_handler_for_worker_and_probe(tmp_path, repo):
    started = []

    class Probe:
        def start(self):
            started.append("probe")

        def result(self):
            raise AssertionError

    deps = _deps(tmp_path, repo)
    deps.login_probe = Probe()
    app = build_app(deps)
    from robyn.events import Events

    [handler] = [app.event_handlers[Events.STARTUP]]
    handler.handler()
    assert started == ["probe"]


def test_dev_fakes_never_probe_claude(tmp_path, repo):
    deps = _deps(tmp_path, repo, dev_fakes=True)
    build_app(deps)
    r = deps.login_probe.result()
    assert r.name == "claude_login" and r.ok and "dev-fakes" in r.detail


def test_local_today_is_the_local_date_not_utc():
    from datetime import timedelta, timezone

    from diction_diary.__main__ import local_today

    # 23:59 in UTC-5 is already the next day in UTC
    late = datetime(2026, 11, 9, 23, 59, tzinfo=timezone(timedelta(hours=-5)))
    assert late.astimezone(UTC).date() == date(2026, 11, 10)
    assert local_today(lambda: late) == date(2026, 11, 9)
    # 00:30 in UTC+9 is still the previous day in UTC
    early = datetime(2026, 11, 10, 0, 30, tzinfo=timezone(timedelta(hours=9)))
    assert local_today(lambda: early) == date(2026, 11, 10)
    assert local_today() == datetime.now().astimezone().date()


def test_startup_handler_starts_the_worker_and_the_probe(tmp_path, repo):
    from robyn.events import Events

    started = []

    class Probe:
        def start(self):
            started.append("probe")

    class FakeWorker:
        def start(self):
            started.append("worker")

        def is_alive(self):
            return True

    deps = _deps(tmp_path, repo, dev_fakes=True)
    deps.login_probe, deps.worker = Probe(), FakeWorker()
    app = build_app(deps)
    app.event_handlers[Events.STARTUP].handler()
    assert started == ["worker", "probe"]
    from diction_diary.api.handlers import worker_alive

    assert worker_alive(deps.worker) == {"alive": True}
    assert worker_alive(None) == {"alive": False}


def test_session_routes_need_a_worker_and_today(tmp_path, repo):
    from diction_diary.topics.bank import Topic
    from diction_diary.topics.today import TodayService

    svc = TodayService(
        repo, [Topic("t1", "p", "food", "story", "known", None)], date.today
    )
    deps = _deps(tmp_path, repo, today=svc)
    routes = {r.route for r in build_app(deps).router.get_routes()}
    assert "/api/sessions" not in routes and "/api/notebook" in routes
    deps = _deps(tmp_path, repo, today=svc)
    deps.worker = object()
    routes = {r.route for r in build_app(deps).router.get_routes()}
    assert {
        "/api/sessions",
        "/api/sessions/:id",
        "/api/sessions/:id/retry",
        "/api/sessions/:id/audio",
    } <= routes


def test_handler_exceptions_become_json_500():
    from types import SimpleNamespace

    from diction_diary.api.handlers import ApiError
    from diction_diary.api.routes import _safe

    req = SimpleNamespace(method="GET", url=SimpleNamespace(path="/api/x"))

    def boom(request):
        raise RuntimeError("bug")

    def refused(request):
        raise ApiError(409, "cannot_retry")

    r = _safe(boom)(req)
    assert r.status_code == 500 and r.description == '{"error": "internal"}'
    r = _safe(refused)(req)
    assert r.status_code == 409 and r.description == '{"error": "cannot_retry"}'
    assert _safe(lambda request: (201, {"id": 1}))(req).status_code == 201


def test_model_load_route_only_with_a_loader(tmp_path, repo):
    def routes(deps):
        return {r.route for r in build_app(deps).router.get_routes()}

    assert "/api/model/load" not in routes(_deps(tmp_path, repo))
    deps = _deps(tmp_path, repo)
    deps.load_model = lambda: None
    assert "/api/model/load" in routes(deps)
