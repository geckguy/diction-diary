"""A canned, always-ready transcriber for --dev-fakes and tests."""

import copy
from collections.abc import Callable
from pathlib import Path

from diction_diary.models import ModelStatus, Transcript, Word

WORD_SPACING_S = 0.3
WORD_LENGTH_S = 0.25

# Written in the real transcriber's conventions: punctuation and capitals kept,
# fillers as [UM]/[UH], a non-speech [breath], a cut-off "th-" and a repeat.
_FAKE_TEXT = (
    "[UM] So I think the best trip I ever took was to the mountains. "
    "It was, like, really quiet up there, and [UH] we walked for hours "
    "every day. [breath] I I think th- the thing I remember most is the "
    "light in the morning. It was, like, gold on the snow, and nobody "
    "said anything. [UM] I would go back tomorrow."
)


def fake_transcript() -> Transcript:
    words = [
        Word(
            i,
            text,
            round(i * WORD_SPACING_S, 3),
            round(i * WORD_SPACING_S + WORD_LENGTH_S, 3),
            None,
        )
        for i, text in enumerate(_FAKE_TEXT.split())
    ]
    return Transcript(" ".join(w.text for w in words), words, "en")


class FakeTranscriber:
    name = "fake"

    def __init__(self, transcript: Transcript | None = None) -> None:
        self._transcript = transcript if transcript is not None else fake_transcript()

    def status(self) -> ModelStatus:
        return ModelStatus("ready")

    def is_ready(self) -> bool:
        return True

    def ensure_model(
        self, progress: Callable[[float | None], None] | None = None
    ) -> None:
        return None

    def transcribe(self, wav: Path) -> Transcript:
        return copy.deepcopy(self._transcript)
