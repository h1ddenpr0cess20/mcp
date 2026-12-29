"""Calls the real FastMCP tools in-process."""

import asyncio
import importlib
import json
import sys
import urllib.request

import pytest
from fastmcp import Client

TOOLS = {
    "create_shape", "create_text", "extrude_outline", "revolve_outline", "combine_parts", "transform_part",
    "add_hole", "hollow_part", "pattern_part", "create_joint", "create_enclosure", "import_mesh",
    "copy_part", "delete_part", "list_parts", "describe_part", "check_printability", "export_design",
    "design_status",
}


@pytest.fixture
def server(design_env, monkeypatch):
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


def tools(server):
    async def go():
        async with Client(server.mcp) as c:
            return await c.list_tools()
    return asyncio.run(go())


def test_lists_all_tools(server):
    assert {t.name for t in tools(server)} == TOOLS


def test_schemas_suit_local_models(server):
    """Plain types only: anyOf/null unions break some local chat templates (LM Studio)."""
    for tool in tools(server):
        schema = json.dumps(tool.inputSchema)
        assert "anyOf" not in schema and '"null"' not in schema, tool.name
        assert tool.description and len(tool.description) > 40


def test_design_check_and_export_over_http(server):
    assert call(server, "create_shape", name="plate", shape="box", width=60, depth=30, height=4,
                corner_radius=3)["size_mm"] == [60, 30, 4]
    call(server, "create_text", name="label", text="P1S", size=8, height=1, z=4)
    joined = call(server, "combine_parts", name="sign", base="plate", others=["label"], operation="union")
    assert joined["removed"] == ["plate", "label"]
    call(server, "add_hole", name="sign", diameter=3.4, x=-24, y=0)
    report = call(server, "check_printability", names=["sign"])
    assert report["all_printable"] is True
    exported = call(server, "export_design", names=["sign"], filename="sign")
    assert exported["mime_type"] == "model/3mf"
    with urllib.request.urlopen(exported["url"], timeout=5) as resp:
        assert resp.headers["Content-Type"] == "model/3mf"
        assert resp.read()[:2] == b"PK"
    imported = call(server, "import_mesh", name="again", path=exported["path"])
    assert imported["parts"]["again"]["size_mm"] == [60, 30, 5]


def test_errors_come_back_as_dicts(server):
    assert "Unknown shape" in call(server, "create_shape", name="x", shape="blob")["error"]
    assert "No part named" in call(server, "describe_part", name="ghost")["error"]
    assert "No part named" in call(server, "delete_part", name="ghost")["error"]


def test_joint_list_and_status(server):
    joint = call(server, "create_joint", name="knee", joint="ball_socket", diameter=8)
    assert set(joint["parts"]) == {"knee_ball", "knee_socket"}
    assert call(server, "list_parts")["count"] == 2
    status = call(server, "design_status")
    assert status["printer"]["build_volume_mm"] == [256, 256, 256]
    assert status["parts"] == 2
    assert call(server, "delete_part", name="*") == {"status": "deleted", "name": "*"}
