import subprocess
import wave

import pytest

from diction_diary.transcribe.audio import AudioError, probe_duration, to_wav


@pytest.mark.parametrize("ext,codec", [("webm", "libopus"), ("mp4", "aac")])
def test_to_wav_normalises_browser_formats(tmp_path, ext, codec):
    src = tmp_path / f"tone.{ext}"
    subprocess.run(
        [
            "ffmpeg",
            "-f",
            "lavfi",
            "-i",
            "sine=f=440:d=2",
            "-c:a",
            codec,
            str(src),
            "-y",
        ],
        check=True,
        capture_output=True,
    )
    dst = tmp_path / "out.wav"
    to_wav(src, dst)
    with wave.open(str(dst)) as info:
        assert (info.getframerate(), info.getnchannels()) == (16000, 1)
        assert info.getsampwidth() == 2
    assert probe_duration(src) == pytest.approx(2.0, abs=0.1)


def test_to_wav_garbage_raises(tmp_path):
    bad = tmp_path / "x.webm"
    bad.write_bytes(b"not audio")
    with pytest.raises(AudioError) as e:
        to_wav(bad, tmp_path / "o.wav")
    assert "Invalid data" in str(e.value)  # ffmpeg's stderr is in the message


def test_to_wav_missing_source_raises(tmp_path):
    with pytest.raises(AudioError):
        to_wav(tmp_path / "nope.webm", tmp_path / "o.wav")


def test_probe_duration_garbage_raises(tmp_path):
    bad = tmp_path / "x.webm"
    bad.write_bytes(b"not audio")
    with pytest.raises(AudioError):
        probe_duration(bad)


def test_ffmpeg_timeout_raises_audio_error(tmp_path, monkeypatch):
    from diction_diary.transcribe import audio

    seen = {}

    def hung(cmd, **kw):
        seen.update(kw)
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(audio.subprocess, "run", hung)
    with pytest.raises(AudioError, match="timed out"):
        to_wav(tmp_path / "a.webm", tmp_path / "o.wav")
    assert seen["timeout"] == audio.FFMPEG_TIMEOUT_S
    with pytest.raises(AudioError, match="timed out"):
        probe_duration(tmp_path / "a.webm")
