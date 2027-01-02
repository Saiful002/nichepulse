"""Pytest configuration and isolated fixtures for SignalIntel API tests."""

import os
from collections.abc import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("APP_NAME", "SignalIntel")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("APP_VERSION", "0.1.0")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_signalintel.db")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/0")
os.environ.setdefault("LOG_LEVEL", "INFO")

from app.core.config import Settings, get_settings  # noqa: E402
from app.db.session import dispose_engine  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def test_settings(tmp_path) -> Generator[Settings, None, None]:
    """Provide isolated Settings pointing to a per-test temporary database."""
    db_file = tmp_path / "signalintel_test.db"
    settings = Settings(
        _env_file=None,
        APP_NAME="SignalIntel",
        APP_ENV="test",
        APP_VERSION="0.1.0",
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        REDIS_URL="redis://127.0.0.1:6399/0",
        LOG_LEVEL="INFO",
    )
    get_settings.cache_clear()
    dispose_engine()
    yield settings
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture()
def test_app(test_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    """Create an isolated FastAPI application instance with test settings."""
    monkeypatch.setenv("DATABASE_URL", test_settings.database_url)
    monkeypatch.setenv("REDIS_URL", test_settings.redis_url)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AUTH_RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("BILLING_ENABLED", "false")
    monkeypatch.setenv("BILLING_PROVIDER", "mock")
    monkeypatch.setenv("BILLING_MODE", "test")
    monkeypatch.setenv("EMAIL_PROVIDER", "console")
    get_settings.cache_clear()
    dispose_engine()
    return create_app(test_settings)


@pytest.fixture()
def client(test_app: FastAPI) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient exercising full lifespan startup/shutdown."""
    with TestClient(test_app, raise_server_exceptions=False) as test_client:
        yield test_client
