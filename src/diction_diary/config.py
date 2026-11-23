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
    return replace(Config(), **overrides)
