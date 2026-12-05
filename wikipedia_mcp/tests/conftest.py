"""Shared fixtures for the wikipedia_mcp tests."""

import pytest

from tests.wiki_helpers import ReplaySession


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("WIKI_USER_AGENT", "WIKIMEDIA_ACCESS_TOKEN", "WIKI_TIMEOUT", "WIKI_MAX_RETRIES",
                 "WIKI_MAX_RETRY_WAIT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def session():
    return ReplaySession()


@pytest.fixture
def api(session, mocker):
    from wikipedia_client.api import MediaWikiAPI

    mocker.patch("wikipedia_client.api.time.sleep")
    return MediaWikiAPI(session=session)


@pytest.fixture
def wiki(api):
    from wikipedia_client import WikipediaClient

    return WikipediaClient(api)


@pytest.fixture
def commons(api):
    from wikipedia_client import CommonsClient

    return CommonsClient(api)
