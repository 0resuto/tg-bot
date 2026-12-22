"""Tests for dashboard HTTP Basic Auth helpers, middleware, and CORS."""

from __future__ import annotations

import base64
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from bot.api.auth import (
    check_basic_auth,
    hash_password,
    is_dashboard_auth_configured,
    verify_password,
)
from bot.api.dependencies import WebContainer
from bot.api.server import create_web_app
from bot.config import Settings, WebConfig

PASSWORD = "s3cret-dashboard-pass"
PASSWORD_HASH = hash_password(PASSWORD)
AUTH_CHALLENGE = 'Basic realm="tg-bot dashboard"'
HEALTH_PAYLOAD = {
    "all_ready": True,
    "items": [{"id": "postgres", "name": "PostgreSQL", "status": "ok", "error": None}],
    "checked_at": "2026-12-22T12:00:00Z",
}


def basic_header(username: str, password: str) -> str:
    token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
    return f"Basic {token}"


def make_settings(
    *,
    username: str = "admin",
    password_hash: str = PASSWORD_HASH,
    password: str = "",
    cors_origins: str = "",
) -> Settings:
    return Settings(
        _env_file=None,
        dashboard_username=username,
        dashboard_password_hash=password_hash,
        dashboard_password=password,
        web_cors_origins=cors_origins,
    )


def make_container(settings: Settings, tmp_path: Path) -> MagicMock:
    config = WebConfig(static_dir=tmp_path / "dist", dev_static_dir=tmp_path / "dev")
    container = MagicMock(spec=WebContainer)
    container.is_initialized = True
    container.settings = settings
    container.config = config

    health_service = MagicMock()
    health_service.all_ready = HEALTH_PAYLOAD["all_ready"]
    health_service.items = HEALTH_PAYLOAD["items"]
    health_service.check_all = AsyncMock(return_value=HEALTH_PAYLOAD)
    container.health_service = health_service

    container.graph_service = MagicMock()
    container.memory_query_service = None
    container.context_builder = None
    container.simulator_service = None
    container.session_factory = None
    container.admin_notifier = None
    container.chat_import_service = MagicMock()
    return container


def make_client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


# --------------------------------------------------------------------------
# Password hashing and verification
# --------------------------------------------------------------------------


def test_hash_password_roundtrip():
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$2")
    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed) is True


def test_verify_password_rejects_wrong_password():
    assert verify_password("wrong-password", PASSWORD_HASH) is False


def test_hash_password_rejects_password_over_72_bytes():
    with pytest.raises(ValueError):
        hash_password("a" * 73)


@pytest.mark.parametrize("bad_hash", ["", "   ", "not-a-bcrypt-hash", "$2b$12$short"])
def test_verify_password_rejects_malformed_hash(bad_hash: str):
    assert verify_password("anything", bad_hash) is False


@pytest.mark.parametrize("prefix", ["$2a$", "$2b$", "$2y$"])
def test_verify_password_accepts_bcrypt_prefixes(prefix: str):
    candidate = prefix + PASSWORD_HASH[4:]
    assert verify_password(PASSWORD, candidate) is True


# --------------------------------------------------------------------------
# Settings and header parsing
# --------------------------------------------------------------------------


def test_auth_is_not_configured_by_default():
    assert is_dashboard_auth_configured(make_settings(password_hash="")) is False


def test_auth_is_configured_by_hash():
    assert is_dashboard_auth_configured(make_settings()) is True


def test_auth_is_configured_by_plaintext_password():
    assert is_dashboard_auth_configured(make_settings(password_hash="", password="dev")) is True


def test_whitespace_only_hash_does_not_configure_auth():
    assert is_dashboard_auth_configured(make_settings(password_hash="   ")) is False


def test_web_cors_origin_list_is_empty_by_default():
    assert Settings(_env_file=None).web_cors_origin_list == []


def test_web_cors_origin_list_parses_csv_and_ignores_blanks():
    settings = Settings(
        _env_file=None,
        web_cors_origins=" http://localhost:3000 , ,https://dash.example.com ,",
    )
    assert settings.web_cors_origin_list == ["http://localhost:3000", "https://dash.example.com"]


@pytest.mark.parametrize("header", [None, "", "Bearer token", "Basic nope"])
def test_check_basic_auth_allows_any_header_when_not_configured(header: str | None):
    settings = make_settings(password_hash="", password="")
    assert check_basic_auth(header, settings) is True


