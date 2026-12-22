"""Smoke tests for the application entrypoint wiring."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.app import build_bot_session, main
from bot.models import ChatMessage

VALID_ENV = {
    "TELEGRAM_BOT_TOKEN": "123:ABC",
    "OPENAI_API_KEY": "sk-test",
    "POSTGRES_PASSWORD": "pg-pass",
    "NEO4J_PASSWORD": "neo-pass",
    "GROUP_CHAT_ID": "-100123",
    "ADMIN_USER_ID": "42",
}


@contextmanager
def patched_io() -> Iterator[tuple[MagicMock, MagicMock, MagicMock]]:
    """Patch external I/O used by main(); yield (bot_cls, dispatcher_factory, redis)."""
    engine = MagicMock()
    engine.dispose = AsyncMock()
    redis_client = MagicMock()
    redis_client.aclose = AsyncMock()

    with (
        patch("bot.app.create_async_engine_instance", return_value=engine),
        patch("bot.app.create_session_factory"),
        patch("bot.app.create_redis_client", return_value=redis_client),
        patch("bot.app.GraphitiMemoryBackend") as memory_backend_cls,
        patch("bot.app.OpenAILLMProvider") as llm_cls,
        patch("bot.app.Bot") as bot_cls,
        patch("bot.app.create_dispatcher") as dispatcher_factory,
    ):
        llm_cls.return_value.close = AsyncMock()
        memory_backend_cls.return_value.close = AsyncMock()
        memory_backend_cls.return_value.ingest_episode = AsyncMock()
        bot_cls.return_value.get_me = AsyncMock(
            return_value=SimpleNamespace(id=999, username="test_bot")
        )
        bot_cls.return_value.session.close = AsyncMock()

        dp = dispatcher_factory.return_value
        hooks: dict[str, Any] = {}

        def _capture_startup() -> Any:
            def decorator(func: Any) -> Any:
                hooks["startup"] = func
                return func

            return decorator

        def _capture_shutdown() -> Any:
            def decorator(func: Any) -> Any:
                hooks["shutdown"] = func
                return func

            return decorator

        dp.startup.side_effect = _capture_startup
        dp.shutdown.side_effect = _capture_shutdown
        dp.start_polling = AsyncMock()
        dp.hooks = hooks
        dp.engine = engine
        dp.redis_client = redis_client
        dp.memory_backend_cls = memory_backend_cls
        dp.llm_cls = llm_cls
        dp.bot_cls = bot_cls

        yield bot_cls, dispatcher_factory, redis_client


@pytest.mark.asyncio
async def test_main_wires_services_and_starts_polling():
    """main() must assemble the full service graph and start polling."""
    with (
        patch.dict(os.environ, VALID_ENV, clear=True),
        patched_io() as (bot_cls, dispatcher_factory, redis_client),
    ):
        await main()

    dispatcher_factory.assert_called_once()
    settings = dispatcher_factory.call_args.args[0]
    services = dispatcher_factory.call_args.args[1]
    assert dispatcher_factory.call_args.args[2] is redis_client

    expected_services = {
        "memory_service",
        "response_service",
        "context_builder",
        "debouncer",
        "member_repo",
        "admin_notifier",
        "settings",
    }
    assert expected_services <= set(services)
    assert settings.group_chat_id == -100123

    bot_cls.assert_called_once()
    assert bot_cls.call_args.kwargs["session"] is None
    dispatcher_factory.return_value.start_polling.assert_awaited_once()


@pytest.mark.asyncio
async def test_main_passes_configured_proxy_to_bot_session():
    """TELEGRAM_PROXY_URL must be wired into the aiogram Bot session."""
    env = {**VALID_ENV, "TELEGRAM_PROXY_URL": "socks5://127.0.0.1:1080"}
    with (
        patch.dict(os.environ, env, clear=True),
        patched_io() as (bot_cls, _, _),
        patch("bot.app.build_bot_session") as build_session,
    ):
        await main()

    build_session.assert_called_once_with("socks5://127.0.0.1:1080")
    assert bot_cls.call_args.kwargs["session"] is build_session.return_value


def test_build_bot_session_returns_none_without_proxy():
    assert build_bot_session("") is None
    assert build_bot_session("   ") is None


def test_build_bot_session_strips_proxy_url():
    with patch("bot.app.AiohttpSession") as session_cls:
        session = build_bot_session("  socks5://127.0.0.1:1080  ")

    session_cls.assert_called_once_with(proxy="socks5://127.0.0.1:1080")
    assert session is session_cls.return_value


@pytest.mark.asyncio
async def test_main_exits_when_configuration_is_invalid():
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("bot.app.setup_logging"),
        pytest.raises(SystemExit) as exc_info,
    ):
        await main()

    assert exc_info.value.code == 1


@pytest.mark.asyncio
async def test_main_startup_and_shutdown_hooks_run_cleanup():
    env = {
        "TELEGRAM_BOT_TOKEN": "123:ABC",
        "OPENAI_API_KEY": "sk-test",
        "POSTGRES_PASSWORD": "pg-pass",
        "NEO4J_PASSWORD": "neo-pass",
    }
    with patch.dict(os.environ, env, clear=True), patched_io() as (bot_cls, dispatcher_factory, _):
        await main()

        dp = dispatcher_factory.return_value
        services = dispatcher_factory.call_args.args[1]
        bot = bot_cls.return_value
        assert "mention_detector" not in services

        await dp.hooks["startup"](bot)
        assert "mention_detector" in services
        detector = services["mention_detector"]
        assert detector.bot_user_id == 999
        assert detector.bot_username == "test_bot"
        bot.get_me.assert_awaited_once()

        await dp.hooks["shutdown"](bot)
        dp.engine.dispose.assert_awaited_once()
        dp.redis_client.aclose.assert_awaited_once()
        dp.memory_backend_cls.return_value.close.assert_awaited_once()
        dp.llm_cls.return_value.close.assert_awaited_once()
        bot.session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_main_shutdown_continues_after_cleanup_error():
    with patch.dict(os.environ, VALID_ENV, clear=True), patched_io() as (bot_cls, dp, _):
        await main()

        d = dp.return_value
        d.engine.dispose = AsyncMock(side_effect=RuntimeError("dispose failed"))
        bot = bot_cls.return_value
        await d.hooks["shutdown"](bot)

        d.engine.dispose.assert_awaited_once()
        d.redis_client.aclose.assert_awaited_once()
        d.memory_backend_cls.return_value.close.assert_awaited_once()
        d.llm_cls.return_value.close.assert_awaited_once()
        bot.session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_main_on_flush_callback_ingests_messages():
    with patch.dict(os.environ, VALID_ENV, clear=True), patched_io() as (_, dp, _):
        await main()

        services = dp.call_args.args[1]
        debouncer = services["debouncer"]
        message = ChatMessage(
            chat_id=-100123,
            user_id=42,
            text="Alice moved to a new office downtown",
            timestamp=datetime(2026, 9, 1, 12, 0, tzinfo=UTC),
            message_id=1,
            display_name="Alice",
        )
        await debouncer.on_flush(-100123, 42, [message])

        dp.return_value.memory_backend_cls.return_value.ingest_episode.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "polling_error",
    [KeyboardInterrupt(), RuntimeError("polling failed")],
)
async def test_main_handles_polling_interruptions(polling_error):
    with patch.dict(os.environ, VALID_ENV, clear=True), patched_io() as (_, dp, _):
        dp.return_value.start_polling = AsyncMock(side_effect=polling_error)
        await main()

        dp.return_value.start_polling.assert_awaited_once()
