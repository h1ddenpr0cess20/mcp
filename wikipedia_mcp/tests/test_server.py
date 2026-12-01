"""Calls the real FastMCP tools in-process, replaying recorded responses."""

import asyncio
import importlib
import sys

import pytest
from fastmcp import Client

from tests.wiki_helpers import load, response


@pytest.fixture
def server(session, mocker):
    mocker.patch("requests.Session", return_value=session)
    sys.modules.pop("server", None)
    module = importlib.import_module("server")
    yield module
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
        "search_wikipedia", "get_wikipedia_summary", "get_wikipedia_page", "get_wikipedia_languages",
        "search_wikimedia_commons", "get_commons_file",
    }


def test_summary_in_another_language(server, session):
    session.queue(response(data=load("ja_intro")))
    result = call(server, "get_wikipedia_summary", title="富士山", language="ja")
    assert result["title"] == "富士山"
    assert session.last["url"] == "https://ja.wikipedia.org/w/api.php"


def test_commons_search(server, session):
    session.queue(response(data=load("commons_drawing")))
    result = call(server, "search_wikimedia_commons", query="map of europe", media_type="drawing", limit=2)
    assert result["results"][0]["mime_type"] == "image/svg+xml"


def test_errors_come_back_as_dicts(server, session):
    assert "Invalid language" in call(server, "search_wikipedia", query="x", language="nope.example")["error"]
    session.queue(response(data=load("en_missing")))
    assert "No en.wikipedia.org article" in call(server, "get_wikipedia_page", title="Zzqxj")["error"]