def test_check_basic_auth_rejects_missing_and_malformed_headers():
    settings = make_settings()
    no_colon = base64.b64encode(b"no-colon-here").decode("ascii")
    invalid_utf8 = base64.b64encode(b"\xff\xfe:\xff").decode("ascii")
    invalid_headers = [
        None,
        "",
        "Bearer abc",
        "Basic",
        "Basic    ",
        "Basic !!!not-base64!!!",
        f"Basic {no_colon}",
        f"Basic {invalid_utf8}",
        "Basic ünïcode",
    ]
    for header in invalid_headers:
        assert check_basic_auth(header, settings) is False


def test_check_basic_auth_rejects_wrong_credentials():
    settings = make_settings()
    assert check_basic_auth(basic_header("admin", "wrong"), settings) is False
    assert check_basic_auth(basic_header("other", PASSWORD), settings) is False


def test_check_basic_auth_accepts_valid_credentials_with_any_scheme_case():
    settings = make_settings()
    token = basic_header("admin", PASSWORD).split(" ", 1)[1]
    assert check_basic_auth(f"Basic {token}", settings) is True
    assert check_basic_auth(f"basic {token}", settings) is True
    assert check_basic_auth(f"BASIC {token}", settings) is True


def test_check_basic_auth_accepts_plaintext_password_without_hash():
    settings = make_settings(password_hash="", password="dev-pass")
    assert check_basic_auth(basic_header("admin", "dev-pass"), settings) is True
    assert check_basic_auth(basic_header("admin", "nope"), settings) is False


def test_check_basic_auth_hash_takes_precedence_over_plaintext():
    settings = make_settings(password_hash=PASSWORD_HASH, password="plain-pass")
    assert check_basic_auth(basic_header("admin", PASSWORD), settings) is True
    assert check_basic_auth(basic_header("admin", "plain-pass"), settings) is False


def test_check_basic_auth_handles_non_ascii_credentials():
    settings = make_settings(username="админ", password_hash="", password="пароль-🔐")
    assert check_basic_auth(basic_header("админ", "пароль-🔐"), settings) is True
    assert check_basic_auth(basic_header("админ", "неверный"), settings) is False
    assert check_basic_auth(basic_header("admin", "пароль-🔐"), settings) is False


