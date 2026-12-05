"""Shared fixtures for the tapo_mcp tests."""

import pytest

from tapo_client.lights import _backoff


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("TAPO_EMAIL", "TAPO_PASSWORD", "TAPO_REGISTRY", "TAPO_DISCOVER_TIMEOUT", "TAPO_DISCOVER_TARGET"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def clear_backoff():
    """The failure-backoff dict is module-global state; isolate every test."""
    _backoff.clear()
    yield
    _backoff.clear()


@pytest.fixture
def registry(tmp_path):
    from tapo_client.registry import Registry

    return Registry(path=str(tmp_path / "registry.json"))
