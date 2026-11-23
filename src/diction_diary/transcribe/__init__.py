"""Transcription: audio normalisation and transcriber adapters.

Importing this package never imports torch or the model packages; the real
adapter imports them inside `ensure_model`.
"""

from diction_diary.transcribe.audio import (
    AudioError,
    probe_duration,
    remux_webm,
    sniff_audio,
    to_wav,
)
from diction_diary.transcribe.base import (
    Transcriber,
    TranscriberError,
    make_transcriber,
)
from diction_diary.transcribe.fake import FakeTranscriber, fake_transcript

__all__ = [
    "AudioError",
    "FakeTranscriber",
    "Transcriber",
    "TranscriberError",
    "fake_transcript",
    "make_transcriber",
    "probe_duration",
    "remux_webm",
    "sniff_audio",
    "to_wav",
]
