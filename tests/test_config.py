from __future__ import annotations

import os
from decimal import Decimal
from unittest.mock import patch

import pytest

from bot.config import Settings


def test_settings_parsing():
    env = {
        "TELEGRAM_BOT_TOKEN": "123:ABC",
        "ADMIN_USER_ID": "111",
        "ADMIN_CHAT_ID": "222",
        "GROUP_CHAT_ID": "-100999888",
        "BOT_NAMES": "Ista, Иста, Bot",
        "OPENAI_API_KEY": "sk-mock",
        "POSTGRES_PASSWORD": "secret_pass",
        "NEO4J_PASSWORD": "neo_pass",
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings()
        assert settings.telegram_bot_token == "123:ABC"
        assert settings.admin_user_id == 111
        assert settings.admin_chat_id == 222
        assert settings.group_chat_id == -100999888
        assert settings.bot_name_list == ["Ista", "Иста", "Bot"]
        assert "postgresql+asyncpg://" in settings.postgres_dsn
        assert "postgresql+psycopg://" in settings.postgres_dsn_sync


def test_bot_timezone_defaults_to_moscow():
    with patch.dict(os.environ, {}, clear=True):
        settings = Settings(_env_file=None)
    assert settings.bot_timezone == "Europe/Moscow"


def test_bot_timezone_from_env():
    env = {"BOT_TIMEZONE": "Asia/Tokyo"}
    with patch.dict(os.environ, env, clear=True):
        settings = Settings(_env_file=None)
    assert settings.bot_timezone == "Asia/Tokyo"


def test_invalid_bot_timezone_fails_fast():
    env = {
        "TELEGRAM_BOT_TOKEN": "123:ABC",
        "OPENAI_API_KEY": "sk-mock",
        "POSTGRES_PASSWORD": "pg",
        "NEO4J_PASSWORD": "neo",
        "BOT_TIMEZONE": "Mars/Olympus",
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings(_env_file=None)
    with pytest.raises(ValueError, match="BOT_TIMEZONE"):
        settings.validate_for_bot_runtime()


def test_telegram_proxy_defaults_to_direct_connection():
    with patch.dict(os.environ, {}, clear=True):
        settings = Settings(_env_file=None)
    assert settings.telegram_proxy_url == ""


def test_openai_response_max_tokens_default():
    with patch.dict(os.environ, {}, clear=True):
        settings = Settings(_env_file=None)
    assert settings.openai_response_max_tokens == 1500


def test_telegram_proxy_url_from_env():
    env = {"TELEGRAM_PROXY_URL": "http://user:pass@127.0.0.1:3128"}
    with patch.dict(os.environ, env, clear=True):
        settings = Settings(_env_file=None)
    assert settings.telegram_proxy_url == "http://user:pass@127.0.0.1:3128"


def test_supported_proxy_schemes_pass_validation():
    env = {
        "TELEGRAM_BOT_TOKEN": "123:ABC",
        "OPENAI_API_KEY": "sk-mock",
        "POSTGRES_PASSWORD": "pg",
        "NEO4J_PASSWORD": "neo",
        "TELEGRAM_PROXY_URL": "socks5://127.0.0.1:1080",
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings(_env_file=None)
    settings.validate_for_bot_runtime()


def test_unsupported_proxy_scheme_fails_fast():
    env = {
        "TELEGRAM_BOT_TOKEN": "123:ABC",
        "OPENAI_API_KEY": "sk-mock",
        "POSTGRES_PASSWORD": "pg",
        "NEO4J_PASSWORD": "neo",
        "TELEGRAM_PROXY_URL": "https://proxy.example:3128",
    }
    with patch.dict(os.environ, env, clear=True):
        settings = Settings(_env_file=None)
    with pytest.raises(ValueError, match="unsupported scheme"):
        settings.validate_for_bot_runtime()


def test_id_fields_accept_none_and_convert_objects():
    settings = Settings(
        _env_file=None,
        admin_user_id=None,
        admin_chat_id=Decimal("42"),
        group_chat_id=" 1,000 ",
    )
    assert settings.admin_user_id == 0
    assert settings.admin_chat_id == 42
    assert settings.group_chat_id == 1000


def test_get_persona_prompt_reads_configured_file(tmp_path):
    prompt_file = tmp_path / "persona.txt"
    prompt_file.write_text("Custom persona prompt", encoding="utf-8")
    settings = Settings(
        _env_file=None,
        bot_persona_prompt_file=str(prompt_file),
        bot_persona_system_prompt="Fallback prompt",
    )
    assert settings.get_persona_prompt() == "Custom persona prompt"


def test_get_persona_prompt_falls_back_when_file_missing(tmp_path):
    settings = Settings(
        _env_file=None,
        bot_persona_prompt_file=str(tmp_path / "missing.txt"),
        bot_persona_system_prompt="Fallback prompt",
    )
    assert settings.get_persona_prompt() == "Fallback prompt"


def test_json_logging_exception_serialization():
    """Verify that exceptions are serialized without TypeError in JSON mode."""
    import structlog

    from bot.log import setup_logging

    setup_logging(debug=False)
    logger = structlog.get_logger("test_json")
    try:
        raise ValueError("test exception for json serialization")
    except ValueError:
        # Must not raise TypeError: Object of type type is not JSON serializable
        logger.exception("An error occurred")
