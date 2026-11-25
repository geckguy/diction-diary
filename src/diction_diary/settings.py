"""Settings the UI can edit. Stored values (SQLite) override config.toml.

`provider` and `transcriber` are not editable here: each has one real choice,
and switching the transcriber means reloading the model, so they stay in
config.toml and need a restart. `model` and `effort` apply live: apply_to()
sets them on the coach, which reads them for each review.
"""

import threading
from dataclasses import asdict, dataclass, fields, replace

from diction_diary.config import EFFORTS, Config
from diction_diary.store.repo import Repo

MODEL_CHOICES = ("opus", "sonnet", "haiku")

# key -> (lowest, highest) for the int settings
_INT_RANGES = {
    "prep_seconds": (0, 900),  # 0 hides Prep
    "min_record_seconds": (10, 600),
    "target_record_seconds": (10, 600),
    "max_record_seconds": (30, 600),
    "short_warning_seconds": (5, 600),  # also at most min_record_seconds
}


_LENGTH_KEYS = (
    "min_record_seconds",
    "target_record_seconds",
    "max_record_seconds",
    "short_warning_seconds",
)


def _lengths_fit(s: dict) -> bool:
    """short warning <= min <= target <= max."""
    return (
        s["short_warning_seconds"]
        <= s["min_record_seconds"]
        <= s["target_record_seconds"]
        <= s["max_record_seconds"]
    )


@dataclass(frozen=True)
class Settings:
    model: str
    effort: str
    prep_seconds: int
    min_record_seconds: int
    target_record_seconds: int
    max_record_seconds: int
    short_warning_seconds: int


KEYS = tuple(f.name for f in fields(Settings))


class SettingsError(Exception):
    """`code` is "unknown_setting" or "invalid_setting"; `field` names the key."""

    def __init__(self, code: str, field: str) -> None:
        super().__init__(f"{code}: {field}")
        self.code = code
        self.field = field


class SettingsService:
    def __init__(self, repo: Repo, config: Config) -> None:
        self.repo = repo
        self.config = config
        self._coach = None
        self._lock = threading.Lock()

    def model_choices(self) -> tuple[str, ...]:
        """MODEL_CHOICES, plus config.model when config.toml names another model."""
        if self.config.model in MODEL_CHOICES:
            return MODEL_CHOICES
        return (*MODEL_CHOICES, self.config.model)

    def get(self) -> Settings:
        """Config, overridden by the stored values that still hold under it.

        config.toml can change after a value was stored. A stored value that is
        no longer valid on its own is dropped. If the stored recording lengths no
        longer fit together with config's, the whole group comes from config:
        dropping one key can leave another conflict behind.
        """
        base = {k: getattr(self.config, k) for k in KEYS}
        stored = {
            k: v
            for k, v in self.repo.get_settings().items()
            if k in base and self._valid_value(k, v)
        }
        merged = {**base, **stored}
        if not _lengths_fit(merged):
            merged.update({k: base[k] for k in _LENGTH_KEYS})
        return Settings(**merged)

    def update(self, patch: dict) -> Settings:
        """Validate the whole patch, then store it, then apply it to the coach.

        Raises SettingsError and stores nothing when any key is bad. A patch
        that sets any recording length stores the whole length group, so the
        stored group always fits together and get() never discards the edit.
        """
        with self._lock:
            merged = self._validate(self.get(), patch)
            store = dict(patch)
            if any(k in patch for k in _LENGTH_KEYS):
                store.update({k: getattr(merged, k) for k in _LENGTH_KEYS})
            self.repo.put_settings(store)
            if self._coach is not None:
                self.apply_to(self._coach)
            return merged

    def apply_to(self, coach) -> None:
        """Set coach.model and coach.effort (where it has them); remember the
        coach so later updates reach it too. A coach with `takes_settings =
        False` (the fake) is left alone, so it keeps reporting its own model."""
        if not getattr(coach, "takes_settings", True):
            return
        self._coach = coach
        s = self.get()
        for key in ("model", "effort"):
            if hasattr(coach, key):
                setattr(coach, key, getattr(s, key))

    def _validate(self, current: Settings, patch: dict) -> Settings:
        for key in patch:
            if key not in KEYS:
                raise SettingsError("unknown_setting", key)
        for key, value in patch.items():
            if not self._valid_value(key, value):
                raise SettingsError("invalid_setting", key)
        s = replace(current, **patch)

        def blame(first: str, second: str) -> str:
            """The key a cross-field failure names: one the patch set, if any."""
            return second if second in patch else first

        if s.min_record_seconds > s.target_record_seconds:
            raise SettingsError(
                "invalid_setting", blame("target_record_seconds", "min_record_seconds")
            )
        if s.target_record_seconds > s.max_record_seconds:
            raise SettingsError(
                "invalid_setting", blame("target_record_seconds", "max_record_seconds")
            )
        if s.short_warning_seconds > s.min_record_seconds:
            raise SettingsError(
                "invalid_setting",
                blame("min_record_seconds", "short_warning_seconds"),
            )
        return s

    def _valid_value(self, key: str, value: object) -> bool:
        if key == "model":
            return isinstance(value, str) and value in self.model_choices()
        if key == "effort":
            return isinstance(value, str) and value in EFFORTS
        lo, hi = _INT_RANGES[key]
        return type(value) is int and lo <= value <= hi


def settings_payload(svc: SettingsService) -> dict:
    """The body of GET /api/settings and of a successful PUT."""
    return {
        "settings": asdict(svc.get()),
        "fixed": {
            "provider": svc.config.provider,
            "transcriber": svc.config.transcriber,
        },
        "choices": {"model": list(svc.model_choices()), "effort": list(EFFORTS)},
    }
