"""The real adapter's state machine and word mapping, with the model stubbed out."""

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from diction_diary.transcribe.base import TranscriberError
from diction_diary.transcribe.crisper_turbo import (
    WEIGHTS,
    ByteProgress,
    CrisperTurboTranscriber,
    Manifest,
    download_fraction,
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
    assert t.status().state == "checking" and not t.is_ready()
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
    assert "out of memory" in t.status().error
    with pytest.raises(TranscriberError, match="out of memory"):
        t.transcribe(FIXTURE)
    assert t.loads == 1  # transcribe never starts a load of its own


def test_retry_after_error_reports_checking_at_once():
    """A reload (POST /api/model/load) must not keep reporting the old error."""
    t = Stub(fail_load=True)
    with pytest.raises(TranscriberError):
        t.ensure_model()
    assert t.status().state == "error"

    t.fail_load = False
    states = []
    real = t._cached_snapshot

    def cached():
        states.append(t.status().state)
        return real()

    t._cached_snapshot = cached
    t.ensure_model()
    assert states == ["checking"]
    assert t.status().state == "ready"


def test_loaded_model_keeps_ready_on_ensure():
    t = Stub()
    t.ensure_model()
    t.ensure_model()
    assert t.status().state == "ready"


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


MANIFEST = Manifest(small_bytes=100, weights_bytes=900, weights_sha256="abc")


def test_download_fraction_counts_bytes():
    assert download_fraction(MANIFEST, 0) == pytest.approx(0.1)
    assert download_fraction(MANIFEST, 450) == pytest.approx(0.55)
    assert download_fraction(MANIFEST, None) == pytest.approx(0.1)  # not started
    # never 100% until the download call has returned
    assert download_fraction(MANIFEST, 900) < 1.0


def test_download_fraction_is_none_when_unreliable():
    assert download_fraction(None, 10) is None
    assert download_fraction(Manifest(100, None, "abc"), 10) is None
    assert download_fraction(Manifest(100, 900, None), 10) is None
    assert download_fraction(Manifest(0, 0, "abc"), 0) is None
    assert download_fraction(MANIFEST, 901) is None  # bigger than expected


def test_byte_progress_is_monotonic_and_sticky_none():
    sizes = iter([None, 0, 450, 300, 900])
    seen = []
    p = ByteProgress(MANIFEST, lambda: next(sizes), seen.append)
    for _ in range(5):
        p.poll_once()
    assert seen == sorted(seen)
    assert seen[0] == pytest.approx(0.1) and seen[2] == pytest.approx(0.55)
    assert seen[-1] < 1.0

    sizes = iter([450, 5000, 600])
    seen = []
    p = ByteProgress(MANIFEST, lambda: next(sizes), seen.append)
    for _ in range(3):
        p.poll_once()
    assert seen[0] == pytest.approx(0.55)
    assert seen[1:] == [None, None]  # once unreliable, never a number again


class DownloadStub(CrisperTurboTranscriber):
    """Runs the real _download with the hub calls faked."""

    def __init__(self, manifest=MANIFEST, manifest_error=None):
        super().__init__()
        self.manifest = manifest
        self.manifest_error = manifest_error
        self.fetches = []
        self.partial = None
        self.reports = []
        self.reported = threading.Condition()
        self.poll_interval_s = 0.005

    def _fetch(self, revision, *, allow=None, ignore=None, plain_http=False):
        self.fetches.append((revision, allow, ignore, plain_http))
        if allow == [WEIGHTS]:
            for size in (300, 600):
                self.partial = size
                expected = download_fraction(self.manifest, size)
                self.wait_for(lambda e=expected: e in self.reports)
            self.partial = None  # the blob is moved into place when done
        return Path("/cache/snapshots/sha1")

    def _manifest(self, revision):
        assert revision == "sha1"
        if self.manifest_error:
            raise self.manifest_error
        return self.manifest

    def _partial_size(self, sha256):
        assert sha256 == "abc"
        return self.partial

    def wait_for(self, pred):
        with self.reported:
            assert self.reported.wait_for(pred, timeout=5)

    def report(self, f):
        with self.reported:
            self.reports.append(f)
            self.reported.notify_all()


def test_download_fetches_small_files_then_weights_with_byte_progress():
    t = DownloadStub()
    assert t._download(t.report) == Path("/cache/snapshots/sha1")
    assert t.fetches == [
        (None, None, [WEIGHTS], False),  # small files; writes refs/main
        ("sha1", [WEIGHTS], None, True),  # weights, pinned, plain HTTP
    ]
    numbers = [r for r in t.reports if r is not None]
    assert numbers == sorted(numbers) and len(numbers) == len(t.reports)
    assert pytest.approx(0.1) in numbers  # after the small files
    assert download_fraction(MANIFEST, 300) in numbers
    assert download_fraction(MANIFEST, 600) in numbers
    assert t.reports[-1] == 1.0


def test_download_without_metadata_reports_no_percentage():
    t = DownloadStub(manifest_error=OSError("offline"))

    def fetch(revision, *, allow=None, ignore=None, plain_http=False):
        t.fetches.append((revision, allow, ignore, plain_http))
        return Path("/cache/snapshots/sha1")

    t._fetch = fetch
    t._download(t.report)
    assert t.fetches == [
        (None, None, [WEIGHTS], False),
        ("sha1", [WEIGHTS], None, True),
    ]
    assert t.reports[:-1] and all(r is None for r in t.reports[:-1])
    assert t.reports[-1] == 1.0


def test_unknown_size_shows_downloading_without_a_percentage():
    t = DownloadStub(manifest=Manifest(100, None, "abc"))
    t._fetch = lambda revision, **k: Path("/cache/snapshots/sha1")
    t._cached_snapshot = lambda: None
    t._load = lambda local_dir: SimpleNamespace()
    t._warm_up = lambda model: None
    observed = []
    t.ensure_model(lambda f: observed.append((f, t.status())))
    during = [s for f, s in observed if f is None]
    assert during and all(
        (s.state, s.progress) == ("downloading", None) for s in during
    )
    assert t.status().state == "ready"


def test_mps_cache_freed_even_when_decode_fails(monkeypatch, tmp_path):
    freed = []
    fake_torch = SimpleNamespace(
        mps=SimpleNamespace(empty_cache=lambda: freed.append(1))
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)

    class Model:
        def transcribe(self, *a, **k):
            raise RuntimeError("MPS backend out of memory")

    t = CrisperTurboTranscriber()
    t._device = "mps"
    with pytest.raises(RuntimeError):
        t._run(Model(), tmp_path / "a.wav")
    assert freed == [1]
