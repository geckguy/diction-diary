"""Application configuration loaded from an optional TOML file."""

import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path


class ConfigError(Exception):
    """Raised when a config file is missing, is not valid TOML, or has a bad key or value."""


@dataclass(frozen=True)
class Config:
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = Path("data")
    web_dir: Path = Path("web/build")
    transcriber: str = "crisper_turbo"
    provider: str = "claude_code"
    model: str = "opus"
    effort: str = "medium"
    prep_seconds: int = 300
    min_record_seconds: int = 60
    target_record_seconds: int = 120
    max_record_seconds: int = 180
    short_warning_seconds: int = 20
    coach_timeout_seconds: int = 180


_TOML_TYPES = {str: str, int: int, Path: str}

_EFFORTS = ("low", "medium", "high", "xhigh", "max")
EFFORTS = _EFFORTS

# key -> (lowest, highest) for the int settings the UI can edit
INT_RANGES = {
    "prep_seconds": (0, 900),  # 0 hides Prep
    "min_record_seconds": (10, 600),
    "target_record_seconds": (10, 600),
    "max_record_seconds": (30, 600),
    "short_warning_seconds": (5, 600),  # also at most min_record_seconds
}


def _check_lengths(c: Config) -> None:
    """Every ranged int is in range, and the recording lengths fit together."""
    for key, (lo, hi) in INT_RANGES.items():
        value = getattr(c, key)
        if not lo <= value <= hi:
            raise ConfigError(
                f"config key {key!r} must be from {lo} to {hi}; got {value}"
            )
    if not (
        c.short_warning_seconds
        <= c.min_record_seconds
        <= c.target_record_seconds
        <= c.max_record_seconds
    ):
        raise ConfigError(
            "config recording lengths must fit together: short_warning_seconds"
            " <= min_record_seconds <= target_record_seconds <= max_record_seconds;"
            f" got {c.short_warning_seconds}, {c.min_record_seconds},"
            f" {c.target_record_seconds}, {c.max_record_seconds}"
        )


def load_config(path: Path | None) -> Config:
    """Return the defaults, overridden by any keys set in the TOML file at `path`."""
    if path is None:
        return Config()
    try:
        with path.open("rb") as f:
            raw = tomllib.load(f)
    except OSError as e:
        raise ConfigError(f"cannot read config file {path}: {e.strerror}") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"config file {path} is not valid TOML: {e}") from e
    types = {f.name: f.type for f in fields(Config)}
    overrides = {}
    for key, value in raw.items():
        if key not in types:
            raise ConfigError(f"unknown config key: {key!r}")
        expected = _TOML_TYPES[types[key]]
        if isinstance(value, bool) or not isinstance(value, expected):
            raise ConfigError(f"config key {key!r} must be {expected.__name__}")
        if key == "effort" and value not in _EFFORTS:
            raise ConfigError(
                f"config key 'effort' must be one of {', '.join(_EFFORTS)}; got {value!r}"
            )
        overrides[key] = Path(value) if types[key] is Path else value
    config = replace(Config(), **overrides)
    _check_lengths(config)
    return config
