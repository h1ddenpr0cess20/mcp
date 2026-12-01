# Configuration

How to install, run, and connect the Wikipedia MCP server to an MCP client.

---

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Running the Server](#running-the-server)
- [Identifying Your Client to Wikimedia](#identifying-your-client-to-wikimedia)
- [Timeouts and Rate Limits](#timeouts-and-rate-limits)
- [Transport Options](#transport-options)
- [Connecting to an MCP Client](#connecting-to-an-mcp-client)

---

## Requirements

- Python 3.10 or later
- Internet access to `*.wikipedia.org` and `commons.wikimedia.org`

No API key is needed.

---

## Installation

```bash
git clone https://github.com/h1ddenpr0cess20/mcp.git
cd mcp
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r wikipedia_mcp/requirements.txt
cp wikipedia_mcp/.env.example wikipedia_mcp/.env   # optional
```

---

## Running the Server

```bash
python wikipedia_mcp/server.py
```

---

## Identifying Your Client to Wikimedia

Wikimedia asks automated clients to send a User-Agent that names the tool and gives a way to contact its operator, and it throttles clients that don't. Set one in `.env`:

```
WIKI_USER_AGENT=my-wikipedia-mcp/0.1 (https://example.org/contact; you@example.org)
```

| Variable | Default | Description |
|---|---|---|
| `WIKI_USER_AGENT` | `wikipedia-mcp/0.1 (FastMCP server; python-requests)` | User-Agent header |
| `WIKIMEDIA_ACCESS_TOKEN` | *(none)* | OAuth 2 access token, sent as `Authorization: Bearer <token>` |

The default User-Agent contains no contact details, so heavy use from a shared IP is more likely to be throttled. For an access token, see Wikimedia's [rate limit guidance](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits), which covers authenticated access.

---

## Timeouts and Rate Limits

| Variable | Default | Description |
|---|---|---|
| `WIKI_TIMEOUT` | `30` | Seconds to wait for each request |
| `WIKI_MAX_RETRIES` | `3` | Retries after HTTP 429 or 503 |
| `WIKI_MAX_RETRY_WAIT` | `30` | Total seconds one tool call may spend waiting before giving up |

When Wikimedia rate-limits a request, it says how long to wait (`Retry-After`). The server waits that long and retries, as long as the total wait stays within `WIKI_MAX_RETRY_WAIT`. Otherwise the tool returns an error that says when to try again. Raise `WIKI_MAX_RETRY_WAIT` if your MCP client allows long tool calls.

---

## Transport Options

The active transport is set in the `__main__` block of `server.py`. When started from a terminal it uses HTTP; when started by a client over a pipe it uses stdio.

```python
mcp.run(transport="http", host="127.0.0.1", port=9120, path="/mcp")  # HTTP
mcp.run()                                                           # stdio
```

---

## Connecting to an MCP Client

### Option A: stdio

```json
{
  "mcpServers": {
    "wikipedia": {
      "command": "/absolute/path/to/mcp/.venv/bin/python",
      "args": ["/absolute/path/to/mcp/wikipedia_mcp/server.py"]
    }
  }
}
```

### Option B: HTTP

```bash
python wikipedia_mcp/server.py
```

Point your client at `http://127.0.0.1:9120/mcp`.

Do not expose the server to the public internet without additional authentication.
