"""Shared fixtures: a fake requests session that replays recorded API responses."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def response(status=200, data=None, headers=None, text=None):
    resp = MagicMock()
    resp.status_code = status
    resp.headers = headers or {}
    if text is not None:
        resp.json.side_effect = ValueError("not json")
    else:
        resp.json.return_value = data
    return resp


class FakeSession:
    """Records requests and returns queued responses in order."""

    def __init__(self):
        self.headers = {}
        self.calls = []
        self.responses = []

    def queue(self, *responses):
        self.responses.extend(responses)

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    @property
    def last(self):
        return self.calls[-1]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("WIKI_USER_AGENT", "WIKIMEDIA_ACCESS_TOKEN", "WIKI_TIMEOUT", "WIKI_MAX_RETRIES",
                 "WIKI_MAX_RETRY_WAIT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def session():
    return FakeSession()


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
