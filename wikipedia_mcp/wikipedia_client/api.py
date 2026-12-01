"""HTTP access to the MediaWiki Action API, shared by Wikipedia and Commons."""

import os
import re
import time
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

DEFAULT_USER_AGENT = "wikipedia-mcp/0.1 (FastMCP server; python-requests)"
# Wikipedia subdomains: "en", "simple", "zh-yue", "be-tarask", "zh-classical", "als"...
LANGUAGE_RE = re.compile(r"[a-z]{2,3}(-[a-z0-9]{2,12})*|simple")
RETRY_STATUSES = {429, 503}


class WikiError(Exception):
    """A user-facing error; tools return it as {"error": ...}."""


def check_language(language: str) -> str:
    """Validate a Wikipedia language subdomain. This also keeps the host we
    build from the value confined to *.wikipedia.org."""
    lang = (language or "en").strip().lower()
    if not LANGUAGE_RE.fullmatch(lang) or len(lang) > 20:
        raise WikiError(
            f"Invalid language '{language}'. Use a Wikipedia language code such as "
            "'en', 'de', 'ja', 'zh', 'simple', or 'zh-yue'."
        )
    return lang


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data):
        self.parts.append(data)


def strip_html(value) -> str | None:
    """Plain text from an HTML fragment (search snippets, Commons metadata)."""
    if value is None:
        return None
    parser = _TextExtractor()
    parser.feed(str(value))
    parser.close()
    text = re.sub(r"\s+", " ", "".join(parser.parts)).strip()
    return text or None


def clean_url(url: str | None) -> str | None:
    """Drop the utm_* tracking parameters Wikimedia appends to file URLs."""
    if not url:
        return url
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.startswith("utm_")]
    return urlunsplit(parts._replace(query=urlencode(query)))


class MediaWikiAPI:
    """Calls ``https://<host>/w/api.php``, retrying when rate-limited.

    Wikimedia throttles clients it can't identify. Setting WIKI_USER_AGENT to
    something with contact details (see Wikimedia's User-Agent policy)
    helps; WIKIMEDIA_ACCESS_TOKEN, if set, is sent as a Bearer token.
    """

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = os.getenv("WIKI_USER_AGENT") or DEFAULT_USER_AGENT
        token = os.getenv("WIKIMEDIA_ACCESS_TOKEN")
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        self.timeout = float(os.getenv("WIKI_TIMEOUT", "30"))
        self.max_retries = int(os.getenv("WIKI_MAX_RETRIES", "3"))
        self.max_retry_wait = float(os.getenv("WIKI_MAX_RETRY_WAIT", "30"))

    @staticmethod
    def _retry_after(response) -> float:
        try:
            return max(1.0, float(response.headers.get("Retry-After", "5")))
        except ValueError:
            return 5.0

    def get(self, host: str, **params) -> dict:
        params = {**params, "format": "json", "formatversion": "2"}
        url = f"https://{host}/w/api.php"
        waited = 0.0
        attempt = 0
        while True:
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
            except requests.Timeout as exc:
                raise WikiError(f"{host} did not respond within {self.timeout:g}s.") from exc
            except requests.RequestException as exc:
                raise WikiError(f"Could not reach {host}: {exc}") from exc

            if response.status_code in RETRY_STATUSES:
                delay = self._retry_after(response)
                if attempt < self.max_retries and waited + delay <= self.max_retry_wait:
                    attempt += 1
                    waited += delay
                    time.sleep(delay)
                    continue
                raise WikiError(
                    f"{host} is rate-limiting requests (HTTP {response.status_code}); try again in "
                    f"{delay:.0f}s. Setting WIKI_USER_AGENT with contact details reduces throttling."
                )
            if response.status_code != 200:
                raise WikiError(f"{host} returned HTTP {response.status_code}.")
            try:
                data = response.json()
            except ValueError as exc:
                raise WikiError(f"{host} returned a response that is not JSON.") from exc
            if "error" in data:
                err = data["error"]
                raise WikiError(f"{host} API error: {err.get('info') or err.get('code') or err}")
            return data
