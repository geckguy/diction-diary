"""The transcriber interface and the factory that picks one from config."""

from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Protocol

from diction_diary.config import Config, ConfigError
from diction_diary.models import ModelStatus, Transcript


class TranscriberError(Exception):
    """Raised when the model cannot be loaded, or is not loaded when needed."""


class Transcriber(Protocol):
    name: str

    def status(self) -> ModelStatus: ...

    def is_ready(self) -> bool: ...

    def ensure_model(
        self, progress: Callable[[float | None], None] | None = None
    ) -> None: ...

    def transcribe(self, wav: Path) -> Transcript: ...


# config.transcriber key -> (module, class). Modules are imported only when chosen.
ADAPTERS = {
    "crisper_turbo": (
        "diction_diary.transcribe.crisper_turbo",
        "CrisperTurboTranscriber",
    ),
}


def make_transcriber(config: Config) -> Transcriber:
    try:
        module, cls = ADAPTERS[config.transcriber]
    except KeyError:
        known = ", ".join(sorted(ADAPTERS))
        raise ConfigError(
            f"unknown transcriber {config.transcriber!r}; expected one of: {known}"
        ) from None
    return getattr(import_module(module), cls)()
