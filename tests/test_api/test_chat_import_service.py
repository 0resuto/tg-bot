"""Unit tests for ChatImportService background import lifecycle."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.api.dependencies import WebContainer
from bot.api.services.chat_import_service import ChatImportService
from bot.config import Settings

EXPORT_PAYLOAD = {
    "id": 123456,
    "name": "Test Group",
    "messages": [
        {
            "id": 1,
            "type": "message",
            "from": "Alice",
            "from_id": "user1",
            "text": "Deploying Neo4j cluster today",
        },
        {
            "id": 2,
            "type": "message",
            "from": "Bob",
            "from_id": "user2",
            "text": "Graphiti cluster is up and running",
        },
    ],
}

NOISE_ONLY_PAYLOAD = {
    "id": 123456,
    "name": "Test Group",
    "messages": [
        {
            "id": 1,
            "type": "message",
            "from": "Alice",
            "from_id": "user1",
            "text": "ok",
        },
    ],
}


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "group_chat_id": -100123,
        "openai_api_key": "sk-test",
        "neo4j_password": "neo-pass",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _container(settings: Settings) -> MagicMock:
    container = MagicMock(spec=WebContainer)
    container.settings = settings
    container.member_repo = None
    container.memory_backend = None
    return container


@pytest.mark.asyncio
async def test_generate_preview_applies_min_length_override():
    settings = _settings()
    service = ChatImportService(settings, _container(settings))

    preview = service.generate_preview(EXPORT_PAYLOAD, chat_id=555, min_length=100)

    assert service.noise_filter.min_length == 100
    assert preview["chat_id"] == 555
    assert preview["total_raw_messages"] == 2
    assert preview["meaningful_messages"] == 0
    assert preview["total_episodes"] == 0


@pytest.mark.asyncio
async def test_start_import_refuses_when_already_running():
    settings = _settings()
    service = ChatImportService(settings, _container(settings))
    service.status = "running"

    with pytest.raises(RuntimeError, match="already running"):
        await service.start_import(EXPORT_PAYLOAD, chat_id=555)


@pytest.mark.asyncio
async def test_run_import_syncs_members_and_ingests_episodes():
    settings = _settings()
    container = _container(settings)
    container.member_repo = MagicMock()
    container.memory_backend = MagicMock()
    container.memory_backend.ingest_episode = AsyncMock()
    service = ChatImportService(settings, container)

    pipeline = MagicMock()
    pipeline.sync_members = AsyncMock()
    with patch(
        "bot.api.services.chat_import_service.ImportPipeline", return_value=pipeline
    ) as pipeline_cls:
        status = await service.start_import(
            EXPORT_PAYLOAD,
            chat_id=555,
            gap_minutes=20,
            max_messages=15,
            delay=0.001,
            no_db=False,
            min_length=3,
        )
        assert status["status"] == "running"
        await service._task

    pipeline_cls.assert_called_once_with(
        member_repo=container.member_repo,
        memory_backend=container.memory_backend,
        settings=settings,
    )
    pipeline.sync_members.assert_awaited_once()
    assert container.memory_backend.ingest_episode.await_count == 1
    status = service.get_status()
    assert status["status"] == "completed"
    assert status["processed_episodes"] == status["total_episodes"] == 1
    assert status["progress_percent"] == 100.0
    assert status["finished_at"] is not None
    assert "Successfully imported" in status["current_stage"]
    assert status["last_summary"] == {
        "chat_id": 555,
        "chat_title": "Test Group",
        "total_episodes": 1,
        "messages_ingested": 2,
    }


@pytest.mark.asyncio
async def test_run_import_lazily_initializes_member_repository():
    settings = _settings()
    container = _container(settings)
    container.memory_backend = MagicMock()
    container.memory_backend.ingest_episode = AsyncMock()
    service = ChatImportService(settings, container)

    engine = MagicMock()
    session_factory = MagicMock()
    repo = MagicMock()
    pipeline = MagicMock()
    pipeline.sync_members = AsyncMock()
    with (
        patch("bot.db.engine.create_async_engine_instance", return_value=engine) as create_engine,
        patch("bot.db.engine.create_session_factory", return_value=session_factory),
        patch("bot.db.repository.MemberRepository", return_value=repo) as repo_cls,
        patch("bot.api.services.chat_import_service.ImportPipeline", return_value=pipeline),
    ):
        await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=False)
        await service._task

    create_engine.assert_called_once_with(settings.postgres_dsn)
    repo_cls.assert_called_once_with(session_factory)
    assert container.member_repo is repo
    pipeline.sync_members.assert_awaited_once()
    assert service.status == "completed"


@pytest.mark.asyncio
async def test_run_import_member_repo_init_failure_is_non_fatal():
    settings = _settings()
    container = _container(settings)
    container.memory_backend = MagicMock()
    container.memory_backend.ingest_episode = AsyncMock()
    service = ChatImportService(settings, container)

    with (
        patch(
            "bot.db.engine.create_async_engine_instance",
            side_effect=RuntimeError("postgres offline"),
        ),
        patch("bot.api.services.chat_import_service.ImportPipeline") as pipeline_cls,
    ):
        await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=False)
        await service._task

    assert container.member_repo is None
    pipeline_cls.assert_not_called()
    assert service.status == "completed"


@pytest.mark.asyncio
async def test_run_import_completes_without_meaningful_episodes():
    settings = _settings()
    container = _container(settings)
    service = ChatImportService(settings, container)

    await service.start_import(NOISE_ONLY_PAYLOAD, chat_id=555, delay=0.0, no_db=True)
    await service._task

    status = service.get_status()
    assert status["status"] == "completed"
    assert status["total_episodes"] == 0
    assert status["progress_percent"] == 0.0
    assert "No meaningful episodes" in status["current_stage"]
    assert status["finished_at"] is not None


@pytest.mark.asyncio
async def test_run_import_lazily_creates_graphiti_backend():
    settings = _settings()
    container = _container(settings)
    service = ChatImportService(settings, container)

    backend = MagicMock()
    backend.ingest_episode = AsyncMock()
    with patch("bot.db.graphiti.GraphitiMemoryBackend", return_value=backend) as backend_cls:
        await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=True)
        await service._task

    backend_cls.assert_called_once_with(
        neo4j_uri=settings.neo4j_uri,
        neo4j_user=settings.neo4j_user,
        neo4j_password=settings.neo4j_password,
        openai_api_key=settings.openai_api_key,
        extraction_model=settings.openai_extraction_model,
        embedding_model=settings.openai_embedding_model,
    )
    assert container.memory_backend is backend
    assert backend.ingest_episode.await_count == 1
    assert service.status == "completed"


@pytest.mark.asyncio
async def test_run_import_graphiti_init_failure_hides_exception_details():
    settings = _settings()
    container = _container(settings)
    service = ChatImportService(settings, container)

    with patch(
        "bot.db.graphiti.GraphitiMemoryBackend",
        side_effect=RuntimeError("secret neo4j connection string"),
    ):
        await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=True)
        await service._task

    status = service.get_status()
    assert status["status"] == "failed"
    assert status["error"] == "Import failed"
    assert status["current_stage"] == "Import failed"
    assert "secret" not in str(status)
    assert status["finished_at"] is not None
    assert container.memory_backend is None


@pytest.mark.asyncio
async def test_run_import_fails_when_memory_backend_unconfigured():
    settings = _settings(neo4j_password="", openai_api_key="")
    container = _container(settings)
    service = ChatImportService(settings, container)

    await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=True)
    await service._task

    status = service.get_status()
    assert status["status"] == "failed"
    assert status["error"] == "Import failed"
    assert status["current_stage"] == "Import failed"


@pytest.mark.asyncio
async def test_run_import_ingestion_failure_hides_exception_details():
    settings = _settings()
    container = _container(settings)
    container.memory_backend = MagicMock()
    container.memory_backend.ingest_episode = AsyncMock(
        side_effect=RuntimeError("openai api key leaked")
    )
    service = ChatImportService(settings, container)

    await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=True)
    await service._task

    status = service.get_status()
    assert status["status"] == "failed"
    assert status["error"] == "Import failed"
    assert status["current_stage"] == "Import failed"
    assert "leaked" not in str(status)


@pytest.mark.asyncio
async def test_cancel_import_stops_running_task():
    settings = _settings()
    container = _container(settings)
    started = asyncio.Event()

    async def blocking_ingest(**kwargs: object) -> None:
        started.set()
        await asyncio.sleep(10)

    container.memory_backend = MagicMock()
    container.memory_backend.ingest_episode = blocking_ingest
    service = ChatImportService(settings, container)

    await service.start_import(EXPORT_PAYLOAD, chat_id=555, delay=0.0, no_db=True)
    await started.wait()

    result = service.cancel_import()
    assert result["cancelled"] is True
    assert service.status == "idle"
    assert service.current_stage == "Cancelling import task..."

    await service._task
    status = service.get_status()
    assert status["status"] == "idle"
    assert status["current_stage"] == "Import cancelled by user."
    assert status["finished_at"] is not None

    idle_result = service.cancel_import()
    assert idle_result["cancelled"] is False
