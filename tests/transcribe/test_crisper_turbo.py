"""The real adapter's state machine and word mapping, with the model stubbed out."""

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from diction_diary.transcribe.base import TranscriberError
from diction_diary.transcribe.crisper_turbo import (
    CrisperTurboTranscriber,
    progress_bar_class,
    to_transcript,
)

FIXTURE = Path(__file__).parent.parent / "fixtures" / "audio" / "fillers_say.wav"


def ws(*items):
    return [SimpleNamespace(word=w, start=s, end=e) for w, s, e in items]


class Stub(CrisperTurboTranscriber):
    """Replaces every hook that would touch the hub, torch or the model."""

    def __init__(self, cached=True, fail_load=False, release=None):
        super().__init__()
        self.cached = cached
        self.fail_load = fail_load
        self.release = release
        self.loads = 0
        self.seen: list[str] = []
        self.loading_started = threading.Event()

    def _cached_snapshot(self):
        return Path("/cache/snap") if self.cached else None

    def _download(self, report):
        self.seen.append(self.status().state)
        for f in (0.25, 0.5, 1.0):
            report(f)
        return Path("/cache/snap")

    def _load(self, local_dir):
        self.seen.append(self.status().state)
        self.loads += 1
        self.loading_started.set()
        if self.release is not None:
            assert self.release.wait(5)
        if self.fail_load:
            raise RuntimeError("MPS backend out of memory")
        return SimpleNamespace(local_dir=local_dir)

    def _warm_up(self, model):
        self.seen.append(self.status().state)

    def _run(self, model, wav):
        return SimpleNamespace(
            words=ws((" [UM]", 0.1, 0.3), (" so", 0.4, 0.6), (" works.", 5.5, 9.0))
        )


def test_cached_weights_skip_downloading():
    t = Stub(cached=True)
    assert t.status().state == "missing" and not t.is_ready()
    t.ensure_model()
    assert t.seen == ["loading", "loading"]
    assert t.status().state == "ready" and t.is_ready()


def test_download_reports_progress_then_loads():
    t = Stub(cached=False)
    progress = []
    observed = []

    def report(f):
        progress.append(f)
        observed.append(t.status())

    t.ensure_model(report)
    assert t.seen == ["downloading", "loading", "loading"]
    assert progress == [0.0, 0.25, 0.5, 1.0]
    assert [s.state for s in observed] == ["downloading"] * 4
    assert [s.progress for s in observed] == [0.0, 0.25, 0.5, 1.0]
    assert t.status().state == "ready"


def test_ensure_model_loads_once():
    t = Stub()
    t.ensure_model()
    t.ensure_model()
    assert t.loads == 1


def test_load_failure_moves_to_error_and_keeps_the_reason():
    t = Stub(fail_load=True)
    with pytest.raises(TranscriberError, match="out of memory"):
        t.ensure_model()
    assert t.status().state == "error" and not t.is_ready()
    assert "out of memory" in t.error
    with pytest.raises(TranscriberError, match="out of memory"):
        t.transcribe(FIXTURE)
    assert t.loads == 1  # transcribe never starts a load of its own


def test_transcribe_before_any_load_raises():
    t = Stub()
    with pytest.raises(TranscriberError, match="not loaded"):
        t.transcribe(FIXTURE)
    assert t.loads == 0


def test_transcribe_waits_for_the_load_in_progress():
    release = threading.Event()
    t = Stub(release=release)
    loader = threading.Thread(target=t.ensure_model)
    loader.start()
    assert t.loading_started.wait(5)
    assert t.status().state == "loading"  # status never blocks on the load lock
    result = {}
    caller = threading.Thread(target=lambda: result.update(out=t.transcribe(FIXTURE)))
    caller.start()
    caller.join(0.3)
    assert caller.is_alive() and "out" not in result  # waiting on the lock
    release.set()
    loader.join(5)
    caller.join(5)
    assert t.loads == 1
    assert [w.text for w in result["out"].words] == ["[UM]", "so", "works."]


def test_transcribe_maps_words_and_clamps_to_the_audio_duration():
    out = Stub()
    out.ensure_model()
    t = out.transcribe(FIXTURE)  # fixture is ~5.77 s long
    assert t.words[-1].end == pytest.approx(5.77, abs=0.01)
    assert t.language == "en"


def test_to_transcript_strips_renumbers_and_keeps_tokens():
    words = ws(
        (" [UM]", 0.0, 0.2),
        ("  ", 0.2, 0.3),
        (" I", 0.3, 0.4),
        (" th-", 0.5, 0.6),
        (" [breath]", 0.6, 1.0),
        (" Fine.", 1.1, 2.5),
    )
    t = to_transcript(words, duration=2.0)
    assert [w.text for w in t.words] == ["[UM]", "I", "th-", "[breath]", "Fine."]
    assert [w.index for w in t.words] == [0, 1, 2, 3, 4]
    assert t.words[-1].end == 2.0
    assert all(w.confidence is None for w in t.words)
    assert t.text == "[UM] I th- [breath] Fine."
    assert t.language == "en"


def test_to_transcript_keeps_end_after_start_when_clamping():
    t = to_transcript(ws((" late", 3.0, 3.4)), duration=2.0)
    w = t.words[0]
    assert w.start <= w.end <= 2.0


def test_to_transcript_handles_no_words():
    t = to_transcript(None, duration=1.0)
    assert t.words == [] and t.text == ""


def test_progress_bar_reports_fractions_silently(capsys):
    """Driven the way snapshot_download drives its tqdm_class."""
    from tqdm.contrib.concurrent import thread_map

    seen = []
    thread_map(lambda i: i, range(4), tqdm_class=progress_bar_class(seen.append))
    assert seen and seen == sorted(seen) and seen[-1] == 1.0
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""
