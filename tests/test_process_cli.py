"""`diction-diary process <audio>`: the pipeline run synchronously, printed."""

import subprocess

import pytest

from diction_diary.__main__ import main, make_coach
from diction_diary.coach.claude_code import ClaudeCodeProvider
from diction_diary.coach.fake import FakeCoachProvider, fake_review
from diction_diary.config import Config, ConfigError


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("clip") / "clip.m4a"
    subprocess.run(
        ["ffmpeg", "-f", "lavfi", "-i", "sine=f=440:d=1", "-c:a", "aac",
         str(path), "-y"],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return path


@pytest.fixture
def cfg(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(f'data_dir = "{tmp_path / "data"}"\n')
    return path


def test_process_prints_review_and_stage_times(clip, cfg, tmp_path, capsys):
    from diction_diary.__main__ import local_today

    main(["process", str(clip), "--config", str(cfg), "--dev-fakes"])
    out = capsys.readouterr().out
    r = fake_review(local_today())
    assert ": done" in out
    assert r.gist in out
    assert all(i.title in out for i in r.issues)
    assert r.focus_next.title in out and "clarity 4" in out
    for stage in ("convert", "transcribe", "analyse", "coach"):
        assert f"{stage} " in out.split("Stages:")[1]
    assert (tmp_path / "data" / "notebook.md").read_text() == r.notebook
    stored = list((tmp_path / "data" / "audio").iterdir())
    assert len(stored) == 1 and stored[0].suffix == ".m4a"
    assert stored[0].name.endswith("_s0001.m4a")


def test_process_with_explicit_topic(clip, cfg, capsys):
    from diction_diary.topics.bank import load_bank

    tid = load_bank()[3].id
    main(["process", str(clip), "--topic", tid, "--config", str(cfg), "--dev-fakes"])
    assert f"topic {tid}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "args,needle",
    [
        (["process"], "audio file"),
        (["process", "/no/such/file.webm"], "not found"),
        (["process", "CLIP", "--topic", "nope"], "unknown topic"),
    ],
)
def test_process_errors_exit_cleanly(args, needle, clip, cfg, capsys):
    args = [str(clip) if a == "CLIP" else a for a in args]
    with pytest.raises(SystemExit) as e:
        main([*args, "--config", str(cfg), "--dev-fakes"])
    assert e.value.code != 0
    assert needle in capsys.readouterr().err


def test_process_loads_model_and_uses_claude_coach(clip, cfg, monkeypatch, capsys):
    """Without --dev-fakes: the real factories, stubbed so nothing heavy runs."""
    import diction_diary.__main__ as cli
    from diction_diary import transcribe
    from diction_diary.transcribe import FakeTranscriber

    loads = []

    class Lazy(FakeTranscriber):
        name = "lazy"

        def ensure_model(self, progress=None):
            loads.append("load")

        def transcribe(self, wav):
            assert loads, "transcribe before ensure_model"
            return super().transcribe(wav)

    made = []

    def coach(config, dev_fakes):
        made.append((config.model, dev_fakes))
        return FakeCoachProvider()

    monkeypatch.setattr(transcribe, "make_transcriber", lambda c: Lazy())
    monkeypatch.setattr(cli, "make_coach", coach)
    main(["process", str(clip), "--config", str(cfg)])
    assert loads and loads[0] == "load"
    assert made == [("opus", False)]
    assert ": done" in capsys.readouterr().out


def test_process_reports_coach_pending(clip, cfg, monkeypatch, capsys):
    import diction_diary.__main__ as cli
    from diction_diary.coach.base import CoachError

    monkeypatch.setattr(
        cli,
        "make_coach",
        lambda c, d: FakeCoachProvider([CoachError("exit", "logged out")]),
    )
    with pytest.raises(SystemExit) as e:
        main(["process", str(clip), "--config", str(cfg), "--dev-fakes"])
    assert e.value.code == 1
    captured = capsys.readouterr()
    assert "coach_pending" in captured.out and "coach_exit" in captured.out


def test_make_coach_selection():
    assert isinstance(make_coach(Config(), dev_fakes=True), FakeCoachProvider)
    c = make_coach(
        Config(model="sonnet", effort="high", coach_timeout_seconds=90),
        dev_fakes=False,
    )
    assert isinstance(c, ClaudeCodeProvider)
    assert (c.model, c.effort, c.timeout_s) == ("sonnet", "high", 90)
    with pytest.raises(ConfigError, match="provider"):
        make_coach(Config(provider="nope"), dev_fakes=False)


def test_serve_still_parses():
    from diction_diary.__main__ import _parser

    a = _parser().parse_args(["--dev-fakes"])
    assert (a.command, a.dev_fakes) == ("serve", True)
    a = _parser().parse_args(["serve", "--config", "x.toml"])
    assert a.command == "serve" and str(a.config) == "x.toml"


def test_model_load_failure_leaves_no_session(clip, cfg, tmp_path, monkeypatch, capsys):
    """ensure_model() runs before any DB row, audio copy or topic_log write, so a
    failed load cannot leave an orphan `recorded` session for `serve` to re-queue."""
    import diction_diary.__main__ as cli
    from diction_diary import transcribe
    from diction_diary.transcribe import FakeTranscriber, TranscriberError

    class Unloadable(FakeTranscriber):
        def ensure_model(self, progress=None):
            raise TranscriberError("model files missing")

    monkeypatch.setattr(transcribe, "make_transcriber", lambda c: Unloadable())
    monkeypatch.setattr(cli, "make_coach", lambda c, d: FakeCoachProvider())
    with pytest.raises(SystemExit) as e:
        main(["process", str(clip), "--config", str(cfg)])
    assert e.value.code == 1
    assert "model files missing" in capsys.readouterr().err
    data = tmp_path / "data"
    assert not (data / "audio").exists()  # no audio copied
    assert not (data / "diction.db").exists()  # so no session and no topic_log row
