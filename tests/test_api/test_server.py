"""Tests for the FastAPI app factory, SPA serving, lifespan, and CLI env wiring."""

from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from bot.api.dependencies import WebContainer
from bot.api.server import create_web_app, run_web_server
from bot.config import Settings, WebConfig


def _container() -> MagicMock:
    container = MagicMock(spec=WebContainer)
    container.is_initialized = True
    container.settings = Settings(_env_file=None)
    container.config = WebConfig()
    container.health_service = MagicMock()
    container.health_service.items = []
    container.health_service.all_ready = True
    return container


@pytest.mark.asyncio
async def test_index_returns_404_without_frontend_build(tmp_path):
    container = _container()
    config = WebConfig(static_dir=tmp_path / "dist", dev_static_dir=tmp_path / "dev")
    app = create_web_app(container=container, config=config)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/")

    assert resp.status_code == 404
    assert "Frontend build not found" in resp.json()["error"]


@pytest.mark.asyncio
async def test_index_serves_built_spa(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>dashboard</body></html>", encoding="utf-8")
    container = _container()
    config = WebConfig(static_dir=dist, dev_static_dir=tmp_path / "dev")
    app = create_web_app(container=container, config=config)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/")

    assert resp.status_code == 200
    assert "dashboard" in resp.text


@pytest.mark.asyncio
async def test_lifespan_initializes_and_disposes_container():
    container = _container()
    container.is_initialized = False
    container.init = AsyncMock()
    container.dispose = AsyncMock()
    app = create_web_app(container=container, config=container.config)

    async with app.router.lifespan_context(app):
        container.init.assert_awaited_once()

    container.dispose.assert_awaited_once()


def _run_api_main(monkeypatch, argv: list[str]) -> WebConfig:
    captured: dict[str, WebConfig] = {}
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(
        "bot.api.__main__.run_web_server", lambda config: captured.update(config=config)
    )
    from bot.api.__main__ import main

    main()
    return captured["config"]


def test_api_main_uses_web_env_defaults(monkeypatch):
    monkeypatch.setenv("WEB_HOST", "0.0.0.0")
    monkeypatch.setenv("WEB_PORT", "9091")
    monkeypatch.setenv("WEB_ENABLE_SIMULATOR", "true")

    config = _run_api_main(monkeypatch, ["bot.api"])

    assert config.host == "0.0.0.0"
    assert config.port == 9091
    assert config.enable_simulator is True


def test_api_main_cli_overrides_env(monkeypatch):
    monkeypatch.setenv("WEB_HOST", "0.0.0.0")
    monkeypatch.setenv("WEB_PORT", "9091")

    config = _run_api_main(monkeypatch, ["bot.api", "--host", "1.2.3.4", "--port", "1234"])

    assert config.host == "1.2.3.4"
    assert config.port == 1234
    assert config.enable_simulator is False


@pytest.mark.asyncio
async def test_static_assets_mounted_from_built_dist(tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<html>built</html>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('ok');", encoding="utf-8")
    container = _container()
    config = WebConfig(static_dir=dist, dev_static_dir=tmp_path / "dev")
    app = create_web_app(container=container, config=config)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assets_resp = await client.get("/assets/app.js")
        static_resp = await client.get("/static/index.html")

    assert assets_resp.status_code == 200
    assert "console.log" in assets_resp.text
    assert static_resp.status_code == 200
    assert "built" in static_resp.text


@pytest.mark.asyncio
async def test_dev_static_dir_mount_and_index_fallback(tmp_path):
    dev = tmp_path / "dev"
    dev.mkdir()
    (dev / "index.html").write_text("<html>dev build</html>", encoding="utf-8")
    container = _container()
    config = WebConfig(static_dir=tmp_path / "dist", dev_static_dir=dev)
    app = create_web_app(container=container, config=config)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        index_resp = await client.get("/")
        static_resp = await client.get("/static/index.html")

    assert index_resp.status_code == 200
    assert "dev build" in index_resp.text
    assert static_resp.status_code == 200
    assert "dev build" in static_resp.text


@pytest.mark.asyncio
async def test_lifespan_skips_init_when_container_already_initialized():
    container = _container()
    container.is_initialized = True
    container.init = AsyncMock()
    container.dispose = AsyncMock()
    app = create_web_app(container=container, config=container.config)

    async with app.router.lifespan_context(app):
        pass

    container.init.assert_not_awaited()
    container.dispose.assert_awaited_once()


def test_run_web_server_uses_settings_defaults(monkeypatch):
    monkeypatch.setenv("WEB_HOST", "0.0.0.0")
    monkeypatch.setenv("WEB_PORT", "9099")
    monkeypatch.setenv("WEB_ENABLE_SIMULATOR", "true")

    with (
        patch("bot.api.server.setup_logging") as setup_logging,
        patch("bot.api.server.uvicorn.run") as uvicorn_run,
        patch("bot.api.server.create_web_app") as create_app,
    ):
        run_web_server()

    setup_logging.assert_called_once_with(debug=True)
    create_app.assert_called_once()
    config = create_app.call_args.kwargs["config"]
    assert config.host == "0.0.0.0"
    assert config.port == 9099
    assert config.enable_simulator is True
    uvicorn_run.assert_called_once_with(
        create_app.return_value, host="0.0.0.0", port=9099, log_level="info"
    )


def test_run_web_server_reports_busy_port(capsys):
    config = WebConfig(host="127.0.0.1", port=8080)
    with (
        patch("bot.api.server.setup_logging"),
        patch("bot.api.server.create_web_app"),
        patch(
            "bot.api.server.uvicorn.run",
            side_effect=OSError("error while attempting to bind: [WinError 10048]"),
        ),
        pytest.raises(OSError),
    ):
        run_web_server(config)

    output = capsys.readouterr().out
    assert "PRODUCTION DASHBOARD" in output
    assert "Port 8080 is already busy" in output
    assert "--port 8081" in output


def test_run_web_server_reraises_other_os_errors(capsys):
    config = WebConfig(host="127.0.0.1", port=8080, enable_simulator=True)
    with (
        patch("bot.api.server.setup_logging"),
        patch("bot.api.server.create_web_app"),
        patch("bot.api.server.uvicorn.run", side_effect=OSError("permission denied")),
        pytest.raises(OSError, match="permission denied"),
    ):
        run_web_server(config)

    output = capsys.readouterr().out
    assert "SIMULATOR + DASHBOARD" in output
    assert "already busy" not in output
