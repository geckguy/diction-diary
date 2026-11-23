"""Browser audio normalisation with ffmpeg, and duration probing with ffprobe."""

import os
import subprocess
from pathlib import Path

FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
# A 3-minute browser recording converts in about a second; a hung ffmpeg would
# otherwise wedge the single worker for good.
FFMPEG_TIMEOUT_S = 120


class AudioError(Exception):
    """Raised when ffmpeg or ffprobe cannot read or convert a file."""


def _run(cmd: list[str], what: str) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=FFMPEG_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as e:
        raise AudioError(f"{what} timed out after {FFMPEG_TIMEOUT_S} s") from e
    except OSError as e:
        raise AudioError(f"could not run {cmd[0]}: {e}") from e
    if proc.returncode != 0:
        raise AudioError(
            f"{what} failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return proc


def to_wav(src: Path, dst: Path) -> None:
    """Convert any audio ffmpeg can read to 16 kHz mono signed 16-bit WAV."""
    _run(
        [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
         "-f", "wav", str(dst)],
        f"ffmpeg converting {src}",
    )  # fmt: skip


def probe_duration(path: Path) -> float:
    """The file's duration in seconds, as ffprobe reports it."""
    proc = _run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        f"ffprobe reading {path}",
    )  # fmt: skip
    try:
        return float(proc.stdout.strip())
    except ValueError:
        raise AudioError(
            f"ffprobe gave no duration for {path}: {proc.stdout.strip()!r}"
        ) from None


def sniff_audio(data: bytes) -> str | None:
    """The container the bytes start with ("webm", "ogg", "wav" or "mp4"), or None.

    Browsers may send a recording with an empty or misleading type, so the
    upload's own bytes decide first.
    """
    if data[:4] == b"\x1a\x45\xdf\xa3":  # EBML header (Matroska/WebM)
        return "webm"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[4:8] == b"ftyp":  # ISO base media (Safari's audio/mp4)
        return "mp4"
    return None


def remux_webm(path: Path) -> None:
    """Rewrite a webm in place with `-c copy`, which adds the Duration and Cues
    that MediaRecorder leaves out, so the browser can seek it. Other files are
    left alone. The original is replaced only once the copy is complete."""
    if path.suffix.lower() != ".webm":
        return
    tmp = path.with_name(f".{path.name}.remux.webm")
    try:
        _run(
            [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(path), "-map", "0", "-c", "copy", "-f", "webm", str(tmp)],
            f"ffmpeg remuxing {path}",
        )  # fmt: skip
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
