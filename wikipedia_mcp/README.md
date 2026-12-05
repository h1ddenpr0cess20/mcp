# Wikipedia MCP Server (FastMCP)

FastMCP server for Wikipedia in any language edition, plus media search on Wikimedia Commons. It's a companion to `grokipedia_mcp`. It uses the official MediaWiki Action API rather than scraping, so results are structured and stable. No API key is required.

## Quickstart

```bash
# From the repo root (mcp/)
pip install -r wikipedia_mcp/requirements.txt
python wikipedia_mcp/server.py
```

The server runs on HTTP transport at `127.0.0.1:9120` by default.

## Tools

- **`search_wikipedia`**: Search articles in any language edition, with snippets, a spelling suggestion, and paging.
- **`get_wikipedia_summary`**: An article's introduction, short description, and main image. Flags disambiguation pages.
- **`get_wikipedia_page`**: Full article text split into sections, with an outline, a section filter, and a length cap.
- **`get_wikipedia_languages`**: The same article in other languages, with each version's title and wiki.
- **`search_wikimedia_commons`**: Search Commons for images, drawings (SVG), audio, or video, with license and author for each file.
- **`get_commons_file`**: Details, license, and categories for one Commons file.

## Languages

Every Wikipedia tool takes `language`, which is the wiki's subdomain: `en`, `de`, `ja`, `zh`, `es`, `simple` (Simple English), `zh-yue`, and so on. To move from an article in one language to the same article in another, call `get_wikipedia_languages` and pass the returned `wiki` and `title`. For a few languages the wiki subdomain differs from the language code; for example, Alemannic (`gsw`) is `als.wikipedia.org`.

## Configuration

Copy `.env.example` to `.env` if you want to change anything. Every setting is optional.

| Variable | Default | Description |
|---|---|---|
| `WIKI_USER_AGENT` | `wikipedia-mcp/0.1 (FastMCP server; python-requests)` | User-Agent sent to Wikimedia. Add contact details to reduce throttling. |
| `WIKIMEDIA_ACCESS_TOKEN` | *(none)* | Optional OAuth 2 access token, sent as `Authorization: Bearer` |
| `WIKI_TIMEOUT` | `30` | Seconds per request |
| `WIKI_MAX_RETRIES` | `3` | Retries when Wikimedia rate-limits a request (HTTP 429 or 503) |
| `WIKI_MAX_RETRY_WAIT` | `30` | Most seconds one tool call spends waiting on `Retry-After` |

See [docs/configuration.md](docs/configuration.md) for details, [docs/tools.md](docs/tools.md) for the full tool reference, and [docs/examples.md](docs/examples.md) for workflows.

## Code Structure

- `wikipedia_client/api.py`: `MediaWikiAPI`. Requests, retries on rate limiting, error handling, and helpers for language validation, HTML stripping, and URL cleanup.
- `wikipedia_client/wikipedia.py`: `WikipediaClient`. Search, summaries, full pages and sections, language versions.
- `wikipedia_client/commons.py`: `CommonsClient`. Media search and file details.
- `server.py`: FastMCP tool definitions.

## Notes

- **Rate limits:** Wikimedia throttles clients it can't identify, and shared IPs (cloud machines, VPNs) hit the limits sooner. The server waits and retries when Wikimedia sends `Retry-After`, up to `WIKI_MAX_RETRY_WAIT` seconds per call, and then returns an error. Following Wikimedia's [User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) by putting a contact address in `WIKI_USER_AGENT` helps. See [Wikimedia's rate limit guidance](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits).
- **Licensing:** Wikipedia text is CC BY-SA. Commons files carry their own licenses, which the tools return along with the author and whether attribution is required.
- `language` must look like a Wikipedia language code; anything else is rejected before a request is made, so the value can't redirect requests to another host.
- File URLs are returned without the `utm_*` tracking parameters Wikimedia adds.
- See `server.py` for transport options (stdio, HTTP, SSE).
