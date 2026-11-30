"""URL content fetching via the VM."""

from __future__ import annotations

import json
from typing import Dict

from .client import ShellClient

# The scripts below are deployed to the VM and executed remotely. They share a
# common block: extraction, bot-block detection and stealth browser rendering.
_COMMON = r'''
import json
import random
import sys

BLOCK_STATUSES = (403, 429)
BLOCK_CONTENT_LIMIT = 1500
BLOCK_MARKERS = (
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
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
STEALTH_JS = """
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


def _pick_proxy(proxies):
    return random.choice(proxies) if proxies else None


def has_block_marker(html):
    low = html.lower()
    return any(m in low for m in BLOCK_MARKERS)


def is_blocked(status, html, content_len):
    if status in BLOCK_STATUSES:
        return True
    return content_len < BLOCK_CONTENT_LIMIT and has_block_marker(html)


def _extract(html, url, output_format, include_links):
    import trafilatura
    from bs4 import BeautifulSoup
    from markdownify import markdownify
    meta = trafilatura.extract_metadata(html, default_url=url)
    title = (meta.title if meta and meta.title else "") or ""
    if output_format == "html":
        return {"url": url, "title": title, "content": html}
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


def _render(url, timeout, proxy):
    from playwright.sync_api import sync_playwright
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
                user_agent=USER_AGENT,
                viewport={"width": 1366, "height": 768},
                locale="en-US",
            )
            context.add_init_script(STEALTH_JS)
            page = context.new_page()
            page.goto(url, wait_until="networkidle", timeout=int(timeout * 1000))
            for _ in range(10):
                if not has_block_marker(page.title() or ""):
                    break
                page.wait_for_timeout(1000)
            return page.content()
        finally:
            browser.close()


def _blocked_exit(url, status=None):
    where = f" (HTTP {status})" if status else ""
    sys.stderr.write(
        f"Blocked by bot protection at {url}{where}. "
        "Try again later, use a different proxy, or fetch it another way."
    )
    sys.exit(3)
'''

# Fetch via curl_cffi, falling back to a headless browser for JS-rendered or blocked pages.
_FETCH_SCRIPT = _COMMON + r'''


def main():
    args = json.loads(sys.argv[1])
    url = args["url"]
    output_format = args.get("output_format", "markdown")
    include_links = args.get("include_links", True)
    timeout = args.get("timeout", 30.0)
    proxies = args.get("proxies", [])

    from curl_cffi import requests
    proxy = _pick_proxy(proxies)
    resp = requests.get(
        url,
        timeout=timeout,
        impersonate="chrome",
        allow_redirects=True,
        **({"proxy": proxy} if proxy else {}),
    )
    status = resp.status_code
    if status not in BLOCK_STATUSES:
        try:
            resp.raise_for_status()
        except Exception:
            if status != 503 or not has_block_marker(resp.text):
                raise
    html = resp.text

    result = _extract(html, url, output_format, include_links)
    blocked = is_blocked(status, html, len(result["content"]))

    # Fall back to a headless browser when the page looks JS-rendered or blocked.
    if blocked or len(result["content"]) < 512:
        try:
            js_html = _render(url, timeout, proxy)
            js_result = _extract(js_html, url, output_format, include_links)
            js_blocked = is_blocked(200, js_html, len(js_result["content"]))
            if not js_blocked and len(js_result["content"]) > len(result["content"]):
                result = js_result
                blocked = False
            else:
                blocked = blocked and js_blocked
        except Exception:
            pass

    if blocked:
        _blocked_exit(url, status)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
'''

_FETCH_SCRIPT_PATH = ".webshell-mcp/fetch.py"

# Playwright-only scraping script: always renders via headless browser.
_SCRAPE_SCRIPT = _COMMON + r'''


def main():
    args = json.loads(sys.argv[1])
    url = args["url"]
    output_format = args.get("output_format", "markdown")
    include_links = args.get("include_links", True)
    timeout = args.get("timeout", 30.0)
    proxies = args.get("proxies", [])

    html = _render(url, timeout, _pick_proxy(proxies))
    result = _extract(html, url, output_format, include_links)
    if is_blocked(200, html, len(result["content"])):
        _blocked_exit(url)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
'''

_SCRAPE_SCRIPT_PATH = ".webshell-mcp/scrape.py"


class FetchClient:
    """Fetch URLs by executing the fetch script on the VM via SSH."""

    def __init__(self, shell: ShellClient, timeout: float = 30.0, proxies: list[str] | None = None):
        self.shell = shell
        self.timeout = timeout
        self.proxies = proxies or []
        self._deployed = False
        self._scrape_deployed = False

    def _ensure_deployed(self):
        """Deploy the fetch script to the VM if not already done."""
        if self._deployed:
            return
        self.shell.execute("mkdir -p ~/.webshell-mcp")
        self.shell.write_remote(_FETCH_SCRIPT_PATH, _FETCH_SCRIPT)
        self._deployed = True

    def fetch(
        self,
        url: str,
        *,
        output_format: str = "markdown",
        include_links: bool = True,
    ) -> Dict[str, str]:
        """Fetch a URL on the VM and extract its content.

        Args:
            url: The URL to fetch.
            output_format: "markdown", "text", or "html".
            include_links: Whether to include links in extracted content.

        Returns:
            Dict with keys: url, title, content.
        """
        self._ensure_deployed()
        args = json.dumps({
            "url": url,
            "output_format": output_format,
            "include_links": include_links,
            "timeout": self.timeout,
            "proxies": self.proxies,
        })
        escaped = args.replace("'", "'\\''")
        ssh_timeout = int(self.timeout * 2)
        result = self.shell.execute(f"python3 {_FETCH_SCRIPT_PATH} '{escaped}'", timeout=ssh_timeout)
        if result["exit_code"] != 0:
            return {"url": url, "title": "", "content": f"Error: {result['stderr']}"}
        return json.loads(result["stdout"])

    def _ensure_scrape_deployed(self):
        """Deploy the scrape script to the VM if not already done."""
        if self._scrape_deployed:
            return
        self.shell.execute("mkdir -p ~/.webshell-mcp")
        self.shell.write_remote(_SCRAPE_SCRIPT_PATH, _SCRAPE_SCRIPT)
        self._scrape_deployed = True

    def scrape(
        self,
        url: str,
        *,
        output_format: str = "markdown",
        include_links: bool = True,
    ) -> Dict[str, str]:
        """Scrape a URL using Playwright headless browser on the VM.

        Args:
            url: The URL to scrape.
            output_format: "markdown", "text", or "html".
            include_links: Whether to include links in extracted content.

        Returns:
            Dict with keys: url, title, content.
        """
        self._ensure_scrape_deployed()
        args = json.dumps({
            "url": url,
            "output_format": output_format,
            "include_links": include_links,
            "timeout": self.timeout,
            "proxies": self.proxies,
        })
        escaped = args.replace("'", "'\\''")
        ssh_timeout = int(self.timeout * 3)
        result = self.shell.execute(f"python3 {_SCRAPE_SCRIPT_PATH} '{escaped}'", timeout=ssh_timeout)
        if result["exit_code"] != 0:
            return {"url": url, "title": "", "content": f"Error: {result['stderr']}"}
        return json.loads(result["stdout"])
