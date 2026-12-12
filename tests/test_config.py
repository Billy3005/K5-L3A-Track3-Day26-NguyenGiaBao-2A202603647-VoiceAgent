from __future__ import annotations

import pytest

from voice_agent.config import ConfigError, load_config, mask_secret


def test_defaults_only_need_openai_key(base_env):
    cfg = load_config(base_env)
    cfg.validate()
    assert cfg.required_providers() == {"openai"}
    assert cfg.language == "vi"
    assert cfg.model_for("llm") == "gpt-4.1-mini"


def test_missing_key_for_selected_provider_is_reported(base_env):
    env = {**base_env, "LLM_PROVIDER": "anthropic"}
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        load_config(env).validate()


def test_placeholder_key_counts_as_missing(base_env):
    env = {**base_env, "OPENAI_API_KEY": "sk-replace_me"}
    with pytest.raises(ConfigError, match="OPENAI_API_KEY"):
        load_config(env).validate()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LLM_TEMPERATURE", "5"),
        ("TTS_SPEED", "0"),
        ("VAD_STOP_SECS", "10"),
        ("VAD_CONFIDENCE", "1.5"),
        ("LLM_PROVIDER", "unknown"),
        ("STT_PROVIDER", "whisper-local"),
    ],
)
def test_out_of_range_or_unknown_values_rejected(base_env, name, value):
    with pytest.raises(ConfigError, match=name):
        load_config({**base_env, name: value}).validate()


def test_non_numeric_value_is_a_config_error(base_env):
    with pytest.raises(ConfigError, match="LLM_MAX_TOKENS"):
        load_config({**base_env, "LLM_MAX_TOKENS": "nhiều"})


def test_all_errors_reported_together(base_env):
    env = {**base_env, "LLM_TEMPERATURE": "9", "TTS_SPEED": "9"}
    with pytest.raises(ConfigError) as exc:
        load_config(env).validate()
    assert "LLM_TEMPERATURE" in str(exc.value) and "TTS_SPEED" in str(exc.value)


def test_cartesia_requires_uuid_voice(base_env):
    env = {
        **base_env,
        "TTS_PROVIDER": "cartesia",
        "CARTESIA_API_KEY": "ck-xyz",
        "TTS_VOICE": "coral",
    }
    with pytest.raises(ConfigError, match="UUID"):
        load_config(env).validate()


@pytest.mark.parametrize(("raw", "expected"), [("false", False), ("0", False), ("true", True)])
def test_interruptions_flag(base_env, raw, expected):
    assert load_config({**base_env, "ALLOW_INTERRUPTIONS": raw}).allow_interruptions is expected


def test_summary_never_leaks_api_key(base_env):
    cfg = load_config(base_env)
    rendered = repr(cfg) + str(cfg.summary())
    assert base_env["OPENAI_API_KEY"] not in rendered
    assert mask_secret("sk-replace_me") == "<chưa đặt>"


def test_user_turn_stop_timeout(base_env):
    assert load_config(base_env).user_turn_stop_timeout == 5.0
    assert load_config({**base_env, "USER_TURN_STOP_TIMEOUT": "2"}).user_turn_stop_timeout == 2.0
    with pytest.raises(ConfigError, match="USER_TURN_STOP_TIMEOUT"):
        load_config({**base_env, "USER_TURN_STOP_TIMEOUT": "0.1"}).validate()


def test_renewal_tool_flag_controls_prompt():
    from voice_agent.prompts import build_system_prompt

    on = load_config({"OPENAI_API_KEY": "sk-test-123456"})
    off = load_config({"OPENAI_API_KEY": "sk-test-123456", "RENEWAL_TOOL": "false"})
    assert on.renewal_tool is True and off.renewal_tool is False
    assert "check_card_renewal" in build_system_prompt(on)
    assert "check_card_renewal" not in build_system_prompt(off)
