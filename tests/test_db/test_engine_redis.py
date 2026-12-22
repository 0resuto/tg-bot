"""Tests for database engine/session factory and Redis client helpers."""

from __future__ import annotations

import pytest

from bot.db.engine import create_async_engine_instance, create_session_factory
from bot.db.redis import create_redis_client


@pytest.mark.asyncio
async def test_create_async_engine_and_session_factory():
    engine = create_async_engine_instance("sqlite+aiosqlite:///:memory:")
    try:
        factory = create_session_factory(engine)
        assert factory.kw["expire_on_commit"] is False
        async with factory() as session:
            assert session.is_active
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_create_redis_client_decodes_responses():
    client = create_redis_client("redis://localhost:6379/0")
    try:
        assert client.connection_pool.connection_kwargs["decode_responses"] is True
    finally:
        await client.aclose()