# --------------------------------------------------------------------------
# App-level auth middleware
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_api_requires_basic_auth_when_configured(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        missing = await client.get("/api/chats")
        assert missing.status_code == 401
        assert missing.json() == {"detail": "Not authenticated"}
        assert missing.headers["www-authenticate"] == AUTH_CHALLENGE

        wrong = await client.get(
            "/api/chats", headers={"Authorization": basic_header("admin", "wrong")}
        )
        assert wrong.status_code == 401

        ok = await client.get(
            "/api/chats", headers={"Authorization": basic_header("admin", PASSWORD)}
        )
        assert ok.status_code == 200
        assert ok.json() == {"chats": []}


@pytest.mark.asyncio
async def test_all_paths_except_health_require_auth(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        for path in (
            "/api/logs",
            "/api/stats",
            "/api/simulator/presets",
            "/",
            "/docs",
            "/openapi.json",
        ):
            resp = await client.get(path)
            assert resp.status_code == 401, path
            assert resp.headers["www-authenticate"] == AUTH_CHALLENGE

        index = await client.get("/", headers={"Authorization": basic_header("admin", PASSWORD)})
        assert index.status_code == 404
        assert "Frontend build not found" in index.json()["error"]


@pytest.mark.asyncio
async def test_static_assets_require_auth(tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<html>built</html>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('ok');", encoding="utf-8")

    settings = make_settings()
    container = make_container(settings, tmp_path)
    container.config = WebConfig(static_dir=dist, dev_static_dir=tmp_path / "dev")
    app = create_web_app(container=container, config=container.config)
    headers = {"Authorization": basic_header("admin", PASSWORD)}

    async with make_client(app) as client:
        assert (await client.get("/assets/app.js")).status_code == 401
        asset = await client.get("/assets/app.js", headers=headers)
        assert asset.status_code == 200
        assert "console.log" in asset.text
        index = await client.get("/", headers=headers)
        assert index.status_code == 200
        assert "built" in index.text


@pytest.mark.asyncio
async def test_health_without_credentials_is_minimal_and_skips_checks(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        resp = await client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}
        container.health_service.check_all.assert_not_awaited()

        wrong = await client.get(
            "/api/health", headers={"Authorization": basic_header("admin", "wrong")}
        )
        assert wrong.status_code == 200
        assert wrong.json() == {"status": "ok"}
        container.health_service.check_all.assert_not_awaited()


@pytest.mark.asyncio
async def test_health_with_credentials_returns_full_payload(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        resp = await client.get(
            "/api/health", headers={"Authorization": basic_header("admin", PASSWORD)}
        )
        assert resp.status_code == 200
        assert resp.json() == HEALTH_PAYLOAD
        container.health_service.check_all.assert_awaited_once()


@pytest.mark.asyncio
async def test_options_requests_bypass_auth(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        resp = await client.options("/api/chats")
        assert resp.status_code != 401


@pytest.mark.asyncio
async def test_dashboard_is_open_without_auth_when_unconfigured(tmp_path):
    settings = make_settings(password_hash="", password="")
    container = make_container(settings, tmp_path)
    with patch("bot.api.server.logger") as logger:
        app = create_web_app(container=container, config=container.config)
    logger.warning.assert_called_once_with(
        "Dashboard authentication is disabled: set DASHBOARD_PASSWORD_HASH"
    )

    async with make_client(app) as client:
        chats = await client.get("/api/chats")
        assert chats.status_code == 200

        health = await client.get("/api/health")
        assert health.status_code == 200
        assert health.json() == HEALTH_PAYLOAD
        container.health_service.check_all.assert_awaited_once()


@pytest.mark.asyncio
async def test_plaintext_password_works_without_hash(tmp_path):
    settings = make_settings(password_hash="", password="dev-pass")
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        assert (await client.get("/api/chats")).status_code == 401
        ok = await client.get(
            "/api/chats", headers={"Authorization": basic_header("admin", "dev-pass")}
        )
        assert ok.status_code == 200


@pytest.mark.asyncio
async def test_plaintext_password_rejected_when_hash_is_set(tmp_path):
    settings = make_settings(password_hash=PASSWORD_HASH, password="plain-pass")
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        plain = await client.get(
            "/api/chats", headers={"Authorization": basic_header("admin", "plain-pass")}
        )
        assert plain.status_code == 401

        hashed = await client.get(
            "/api/chats", headers={"Authorization": basic_header("admin", PASSWORD)}
        )
        assert hashed.status_code == 200


@pytest.mark.asyncio
async def test_create_web_app_accepts_settings_without_container(tmp_path):
    settings = make_settings()
    config = WebConfig(static_dir=tmp_path / "dist", dev_static_dir=tmp_path / "dev")
    app = create_web_app(settings=settings, config=config)

    async with make_client(app) as client:
        assert (await client.get("/api/chats")).status_code == 401
        ok = await client.get(
            "/api/chats", headers={"Authorization": basic_header("admin", PASSWORD)}
        )
        assert ok.status_code == 200
        assert ok.json() == {"chats": []}


# --------------------------------------------------------------------------
# CORS
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cross_site_unsafe_request_is_blocked(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    container.chat_import_service.cancel_import.return_value = {"cancelled": False}
    app = create_web_app(container=container, config=container.config)
    auth = {"Authorization": basic_header("admin", PASSWORD)}

    async with make_client(app) as client:
        cross_site = await client.post(
            "/api/import/cancel", headers={**auth, "Sec-Fetch-Site": "cross-site"}
        )
        same_origin = await client.post(
            "/api/import/cancel", headers={**auth, "Sec-Fetch-Site": "same-origin"}
        )
        without_header = await client.post("/api/import/cancel", headers=auth)

    assert cross_site.status_code == 403
    assert same_origin.status_code == 200
    assert without_header.status_code == 200


@pytest.mark.asyncio
async def test_cors_is_same_origin_only_by_default(tmp_path):
    settings = make_settings()
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        resp = await client.get("/api/health", headers={"Origin": "http://evil.example"})
        assert resp.status_code == 200
        assert "access-control-allow-origin" not in resp.headers

        preflight = await client.options(
            "/api/chats",
            headers={
                "Origin": "http://evil.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code != 401
        assert "access-control-allow-origin" not in preflight.headers


@pytest.mark.asyncio
async def test_cors_allows_configured_origin_and_preflight(tmp_path):
    settings = make_settings(cors_origins="http://localhost:3000, https://dash.example.com")
    container = make_container(settings, tmp_path)
    app = create_web_app(container=container, config=container.config)

    async with make_client(app) as client:
        resp = await client.get("/api/health", headers={"Origin": "http://localhost:3000"})
        assert resp.status_code == 200
        assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"

        foreign = await client.get("/api/health", headers={"Origin": "http://evil.example"})
        assert "access-control-allow-origin" not in foreign.headers

        preflight = await client.options(
            "/api/chats",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert "GET" in preflight.headers["access-control-allow-methods"]
