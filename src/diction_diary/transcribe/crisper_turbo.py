"""CrisperWhisper 2.0 turbo on PyTorch/MPS, as measured in M0.

Follows `spikes/transcription/RESULTS.md` ("Both candidates" and "If D"):
download the snapshot with byte-level progress (see `_download`), check
readiness with both
`snapshot_download(local_files_only=True)` and `try_to_load_from_cache`, load
from the local directory (never a repo id, which would hit the network on every
construction), warm up once, then transcribe with `language="en"` and
`word_timestamps=True`, leaving the other decoding settings at the package
defaults that were measured.

torch, crisperwhisper and huggingface_hub are imported only inside the hook
methods, so importing this module stays cheap.
"""

import gc
import logging
import math
import struct
import tempfile
import threading
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from diction_diary.models import ModelStatus, Transcript, Word
from diction_diary.transcribe.audio import probe_duration
from diction_diary.transcribe.base import TranscriberError

log = logging.getLogger(__name__)

REPO_ID = "nyralabs/CrisperWhisper2.0_turbo"
WEIGHTS = "model.safetensors"
LANGUAGE = "en"
WARM_UP_SECONDS = 2.0
POLL_INTERVAL_S = 0.5
# Shown until the download call returns, so a full-size `.incomplete` blob that
# is still being verified and moved never reads as 100%.
MAX_UNFINISHED = 0.99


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


@dataclass(frozen=True)
class Manifest:
    """Sizes from the repo metadata, for byte-level download progress.

    small_bytes is every file but the weights; weights_sha256 names the blob.
    """

    small_bytes: int
    weights_bytes: int | None
    weights_sha256: str | None


def download_fraction(manifest: Manifest | None, weights_on_disk: int | None):
    """The share of the snapshot's bytes on disk, or None when it can't be known.

    The small files are already on disk when this is used. `weights_on_disk` is
    the size of the growing `.incomplete` blob, or None before it exists. None
    is returned without metadata, or when the blob is bigger than expected.
    """
    if manifest is None or manifest.weights_bytes is None:
        return None
    if manifest.weights_sha256 is None:
        return None
    total = manifest.small_bytes + manifest.weights_bytes
    partial = weights_on_disk or 0
    if total <= 0 or partial > manifest.weights_bytes:
        return None
    return min((manifest.small_bytes + partial) / total, MAX_UNFINISHED)


class ByteProgress:
    """Polls `size_of()` and reports `download_fraction` in a background thread.

    Reports never go down. Once a reading is unreliable it reports None from
    then on, rather than a percentage that might be wrong.
    """

    def __init__(
        self,
        manifest: Manifest | None,
        size_of: Callable[[], int | None],
        report: Callable[[float | None], None],
        interval_s: float = POLL_INTERVAL_S,
    ) -> None:
        self._manifest = manifest
        self._size_of = size_of
        self._report = report
        self._interval_s = interval_s
        self._best: float | None = None
        self._unreliable = False
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._loop, name="download-progress", daemon=True
        )

    def poll_once(self) -> None:
        if not self._unreliable:
            f = download_fraction(self._manifest, self._size_of())
            if f is None:
                self._unreliable = True
            else:
                self._best = f if self._best is None else max(self._best, f)
        self._report(None if self._unreliable else self._best)

    def _loop(self) -> None:
        while True:
            try:
                self.poll_once()
            except Exception:
                log.exception("download progress poll failed")
                self._unreliable = True
            if self._stop.wait(self._interval_s):
                return

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join()


