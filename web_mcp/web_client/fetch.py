"""URL content fetching and extraction."""

from __future__ import annotations

import random
from typing import Dict, List, Optional

import trafilatura
from bs4 import BeautifulSoup
from curl_cffi import requests
from markdownify import markdownify
from playwright.sync_api import sync_playwright

# Minimum content length before falling back to JS rendering
_JS_FALLBACK_THRESHOLD = 512

# HTTP statuses that almost always mean "bot protection said no".
_BLOCK_STATUSES = (403, 429)
# Extracted content shorter than this plus a marker below means a challenge page.
_BLOCK_CONTENT_LIMIT = 1500
# Case-insensitive phrases found on challenge / block pages.
_BLOCK_MARKERS = (
    "just a moment...",
    "attention required! | cloudflare",
    "checking your browser",
    "verify you are human",
    "verifying you are human",
    "verify you are a human",
    "enable javascript and cookies to continue",
    "captcha-delivery.com",
    "px-captcha",
    "unusual traffic from your computer",
    "pardon our interruption",
    "are you a robot",
    "access denied",
    "request blocked",
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Hides the most common headless-browser tells before any page script runs.
_STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
window.chrome = window.chrome || {runtime: {}};
const _q = window.navigator.permissions && window.navigator.permissions.query;
if (_q) {
  window.navigator.permissions.query = (p) =>
    p && p.name === 'notifications'
      ? Promise.resolve({state: Notification.permission})
      : _q.call(window.navigator.permissions, p);
}
"""


class BlockedError(RuntimeError):
    """Raised when a site served a bot-protection challenge instead of content."""


def has_block_marker(html: str) -> bool:
    low = html.lower()
    return any(m in low for m in _BLOCK_MARKERS)


def is_blocked(status: int, html: str, content_len: int) -> bool:
    """True if the response looks like a bot challenge rather than real content."""
    if status in _BLOCK_STATUSES:
        return True
    return content_len < _BLOCK_CONTENT_LIMIT and has_block_marker(html)


class FetchClient:
    """Fetch URLs and extract readable content."""

    def __init__(self, timeout: float = 30.0, proxies: Optional[List[str]] = None):
        self.timeout = timeout
        self.proxies = proxies or []

    def _pick_proxy(self) -> Optional[str]:
        return random.choice(self.proxies) if self.proxies else None

    def _extract(self, html: str, url: str, output_format: str, include_links: bool) -> Dict[str, str]:
        meta = trafilatura.extract_metadata(html, default_url=url)
        title = (meta.title if meta and meta.title else "") or ""
        if output_format == "html":
            return {"url": url, "title": title, "content": html}

        # trafilatura 2.x only honors output_format via extract(); bare_extraction
        # returns empty text for "txt"/"markdown".
        content = trafilatura.extract(
            html,
            url=url,
            output_format="txt" if output_format == "text" else "markdown",
            include_links=include_links,
            include_formatting=output_format != "text",
        ) or ""
        if not content:
            if output_format == "text":
                content = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
            else:
                content = markdownify(html, strip=["img", "script", "style"])
        return {"url": url, "title": title, "content": content}

    def _fetch_with_playwright(self, url: str) -> str:
        """Render page with a headless browser and return the HTML."""
        timeout_ms = int(self.timeout * 1000)
        proxy = self._pick_proxy()
        launch_kwargs = {
            "headless": True,
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        if proxy:
            launch_kwargs["proxy"] = {"server": proxy}
        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            try:
                context = browser.new_context(
                    user_agent=_USER_AGENT,
                    viewport={"width": 1366, "height": 768},
                    locale="en-US",
                )
                context.add_init_script(_STEALTH_JS)
                page = context.new_page()
                page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                # Interstitial JS challenges (e.g. "Just a moment...") often
                # resolve on their own after a few seconds; give them a chance.
                for _ in range(10):
                    if not has_block_marker(page.title() or ""):
                        break
                    page.wait_for_timeout(1000)
                return page.content()
            finally:
                browser.close()

    def fetch(
        self,
        url: str,
        *,
        output_format: str = "markdown",
        include_links: bool = True,
    ) -> Dict[str, str]:
        """Fetch a URL and extract its content.

        Tries a fast curl-based request first; falls back to a headless
        Playwright browser if the response looks like a JS-rendered page
        (content below threshold).

        Args:
            url: The URL to fetch.
            output_format: "markdown", "text", or "html".
            include_links: Whether to include links in extracted content.

        Returns:
            Dict with keys: url, title, content.
        """
        proxy = self._pick_proxy()
        resp = requests.get(
            url,
            timeout=self.timeout,
            impersonate="chrome",
            allow_redirects=True,
            **({"proxy": proxy} if proxy else {}),
        )
        status = resp.status_code
        if status not in _BLOCK_STATUSES:
            try:
                resp.raise_for_status()
            except Exception:
                # A 503 carrying a challenge page is a block, not a server error.
                if status != 503 or not has_block_marker(resp.text):
                    raise
        html = resp.text

        result = self._extract(html, url, output_format, include_links)
        blocked = is_blocked(status, html, len(result["content"]))

        if blocked or len(result["content"]) < _JS_FALLBACK_THRESHOLD:
            try:
                js_html = self._fetch_with_playwright(url)
                js_result = self._extract(js_html, url, output_format, include_links)
                js_blocked = is_blocked(200, js_html, len(js_result["content"]))
                if not js_blocked and len(js_result["content"]) > len(result["content"]):
                    return js_result
                blocked = blocked and js_blocked
            except Exception:
                # The JS fallback is opportunistic; if Playwright is missing or the
                # render fails, the static extraction above is still returned.
                pass

        if blocked:
            raise BlockedError(
                f"Blocked by bot protection at {url} (HTTP {status}). "
                "Try again later, use a different proxy, or fetch it another way."
            )
        return result

    def scrape(
        self,
        url: str,
        *,
        output_format: str = "markdown",
        include_links: bool = True,
    ) -> Dict[str, str]:
        """Scrape a URL using a headless Playwright browser.

        Always renders the page with a browser, unlike ``fetch`` which only
        falls back to Playwright when the fast path returns little content.

        Args:
            url: The URL to scrape.
            output_format: "markdown", "text", or "html".
            include_links: Whether to include links in extracted content.

        Returns:
            Dict with keys: url, title, content.
        """
        html = self._fetch_with_playwright(url)
        result = self._extract(html, url, output_format, include_links)
        if is_blocked(200, html, len(result["content"])):
            raise BlockedError(
                f"Blocked by bot protection at {url}. "
                "Try again later or use a different proxy."
            )
        return result
