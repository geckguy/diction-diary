import pytest

from diction_diary.api import handlers
from diction_diary.api.handlers import ApiError
from diction_diary.app import AppDeps
from diction_diary.coach.claude_code import ClaudeCodeProvider
from diction_diary.coach.fake import FakeCoachProvider
from diction_diary.config import EFFORTS, Config
from diction_diary.settings import Settings, SettingsError, SettingsService


def fake_runner(*args, **kwargs):
    raise AssertionError("build_command must not run anything")


@pytest.fixture
def config():
    return Config()


@pytest.fixture
def svc(repo, config):
    return SettingsService(repo, config)


def test_defaults_come_from_config(svc):
    assert svc.get().model == "opus" and svc.get().max_record_seconds == 180
    assert svc.get() == Settings(
        model="opus",
        effort="medium",
        prep_seconds=300,
        min_record_seconds=60,
        target_record_seconds=120,
        max_record_seconds=180,
        short_warning_seconds=20,
    )


def test_update_persists_across_instances(repo, config):
    SettingsService(repo, config).update({"effort": "high"})
    assert SettingsService(repo, config).get().effort == "high"


def test_update_applies_to_coach_live(svc):
    coach = ClaudeCodeProvider(runner=fake_runner)
    svc.apply_to(coach)
    svc.update({"model": "sonnet", "effort": "low"})
    cmd = coach.build_command({})
    assert cmd[cmd.index("--model") + 1] == "sonnet"
    assert cmd[cmd.index("--effort") + 1] == "low"


def test_apply_to_sets_stored_values(repo, config):
    SettingsService(repo, config).update({"model": "haiku", "effort": "max"})
    coach = ClaudeCodeProvider(runner=fake_runner)
    SettingsService(repo, config).apply_to(coach)
    assert (coach.model, coach.effort) == ("haiku", "max")


@pytest.mark.parametrize(
    "patch,field",
    [
        ({"max_record_seconds": 100}, "max_record_seconds"),  # < target 120
        ({"effort": "huge"}, "effort"),
        ({"prep_seconds": True}, "prep_seconds"),  # a bool is not an int
        ({"prep_seconds": "120"}, "prep_seconds"),
        ({"model": "gpt"}, "model"),
        ({"prep_seconds": 901}, "prep_seconds"),  # out of range
        ({"short_warning_seconds": 90}, "short_warning_seconds"),  # > min 60
        ({"target_record_seconds": 190}, "target_record_seconds"),  # > max 180
        ({"min_record_seconds": 130}, "min_record_seconds"),  # > target 120
    ],
)
def test_invalid_rejected_and_nothing_stored(svc, patch, field):
    with pytest.raises(SettingsError) as e:
        svc.update({"effort": "low", **patch})
    assert e.value.code == "invalid_setting"
    assert e.value.field == field and svc.get().effort == "medium"


def test_cross_field_check_uses_the_merged_values(svc):
    svc.update({"min_record_seconds": 30, "short_warning_seconds": 10})
    s = svc.update({"target_record_seconds": 40, "max_record_seconds": 50})
    assert (s.min_record_seconds, s.target_record_seconds) == (30, 40)


def test_stored_values_that_contradict_a_later_config(repo):
    # Rows stored under an older config.toml: a custom model, and a max that fit then.
    repo.put_settings(
        {"model": "custom", "max_record_seconds": 130, "short_warning_seconds": 30}
    )
    svc = SettingsService(
        repo, Config(min_record_seconds=150, target_record_seconds=160)
    )
    s = svc.get()
    assert s.model == "opus"  # no longer a choice: config's model
    # The whole recording-length group falls back to config, so it holds together.
    assert (
        s.min_record_seconds,
        s.target_record_seconds,
        s.max_record_seconds,
        s.short_warning_seconds,
    ) == (150, 160, 180, 20)
    assert svc.update({"model": "sonnet"}).model == "sonnet"
    # A length edit sticks: the stale stored lengths don't pull it back.
    svc.update({"min_record_seconds": 100})
    assert svc.get().min_record_seconds == 100


def test_unknown_key(svc):
    with pytest.raises(SettingsError) as e:
        svc.update({"effort": "low", "color": 1})
    assert (e.value.code, e.value.field) == ("unknown_setting", "color")
    assert svc.get().effort == "medium"


def test_fixed_keys_are_unknown(svc):
    with pytest.raises(SettingsError) as e:
        svc.update({"provider": "claude_code"})
    assert (e.value.code, e.value.field) == ("unknown_setting", "provider")


def test_failed_update_leaves_coach_alone(svc):
    coach = ClaudeCodeProvider(runner=fake_runner)
    svc.apply_to(coach)
    with pytest.raises(SettingsError):
        svc.update({"model": "sonnet", "effort": "huge"})
    assert (coach.model, coach.effort) == ("opus", "medium")


def _deps(repo, config):
    return AppDeps(
        config=config,
        repo=repo,
        clock=lambda: None,
        settings=SettingsService(repo, config),
    )


def test_stored_config_model_outside_choices_still_valid(repo):
    config = Config(model="claude-opus-5-5")
    deps = _deps(repo, config)
    body = handlers.get_settings(deps)
    assert body["settings"]["model"] == "claude-opus-5-5"
    assert body["choices"]["model"] == ["opus", "sonnet", "haiku", "claude-opus-5-5"]
    deps.settings.update({"model": "sonnet"})
    assert deps.settings.update({"model": "claude-opus-5-5"}).model == "claude-opus-5-5"


def test_get_settings_payload(repo, config):
    assert handlers.get_settings(_deps(repo, config)) == {
        "settings": {
            "model": "opus",
            "effort": "medium",
            "prep_seconds": 300,
            "min_record_seconds": 60,
            "target_record_seconds": 120,
            "max_record_seconds": 180,
            "short_warning_seconds": 20,
        },
        "fixed": {"provider": "claude_code", "transcriber": "crisper_turbo"},
        "choices": {
            "model": ["opus", "sonnet", "haiku"],
            "effort": ["low", "medium", "high", "xhigh", "max"],
        },
    }
    assert list(EFFORTS) == ["low", "medium", "high", "xhigh", "max"]


def test_put_settings_handler(repo, config):
    deps = _deps(repo, config)
    body = handlers.put_settings(deps, '{"prep_seconds": 60}')
    assert body["settings"]["prep_seconds"] == 60
    assert body == handlers.get_settings(deps)


@pytest.mark.parametrize("raw", ["{nope", "[1]"])
def test_put_settings_bad_json(repo, config, raw):
    with pytest.raises(ApiError) as e:
        handlers.put_settings(_deps(repo, config), raw)
    assert (e.value.status, e.value.code, e.value.field) == (400, "bad_json", None)


def test_fake_coach_gets_settings_without_error(svc):
    coach = FakeCoachProvider()
    svc.apply_to(coach)
    assert coach.model == "fake"  # dev-fakes sessions record the fake's own model
    svc.update({"effort": "high", "model": "sonnet"})
    assert not hasattr(coach, "effort")
    assert coach.model == "fake"
