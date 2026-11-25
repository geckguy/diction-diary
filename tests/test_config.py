from pathlib import Path

import pytest

from diction_diary.config import ConfigError, load_config


def test_defaults_when_no_file():
    c = load_config(None)
    assert (c.host, c.port) == ("127.0.0.1", 8765)
    assert (c.data_dir, c.web_dir) == (Path("data"), Path("web/build"))
    assert (c.transcriber, c.provider, c.model) == (
        "crisper_turbo",
        "claude_code",
        "opus",
    )
    assert c.effort == "medium"
    assert (
        c.prep_seconds,
        c.min_record_seconds,
        c.target_record_seconds,
        c.max_record_seconds,
        c.short_warning_seconds,
        c.coach_timeout_seconds,
    ) == (300, 60, 120, 180, 20, 180)


def test_file_overrides(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('port = 9000\nmodel = "sonnet"\n')
    c = load_config(p)
    assert c.port == 9000 and c.model == "sonnet" and c.host == "127.0.0.1"


def test_invalid_effort_rejected(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('effort = "extreme"\n')
    with pytest.raises(ConfigError, match="effort"):
        load_config(p)


def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('colour = "red"\n')
    with pytest.raises(ConfigError, match="colour"):
        load_config(p)


def test_path_keys_from_file_are_paths(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('data_dir = "/tmp/dd"\n')
    assert load_config(p).data_dir == Path("/tmp/dd")


def test_wrong_type_rejected(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('port = "9000"\n')
    with pytest.raises(ConfigError, match="port"):
        load_config(p)


def test_example_config_matches_defaults():
    example = Path(__file__).parent.parent / "config.example.toml"
    assert load_config(example) == load_config(None)


def test_missing_file_is_config_error(tmp_path):
    with pytest.raises(ConfigError, match="nope.toml"):
        load_config(tmp_path / "nope.toml")


def test_bad_toml_is_config_error(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text("port = = 1\n")
    with pytest.raises(ConfigError, match="config.toml"):
        load_config(p)


def test_contradicting_lengths_rejected(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text("min_record_seconds = 200\ntarget_record_seconds = 120\n")
    with pytest.raises(ConfigError, match="fit together"):
        load_config(p)
