"""CrisperWhisper 2.0 turbo on PyTorch/MPS, as measured in M0.

Follows `spikes/transcription/RESULTS.md` ("Both candidates" and "If D"):
download the snapshot with progress, check readiness with both
`snapshot_download(local_files_only=True)` and `try_to_load_from_cache`, load
from the local directory (never a repo id, which would hit the network on every
construction), warm up once, then transcribe with `language="en"` and
`word_timestamps=True`, leaving the other decoding settings at the package
defaults that were measured.

torch, crisperwhisper and huggingface_hub are imported only inside the hook
methods, so importing this module stays cheap.
"""

import gc
import io
import logging
import math
import struct
import tempfile
import threading
import time
import wave
from collections.abc import Callable
from pathlib import Path

from diction_diary.models import ModelStatus, Transcript, Word
from diction_diary.transcribe.audio import probe_duration
from diction_diary.transcribe.base import TranscriberError

log = logging.getLogger(__name__)

REPO_ID = "nyralabs/CrisperWhisper2.0_turbo"
WEIGHTS = "model.safetensors"
LANGUAGE = "en"
WARM_UP_SECONDS = 2.0


def to_transcript(words, duration: float) -> Transcript:
    """Map the model's words to `Word`s.

    Text is stripped and words that strip to nothing are dropped; indices are
    renumbered from 0; `end` is clamped to the audio duration (and `start` so it
    never passes `end`). Bracketed tokens such as `[UM]` and `[breath]` pass
    through unchanged.
    """
    out: list[Word] = []
    for w in words or []:
        text = w.word.strip()
        if not text:
            continue
        end = min(float(w.end), duration)
        start = min(float(w.start), end)
        out.append(Word(len(out), text, start, end, None))
    return Transcript(" ".join(w.text for w in out), out, LANGUAGE)


def _write_warm_up_wav(path: Path) -> None:
    """A quiet 2 s tone at 16 kHz mono, for the untimed warm-up decode."""
    rate = 16000
    frames = b"".join(
        struct.pack("<h", int(2000 * math.sin(2 * math.pi * 220 * i / rate)))
        for i in range(int(rate * WARM_UP_SECONDS))
    )
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(frames)


def progress_bar_class(report: Callable[[float], None]):
    """A silent tqdm subclass that sends each update's fraction to `report`."""
    from tqdm.auto import tqdm

    class ProgressBar(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs["file"] = io.StringIO()  # silent; progress goes to report()
            kwargs["mininterval"] = 0  # report every step, however fast
            kwargs["miniters"] = 1
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            shown = super().update(n)
            if self.total:
                report(min(self.n / self.total, 1.0))
            return shown

    return ProgressBar


class CrisperTurboTranscriber:
    name = "crisper_turbo"

    def __init__(self) -> None:
        # One lock for loading and inference: a transcribe() that arrives while
        # the model loads waits here, and the model is never used concurrently.
        self._lock = threading.Lock()
        # Replaced, never mutated, so status() can read it without the lock.
        self._status = ModelStatus("missing")
        self._model = None
        self._device: str | None = None
        self.error: str | None = None
        self.timings: dict[str, float] = {}

    # -- status ---------------------------------------------------------------

    def status(self) -> ModelStatus:
        s = self._status
        return ModelStatus(s.state, s.progress)

    def is_ready(self) -> bool:
        return self._status.state == "ready"

    def _set(self, state, progress: float | None = None) -> None:
        self._status = ModelStatus(state, progress)

    # -- lifecycle ------------------------------------------------------------

    def ensure_model(self, progress: Callable[[float], None] | None = None) -> None:
        """Download the weights if missing, load them and warm up. Loads once."""
        with self._lock:
            if self._model is not None:
                return

            def report(fraction: float) -> None:
                self._set("downloading", fraction)
                if progress is not None:
                    progress(fraction)

            try:
                t0 = time.perf_counter()
                local_dir = self._cached_snapshot()
                if local_dir is None:
                    report(0.0)
                    local_dir = self._download(report)
                    self.timings["download_s"] = time.perf_counter() - t0
                self._set("loading")
                t0 = time.perf_counter()
                model = self._load(local_dir)
                self.timings["load_s"] = time.perf_counter() - t0
                t0 = time.perf_counter()
                self._warm_up(model)
                self.timings["warm_up_s"] = time.perf_counter() - t0
            except Exception as e:
                self.error = f"{type(e).__name__}: {e}"
                self._set("error")
                log.error("transcription model failed to load: %s", self.error)
                raise TranscriberError(
                    f"transcription model failed to load: {self.error}"
                ) from e
            self._model = model
            self.error = None
            self._set("ready")

    def transcribe(self, wav: Path) -> Transcript:
        with self._lock:
            if self._model is None:
                if self.error is not None:
                    raise TranscriberError(
                        f"transcription model failed to load: {self.error}"
                    )
                raise TranscriberError(
                    "transcription model is not loaded; call ensure_model() first"
                )
            duration = probe_duration(wav)
            t0 = time.perf_counter()
            result = self._run(self._model, wav)
            self.timings["transcribe_s"] = time.perf_counter() - t0
        return to_transcript(result.words, duration)

    # -- hooks (all heavy imports live here) ----------------------------------

    def _cached_snapshot(self) -> Path | None:
        """The local snapshot directory if the weights are fully cached, else None.

        hub < 1.0 returns the snapshot folder even after an interrupted download,
        so the weights file must also resolve from the cache.
        """
        from huggingface_hub import snapshot_download, try_to_load_from_cache
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            local_dir = Path(snapshot_download(REPO_ID, local_files_only=True))
        except LocalEntryNotFoundError:
            return None
        weights = try_to_load_from_cache(REPO_ID, WEIGHTS)
        if not isinstance(weights, str) or not (local_dir / WEIGHTS).is_file():
            return None
        return local_dir

    def _download(self, report: Callable[[float], None]) -> Path:
        """Download the snapshot, reporting progress through `tqdm_class`.

        Under hub < 1.0 (forced by the transformers pin) this tracks files, not
        bytes, so it moves in coarse steps.
        """
        from huggingface_hub import snapshot_download

        return Path(snapshot_download(REPO_ID, tqdm_class=progress_bar_class(report)))

    def _load(self, local_dir: Path):
        import torch
        from crisperwhisper import CrisperWhisperModel

        self._device = "mps" if torch.backends.mps.is_available() else "cpu"
        return CrisperWhisperModel(
            str(local_dir),
            backend="transformers",
            device=self._device,
            compute_type="float16",
        )

    def _warm_up(self, model) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "warm_up.wav"
            _write_warm_up_wav(wav)
            self._run(model, wav)

    def _run(self, model, wav: Path):
        result = model.transcribe(str(wav), language=LANGUAGE, word_timestamps=True)
        if self._device == "mps":
            import torch

            gc.collect()
            torch.mps.empty_cache()
        return result
