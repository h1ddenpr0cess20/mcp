# Last.fm MCP Server (FastMCP)

> **Deprecated: not recommended for use.**
>
> Last.fm now requires a paid **Pro** subscription to use its API, which is not worth the cost for this project. This server is no longer maintained and is considered deprecated. It is kept in the repository for reference only. For new work, consider a different music metadata source.

This project exposes Last.fm API read methods as MCP tools using **FastMCP**.
Tools are separated by type (album, artist, chart, geo, library, tag, track, user).

## Quickstart

```bash
# From the repo root (mcp/)
pip install -r lastfm_mcp/requirements.txt
python lastfm_mcp/server.py
```

## Demo Script

Try the interactive demo to explore Last.fm API functionality:

```bash
# Install dependencies
pip install -e .

```

## Configuration

You’ll need a Last.fm **API key** (and secret for write/auth methods). Set via:

### Environment Variables
```bash
export LASTFM_API_KEY="your_api_key_here"
export LASTFM_API_SECRET="your_api_secret_here"  # optional
export LASTFM_SESSION_KEY="your_session_key_here"  # optional
```

### .env File (Recommended)
Copy `.env.example` to `.env` and fill in your keys:

```bash
cp .env.example .env
# Edit .env with your API credentials
```

### API Keys
- **API Key**: Required for all API calls
  - Get one at: https://www.last.fm/api/account/create (requires a Last.fm Pro subscription for API access)
- **API Secret**: Required for authenticated operations (scrobbling, loving tracks)
- **Session Key**: Obtained through authentication flow (for user-specific operations)

## Code Structure

The codebase is organized for maintainability:

- `lastfm_client/base.py`: Base API class with shared functionality
- `lastfm_client/client.py`: Unified client aggregating all APIs
- `lastfm_client/[album|artist|chart|geo|library|tag|track|user].py`: Individual API implementations per Last.fm service type
- `server.py`: FastMCP server with tool registrations

## Notes

- Read endpoints use GET; write endpoints (e.g., addTags, love, scrobble) use signed POST with `api_sig`.
- Each tool accepts parameters that mirror the Last.fm docs.
- See `lastfm_client/` for the modular API implementations.
- See `server.py` for FastMCP tool registrations.