class CrisperTurboTranscriber:
    name = "crisper_turbo"

    def __init__(self) -> None:
        # One lock for loading and inference: a transcribe() that arrives while
        # the model loads waits here, and the model is never used concurrently.
        self._lock = threading.Lock()
        # Replaced, never mutated, so status() can read it without the lock.
        # "checking" until ensure_model has looked in the cache, so health never
        # says "downloads on first start" for a model that is already cached.
        self._status = ModelStatus("checking")
        self._model = None
        self._device: str | None = None
        self.error: str | None = None
        self.timings: dict[str, float] = {}
        self.poll_interval_s = POLL_INTERVAL_S

    # -- status ---------------------------------------------------------------

    def status(self) -> ModelStatus:
        s = self._status
        return ModelStatus(s.state, s.progress, s.error)

    def is_ready(self) -> bool:
        return self._status.state == "ready"

    def _set(
        self, state, progress: float | None = None, error: str | None = None
    ) -> None:
        self._status = ModelStatus(state, progress, error)

    # -- lifecycle ------------------------------------------------------------

    def ensure_model(
        self, progress: Callable[[float | None], None] | None = None
    ) -> None:
        """Download the weights if missing, load them and warm up. Loads once.

        `progress` gets the downloaded fraction, or None while it is unknown.
        """
        with self._lock:
            if self._model is not None:
                return
            # A new attempt: health must stop showing the last one's error at
            # once, not only after the cache check (Decision 3's reload).
            self._set("checking")

            def report(fraction: float | None) -> None:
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
                self._set("error", error=self.error)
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

    def _download(self, report: Callable[[float | None], None]) -> Path:
        """Download the snapshot, reporting byte-level progress for the weights.

        Under hub < 1.0 (forced by the transformers pin) `tqdm_class` only
        tracks files, and the 1.6 GB weights are one of 11 files. So the small
        files come first (this also writes refs/main), then the weights alone at
        that commit while a poller compares the growing `.incomplete` blob with
        the size in the repo metadata. The weights go over plain HTTP, which
        appends to the blob in order; Xet's writer is not observed to. Without
        usable metadata the progress is None, never a guessed percentage.
        """
        local_dir = self._fetch(None, ignore=[WEIGHTS])
        revision = local_dir.name  # the snapshot folder is named by commit hash
        try:
            manifest = self._manifest(revision)
        # Progress is nice to have; the download is not. Hub HTTP errors are
        # OSErrors (via requests); the rest cover odd metadata.
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.warning("no download sizes, so no percentage: %s", e)
            manifest = None
        sha256 = manifest.weights_sha256 if manifest is not None else None
        with ByteProgress(
            manifest,
            lambda: self._partial_size(sha256) if sha256 else None,
            report,
            self.poll_interval_s,
        ):
            local_dir = self._fetch(revision, allow=[WEIGHTS], plain_http=True)
        report(1.0)
        return local_dir

    def _fetch(
        self,
        revision: str | None,
        *,
        allow: list[str] | None = None,
        ignore: list[str] | None = None,
        plain_http: bool = False,
    ) -> Path:
        from huggingface_hub import constants, snapshot_download

        xet_was_disabled = constants.HF_HUB_DISABLE_XET
        if plain_http:  # read when each file is fetched, so this takes effect
            constants.HF_HUB_DISABLE_XET = True
        try:
            return Path(
                snapshot_download(
                    REPO_ID,
                    revision=revision,
                    allow_patterns=allow,
                    ignore_patterns=ignore,
                )
            )
        finally:
            constants.HF_HUB_DISABLE_XET = xet_was_disabled

    def _manifest(self, revision: str) -> Manifest:
        from huggingface_hub import HfApi

        info = HfApi().model_info(REPO_ID, revision=revision, files_metadata=True)
        small = 0
        weights_bytes = weights_sha256 = None
        for f in info.siblings or []:
            if f.rfilename == WEIGHTS:
                weights_bytes = f.size
                weights_sha256 = f.lfs.sha256 if f.lfs else None
            else:
                small += f.size or 0
        return Manifest(small, weights_bytes, weights_sha256)

    def _partial_size(self, sha256: str) -> int | None:
        """Bytes written so far to the weights' `.incomplete` blob, if any.

        The allocated size caps the length, so a sparse preallocated file can
        never read as further along than it is.
        """
        from huggingface_hub import constants
        from huggingface_hub.file_download import repo_folder_name

        blob = (
            Path(constants.HF_HUB_CACHE)
            / repo_folder_name(repo_id=REPO_ID, repo_type="model")
            / "blobs"
            / f"{sha256}.incomplete"
        )
        try:
            st = blob.stat()
        except FileNotFoundError:
            return None
        return min(st.st_size, st.st_blocks * 512)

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
        try:
            return model.transcribe(str(wav), language=LANGUAGE, word_timestamps=True)
        finally:  # free MPS memory after a failed decode too
            if self._device == "mps":
                import torch

                gc.collect()
                torch.mps.empty_cache()
