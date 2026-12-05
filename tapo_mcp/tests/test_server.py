"""Server tool tests: in-process MCP client against the real FastMCP app."""

import importlib
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastmcp import Client

from tapo_client.lights import TapoError


@pytest.fixture
def server(monkeypatch, tmp_path):
    """Import a fresh `server` module with kasa patched out and an isolated registry."""
    monkeypatch.setenv("TAPO_REGISTRY", str(tmp_path / "registry.json"))
    sys.modules.pop("server", None)

    discover = MagicMock()
    discover.discover = AsyncMock(return_value={})
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=OSError("connection refused"))
    monkeypatch.setattr("tapo_client.lights.Discover", discover)
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)

    module = importlib.import_module("server")
    # load_dotenv() during import may pick up a developer's local .env; keep tests hermetic.
    for name in ("TAPO_EMAIL", "TAPO_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    yield module
    sys.modules.pop("server", None)


async def call(server, tool, **args):
    async with Client(server.mcp) as client:
        result = await client.call_tool(tool, args)
        return result.structured_content


def test_tool_listing(server):
    import asyncio

    async def go():
        async with Client(server.mcp) as client:
            tools = await client.list_tools()
        return sorted(t.name for t in tools)

    assert asyncio.run(go()) == ["control_light", "forget_light", "list_lights"]


def test_list_lights_empty_registry(server):
    import asyncio

    result = asyncio.run(call(server, "list_lights"))
    assert result["lights"] == [] or all("error" in light for light in result["lights"])


def test_control_unknown_target_returns_error_dict(server):
    import asyncio

    result = asyncio.run(call(server, "control_light", target="ghost"))
    assert "error" in result
    assert "No light matching" in result["error"]


def test_forget_unknown_target_returns_error_dict(server):
    import asyncio

    result = asyncio.run(call(server, "forget_light", target="ghost"))
    assert "error" in result


def test_control_reaches_client(server, monkeypatch):
    """control_light delegates to TapoClient.control with the right arguments."""
    import asyncio

    calls = {}

    def fake_control(target, **kwargs):
        calls["target"] = target
        calls.update(kwargs)
        return {"alias": target}

    monkeypatch.setattr(server._lights, "control", fake_control)
    result = asyncio.run(call(server, "control_light", target="office", on=True, brightness=50))
    assert result == {"alias": "office"}
    assert calls["target"] == "office" and calls["on"] is True and calls["brightness"] == 50


def test_tapo_error_becomes_error_dict(server):
    """The _errors_as_dict decorator converts TapoError into {"error": ...}."""

    def boom(*args, **kwargs):
        raise TapoError("kaboom")

    wrapped = server._errors_as_dict(boom)
    assert wrapped() == {"error": "kaboom"}
