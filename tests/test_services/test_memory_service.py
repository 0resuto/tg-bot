from __future__ import annotations

from datetime import datetime

import pytest

from bot.models import ChatMessage, MemoryFact, MemoryUnavailableError
from bot.services.memory_service import MemoryService
from tests.conftest import MockMemoryBackend


@pytest.fixture
def memory_service():
    backend = MockMemoryBackend()
    return MemoryService(
        memory=backend,
        search_limit_quick=5,
        search_limit_deep=15,
    )


async def test_ingest_messages(memory_service):
    msg = ChatMessage(
        chat_id=1,
        user_id=10,
        text="hello",
        timestamp=datetime.now(),
        message_id=100,
        display_name="Alice",
        reply_to_message_id=None,
    )
    await memory_service.ingest_messages(1, 10, [msg])
    assert len(memory_service.memory.episodes) == 1
    assert "hello" in memory_service.memory.episodes[0]["text"]


async def test_ingest_messages_skips_pure_noise(memory_service):
    noise_msg1 = ChatMessage(
        chat_id=1,
        user_id=10,
        text="[Sticker 👍]",
        timestamp=datetime.now(),
        message_id=101,
        display_name="Alice",
    )
    noise_msg2 = ChatMessage(
        chat_id=1,
        user_id=10,
        text="ахаха",
        timestamp=datetime.now(),
        message_id=102,
        display_name="Alice",
    )
    await memory_service.ingest_messages(1, 10, [noise_msg1, noise_msg2])
    # Entire batch dropped, no episode created
    assert len(memory_service.memory.episodes) == 0


async def test_get_quick_facts(memory_service):
    facts1 = await memory_service.get_quick_facts("Alice", 1)
    assert len(facts1) == 1
    assert facts1[0].fact_text == "likes coffee"

    # Add a new fact to backend
    memory_service.memory.facts.append(MemoryFact(fact_text="owns a cat", subject_name="Alice"))

    # Immediately fetched without stale cache delay
    facts2 = await memory_service.get_quick_facts("Alice", 1)
    assert len(facts2) == 2
    assert {f.fact_text for f in facts2} == {"likes coffee", "owns a cat"}


async def test_search_memories(memory_service):
    facts = await memory_service.search_memories("coffee", 1)
    assert len(facts) == 1
    assert facts[0].fact_text == "likes coffee"


async def test_memory_backend_failure_raises_unavailable():
    class FailingBackend:
        async def search_quick(self, *args, **kwargs):
            raise RuntimeError("neo4j down")

        async def search_deep(self, *args, **kwargs):
            raise RuntimeError("neo4j down")

    svc = MemoryService(memory=FailingBackend())  # type: ignore[arg-type]

    with pytest.raises(MemoryUnavailableError):
        await svc.get_quick_facts("Alice", 1)
    with pytest.raises(MemoryUnavailableError):
        await svc.search_memories("coffee", 1)


async def test_search_memories_forwards_time_window():
    captured = {}

    class CaptureBackend:
        async def search_deep(self, query, group_id, *, limit=15, valid_at_range=None):
            captured["query"] = query
            captured["group_id"] = group_id
            captured["valid_at_range"] = valid_at_range
            return []

    svc = MemoryService(memory=CaptureBackend())  # type: ignore[arg-type]
    window = (datetime(2026, 9, 28), datetime(2026, 10, 5))

    await svc.search_memories("coffee", -100, valid_at_range=window)

    assert captured["query"] == "coffee"
    assert captured["group_id"] == "-100"
    assert captured["valid_at_range"] == window


async def test_ingest_messages_noop_for_empty_batch(memory_service):
    await memory_service.ingest_messages(1, 10, [])
    assert memory_service.memory.episodes == []


async def test_ingest_messages_swallows_backend_error():
    class FailingIngestBackend:
        async def ingest_episode(self, *args, **kwargs):
            raise RuntimeError("graph down")

    svc = MemoryService(memory=FailingIngestBackend())  # type: ignore[arg-type]
    msg = ChatMessage(
        chat_id=1,
        user_id=10,
        text="Alice moved to a new office downtown",
        timestamp=datetime.now(),
        message_id=200,
        display_name="Alice",
    )
    await svc.ingest_messages(1, 10, [msg])


async def test_get_stats_returns_empty_stats_on_backend_error():
    class FailingStatsBackend:
        async def get_stats(self, *args, **kwargs):
            raise RuntimeError("neo4j down")

    svc = MemoryService(memory=FailingStatsBackend())  # type: ignore[arg-type]
    stats = await svc.get_stats(1)
    assert stats.total_entities == 0
    assert stats.total_relations == 0
    assert stats.total_episodes == 0
    assert stats.last_ingestion_at is None
