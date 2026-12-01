"""Test helpers: replay recorded Wikimedia API responses.

Kept out of conftest.py under a unique module name, so tools that resolve
`tests.<module>` across this monorepo can't confuse it with another
server's test helpers.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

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


class ReplaySession:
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
