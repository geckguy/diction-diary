import shutil
import subprocess
import wave

import pytest

from diction_diary.transcribe.audio import (
    AudioError,
    probe_duration,
    remux_webm,
    sniff_audio,
    to_wav,
)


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


@pytest.mark.parametrize(
    "data,kind",
    [
        (b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81", "webm"),
        (b"OggS\x00\x02\x00\x00", "ogg"),
        (b"RIFF\x24\x08\x00\x00WAVEfmt ", "wav"),
        (b"\x00\x00\x00\x1cftypM4A \x00\x00", "mp4"),
        (b"\x00\x00\x00\x18ftypmp42", "mp4"),
    ],
)
def test_sniff_each_container(data, kind):
    assert sniff_audio(data) == kind


@pytest.mark.parametrize(
    "data",
    [b"", b"hello", b"RIFF\x24\x08\x00\x00AVI ", b"\x1a\x45\xdf", b"ftyp"],
)
def test_sniff_unknown_none(data):
    assert sniff_audio(data) is None


def test_sniff_real_files(tmp_path):
    for ext, codec in [("webm", "libopus"), ("ogg", "libopus"), ("wav", "pcm_s16le"),
                       ("mp4", "aac")]:  # fmt: skip
        path = tmp_path / f"tone.{ext}"
        subprocess.run(
            ["ffmpeg", "-f", "lavfi", "-i", "sine=d=0.2", "-c:a", codec, str(path),
             "-y"],
            check=True,
            capture_output=True,
        )  # fmt: skip
        assert sniff_audio(path.read_bytes()) == ext


def test_remux_webm_adds_duration(tmp_path, live_webm):
    path = tmp_path / "live.webm"
    shutil.copyfile(live_webm, path)
    with pytest.raises(AudioError):
        probe_duration(path)  # MediaRecorder-style: no Duration element
    remux_webm(path)
    assert probe_duration(path) == pytest.approx(2.0, abs=0.1)
    assert [p.name for p in tmp_path.iterdir()] == ["live.webm"]  # no temp left


def test_remux_skips_other_containers(tmp_path, monkeypatch):
    from diction_diary.transcribe import audio

    calls = []
    monkeypatch.setattr(audio, "_run", lambda *a: calls.append(a))
    remux_webm(tmp_path / "a.mp4")
    assert calls == []


def test_remux_failure_keeps_original(tmp_path):
    path = tmp_path / "bad.webm"
    path.write_bytes(b"not audio")
    with pytest.raises(AudioError):
        remux_webm(path)
    assert path.read_bytes() == b"not audio"
    assert [p.name for p in tmp_path.iterdir()] == ["bad.webm"]


def test_remux_uses_the_ffmpeg_timeout(tmp_path, monkeypatch):
    from diction_diary.transcribe import audio

    seen = {}

    def hung(cmd, **kw):
        seen.update(kw)
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(audio.subprocess, "run", hung)
    with pytest.raises(AudioError, match="timed out"):
        remux_webm(tmp_path / "a.webm")
    assert seen["timeout"] == audio.FFMPEG_TIMEOUT_S
