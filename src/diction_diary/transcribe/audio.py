"""Browser audio normalisation with ffmpeg, and duration probing with ffprobe."""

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
