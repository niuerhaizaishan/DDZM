import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import repository as repository_module
from dzmm_bot.core.api_models import (
    CreateRandomEventSceneRequest,
    RandomEventSettingsResponse,
    SetRandomEventSettingsRequest,
    UpdateRandomEventSceneRequest,
)
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, RandomEventSettingsRecord


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return CoreRepository(sessionmaker(engine, expire_on_commit=False))


def _settings_payload(**overrides):
    payload = {
        "schedule_times": ["10:00"],
        "signup_notice_template": "可选身份：{可选身份}",
        "signup_timeout_minutes": 15,
        "reminder_interval_minutes": 5,
        "signup_allowed_commands": ["/加入", "/退出"],
        "in_progress_allowed_commands": ["/退出"],
        "blocked_message": "当前有随机事件发生。",
    }
    payload.update(overrides)
    return payload


def _scene_payload(**overrides):
    payload = {
        "name": "茶水间",
        "signup_text": "来参加随机事件。",
        "events": [{"name": "咖啡事故", "opening_text": "咖啡洒了。"}],
        "reward": 30,
        "target_rounds": 15,
        "seats": [{"role": "员工", "capacity": 2}],
    }
    payload.update(overrides)
    return payload


def test_random_event_fixed_rule_defaults_are_15_rounds_and_30_coins():
    assert repository_module._DEFAULT_RANDOM_EVENT_SUBMISSION_TARGET_ROUNDS == 15
    assert repository_module._DEFAULT_RANDOM_EVENT_SUBMISSION_EVENT_REWARD == 30
    assert repository_module._DEFAULT_RANDOM_EVENT_GLOBAL_COMPLETION_REWARD == 30

    table = RandomEventSettingsRecord.__table__.c
    assert table.submission_default_target_rounds.default.arg == 15
    assert str(table.submission_default_target_rounds.server_default.arg) == "15"
    assert table.submission_default_event_reward.default.arg == 30
    assert str(table.submission_default_event_reward.server_default.arg) == "30"
    assert table.global_completion_reward.default.arg == 30
    assert str(table.global_completion_reward.server_default.arg) == "30"

    fields = RandomEventSettingsResponse.model_fields
    assert fields["submission_default_target_rounds"].default == 15
    assert fields["submission_default_event_reward"].default == 30
    assert fields["global_completion_reward"].default == 30


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    (
        ("submission_default_target_rounds", 20),
        ("submission_default_event_reward", 6),
        ("global_completion_reward", 6),
    ),
)
def test_random_event_settings_api_rejects_non_fixed_rules(field, invalid_value):
    with pytest.raises(ValidationError):
        SetRandomEventSettingsRequest(
            **_settings_payload(**{field: invalid_value})
        )


def test_random_event_settings_api_accepts_fixed_rules():
    request = SetRandomEventSettingsRequest(
        **_settings_payload(
            submission_default_target_rounds=15,
            submission_default_event_reward=30,
            global_completion_reward=30,
        )
    )

    assert request.submission_default_target_rounds == 15
    assert request.submission_default_event_reward == 30
    assert request.global_completion_reward == 30


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    (("reward", 29), ("target_rounds", 20)),
)
def test_random_event_scene_api_rejects_non_fixed_rules(field, invalid_value):
    with pytest.raises(ValidationError):
        CreateRandomEventSceneRequest(
            **_scene_payload(**{field: invalid_value})
        )


def test_random_event_scene_create_and_update_accept_fixed_rules():
    created = CreateRandomEventSceneRequest(**_scene_payload())
    updated = UpdateRandomEventSceneRequest(**_scene_payload(), enabled=True)

    assert (created.target_rounds, created.reward) == (15, 30)
    assert (updated.target_rounds, updated.reward) == (15, 30)


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    (
        ("submission_default_target_rounds", 20),
        ("submission_default_event_reward", 15),
        ("global_completion_reward", 15),
    ),
)
def test_random_event_settings_repository_rejects_non_fixed_rules(
    repository, field, invalid_value
):
    settings = repository.get_random_event_settings()

    with pytest.raises(ValueError, match="固定为"):
        repository.set_random_event_settings(
            settings.schedule_times,
            settings.signup_notice_template,
            settings.signup_timeout_minutes,
            settings.reminder_interval_minutes,
            **{field: invalid_value},
        )
