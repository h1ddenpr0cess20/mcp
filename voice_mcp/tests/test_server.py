"""Calls the real FastMCP tools in-process, with the fake model."""

import asyncio
import importlib
import sys
import urllib.request

import pytest
from fastmcp import Client


@pytest.fixture
def server(voice_env, fake_model, monkeypatch):
    monkeypatch.setenv("FILE_SERVER_PORT", "0")
    sys.modules.pop("server", None)
    module = importlib.import_module("server")
    module._file_server.port = module._file_server._server.server_address[1]
    yield module
    module._file_server._server.shutdown()
    sys.modules.pop("server", None)


def call(server, tool, **args):
    async def go():
        async with Client(server.mcp) as c:
            return (await c.call_tool(tool, args, raise_on_error=False)).structured_content
    return asyncio.run(go())


def test_lists_all_tools(server):
    async def go():
        async with Client(server.mcp) as c:
            return {t.name for t in await c.list_tools()}
    assert asyncio.run(go()) == {
        "speak", "design_voice", "clone_voice", "create_voice_profile", "list_voice_profiles",
        "delete_voice_profile", "list_speakers", "voice_status", "unload_models",
    }


def test_speak_returns_a_working_url(server):
    result = call(server, "speak", text="Hello.", format="flac")
    assert result["mime_type"] == "audio/flac"
    assert result["speaker"] == "aiden"
    with urllib.request.urlopen(result["url"], timeout=5) as resp:
        assert resp.headers["Content-Type"] == "audio/flac"
        assert resp.read()[:4] == b"fLaC"


def test_errors_come_back_as_dicts(server):
    assert "Unknown speaker" in call(server, "speak", text="Hi.", speaker="nobody")["error"]
    missing = call(server, "delete_voice_profile", name="ghost")
    assert "not found" in missing["error"]


def test_design_then_clone_profile(server):
    designed = call(server, "design_voice", text="Hello there.", description="warm", save_as="host")
    assert designed["profile"]["name"] == "host"
    assert call(server, "list_voice_profiles")["count"] == 1
    spoken = call(server, "speak", text="Speaking as the host.", speaker="host")
    assert spoken["saved_voice"] is True and spoken["url"]
    cloned = call(server, "clone_voice", text="Now a much longer script. " * 30, profile="host")
    assert cloned["profile"] == "host" and cloned["chunks"] > 1
    unloaded = call(server, "unload_models")
    assert unloaded["unloaded"]
    assert call(server, "voice_status")["loaded_models"] == []
