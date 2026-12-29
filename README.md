# MCP Servers Collection

A collection of Model Context Protocol (MCP) servers built with FastMCP, each serving different APIs and data sources.

## Available Servers

### Last.fm MCP (`lastfm_mcp/`) — Deprecated
> **Not recommended.** Last.fm requires a paid Pro subscription to use its API, which is not worth the cost. This server is deprecated and no longer maintained.

FastMCP server exposing the entire Last.fm API as MCP tools. Categories include:
- Artist information, similar artists, top tracks/albums
- Album metadata and tracks
- Track details, similar tracks, love/scrobble functionality
- User profiles, listening history, charts
- Global charts, geo-specific data
- Tag-based content and search

**Requirements**: Last.fm API key, which requires a Last.fm Pro subscription (https://www.last.fm/api)

### Grokipedia MCP (`grokipedia_mcp/`)
FastMCP server for scraping and structuring content from Grokipedia pages.

**Features**:
- Scrape page content into structured sections with headings and text blocks
- Web scraping using BeautifulSoup
- Clean separation between scraping logic and MCP server

### Wikipedia MCP (`wikipedia_mcp/`)
FastMCP server for Wikipedia in any language edition and Wikimedia Commons, using the official MediaWiki API. Companion to the Grokipedia MCP. No API key required.
- Search, article summaries (with main image), and full articles split into sections, with an outline and per-section fetching
- Every language edition, plus the same article across languages
- Wikimedia Commons search for images, SVG drawings, audio, and video, with license, author, and attribution details
- Retries on Wikimedia rate limits using `Retry-After`

### Yahoo Finance MCP (`yfinance_mcp/`)
FastMCP server exposing Yahoo Finance data as MCP tools. No API key required.
- Real-time quotes, market summary, market status
- Historical OHLCV data with configurable intervals
- Symbol search
- Company profiles, income statements, balance sheets, earnings
- Analyst price targets and recommendations
- Options chains and news

### Web MCP (`web_mcp/`)
FastMCP server for web search and URL fetching. No API key required.
- Web search via a local self-managed SearXNG instance (auto-installs on first run)
- News search with time filtering
- URL fetch with content extraction (Markdown, text, or raw HTML)
- Queries multiple engines simultaneously: Google, Bing, Brave, DuckDuckGo, Startpage, and more

### Android MCP (`android_mcp/`)
FastMCP server for controlling an Android device via ADB. Screenshots are served over HTTPS for vision model analysis.
- Shell commands, UI interaction (tap, swipe, type, key press), UI hierarchy dump
- App management (install, uninstall, launch, stop, list, clear data)
- Screenshot capture with compression, served via built-in HTTPS file server
- Device info, file push/pull, screen wake/state

**Requirements**: `adb` and `openssl` on PATH, connected Android device with USB debugging enabled

### Shell MCP (`shell_mcp/`)
FastMCP server for shell execution and file operations over SSH. Optionally auto-provisions a VirtualBox VM (Debian 13) as an isolated sandbox.
- Execute commands, read/write files, upload/download via SFTP
- List directories, get system info (memory, disk, uptime)
- Fetch generated files via a local HTTP URL
- Auto-creates and manages a Debian VM if VirtualBox is installed; otherwise connects to any SSH host

**Requirements**: SSH-accessible target, or VirtualBox with `vboxmanage` on PATH

### Docker Shell MCP (`docker_shell_mcp/`)
Docker-backed version of Shell MCP with the same command and file tools, using
an auto-managed Ubuntu container instead of SSH or VirtualBox.
- Fresh container and workspace volume every server start by default (`DOCKER_EPHEMERAL=false` to persist instead), matching the clean-slate-per-session behavior of `shell_mcp`/`webshell_mcp`
- Configurable CPU, memory, PID, user, and network settings
- Auto-builds and caches the sandbox image on first launch
- Copies files through the Docker CLI and serves generated files over local HTTP

**Requirements**: Docker CLI and a running Docker daemon

### Subagent MCP (`subagent_mcp/`)
FastMCP server for delegating tasks to local LLM sub-agents via LM Studio or any OpenAI-compatible endpoint.
- Named agents with persistent system prompts, per-agent model selection, and MCP server access
- Agentic tool-use loop: agents can use tools from other MCP servers (web search, shell, Android, etc.)
- Parallel execution across multiple models or agents with auto-calibrated concurrency
- Multi-turn conversations with history tracking
- MCP server pool with `.env` pre-registration and runtime management

**Requirements**: OpenAI-compatible endpoint with Responses API support (e.g. LM Studio)

### Blog MCP (`blog_mcp/`)
A private blog you run yourself, plus a FastMCP server that lets an AI assistant manage it. The two are separate programs in this folder: the blog (`blog_mcp/blog/`) is a standalone web application that works on its own, and the MCP server (`server.py`) manages it through the blog's JSON API.

The blog:
- Write in Markdown in the browser, with a live preview, drafts, publishing, tags, and image upload
- Dashboard for managing posts; editing conflicts with other editors are caught instead of overwritten
- Login page and sessions; private by default, with an option to make published posts public
- Posts live in a local SQLite file; no external services

The MCP server:
- Create, edit, publish, unpublish, search, and delete posts; find-and-replace edits so small changes don't resend a whole post
- Upload images from your computer and get Markdown for them
- Reports whether the blog is running, and says how to start it when it isn't
- Keeps no data of its own, and the blog keeps working when it is off

**Requirements**: Nothing beyond Python; the blog asks you to choose a login password on first run and stores only a salted hash of it, and the MCP server finds the blog's API token itself when both are on the same computer. To host the blog elsewhere (a server, Docker, or behind an HTTPS proxy), see `blog_mcp/blog/docs/configuration.md`; the MCP server then connects with `BLOG_URL` and `BLOG_API_TOKEN`

### Colab Shell MCP (`colab_shell_mcp/`)
Shell execution and file operations inside a Google Colab runtime, with the same
tool surface as `shell_mcp`/`docker_shell_mcp`/`webshell_mcp` but backed by
Colab's free CPU/GPU/TPU VM.
- Runs directly inside Colab (local backend) or drives a remote Colab from your
  laptop through a bundled stdlib HTTP bridge over a tunnel (remote backend)
- Execute commands, read/write files, upload/download, system info (including
  the attached GPU), and serve generated files over local HTTP
- `COLAB_MODE=auto` picks the backend from whether a bridge URL is configured

**Requirements**: A Google Colab runtime (local backend needs nothing extra;
remote backend needs the bridge running in Colab plus a tunnel)

### WebShell MCP (`webshell_mcp/`)
Combined FastMCP server: sandboxed shell execution + web search and fetching, all in one VM. SearXNG runs inside the VM as a systemd service.
- All shell tools: execute commands, read/write files, upload/download via SFTP, system info, file serving
- All web tools: SearXNG web/news search, URL fetch with content extraction
- Auto-provisions a dedicated VM (`ai-webshell`) with SearXNG installed and running on first launch

**Requirements**: VirtualBox with `vboxmanage` on PATH, or an SSH target with SearXNG already running

### Fire TV MCP (`firetv_mcp/`)
FastMCP server for controlling Amazon Fire TV devices via ADB over WiFi.
- D-pad navigation, media playback control, volume, now-playing info
- App management with 30+ friendly aliases (netflix, prime, disney+, etc.), deep linking, sideloading
- Content search, open settings sections directly
- Screenshot capture served via HTTPS, screen recording, UI hierarchy dump
- Device info, network info, storage, brightness, bluetooth, reboot
- Auto-discovers Fire TV on the network if no IP is configured

**Requirements**: `adb` and `openssl` on PATH, ADB debugging enabled on Fire TV

### Voice MCP (`voice_mcp/`)
FastMCP server for local text-to-speech with Qwen3-TTS, reworked from [qwen-tts-webui](https://github.com/h1ddenpr0cess20/qwen-tts-webui). Runs fully on your machine.
- Preset speakers with delivery directions ("whisper", "excited")
- Voice design: create a new voice from a text description, and save it for reuse
- Voice cloning from a short clip, with saved voice profiles (compatible with qwen-tts-webui's)
- Long text split at sentence boundaries; WAV, MP3, FLAC, or OGG output served over local HTTP
- Lazy model loading with an LRU cache, plus a tool to free VRAM for other local models

**Requirements**: PyTorch; an NVIDIA GPU is strongly recommended (Apple Silicon and CPU work, slowly)

### Design MCP (`design_mcp/`)
FastMCP server for creating 3D-printable designs and exporting them for the slicer. Built on the Manifold geometry library, so every part is a watertight solid. No API key or GPU required; defaults suit a Bambu Lab P1S.
- Shapes, raised text, extruded and revolved outlines, unions and cuts, holes with countersinks or counterbores, hollowing, and patterns
- Snap-together ball-and-socket joints (action figure style), pegs with matching holes, and project boxes with fitted lids
- Printability check: fits the build volume, floating pieces, bed contact, thin walls, overhangs, and PLA weight
- STL and 3MF export in millimeters, laid out on the plate, served over local HTTP; STL and 3MF import, Bambu Studio projects included

**Requirements**: Nothing beyond Python; set `PRINTER_*` in `.env` for a printer other than the P1S

### RapidAPI MCP (`rapidapi_mcp/`)
Suite of FastMCP servers wrapping the RapidAPI integrations used in the [Tyumi](http://github.com/h1ddenpr0cess20/Tyumi) project. Each domain (jobs, finance, food, entertainment, social, real estate, news, search) runs as a separate FastMCP instance.

**Requirements**: RapidAPI key (`RAPIDAPI_KEY` environment variable or `.env`)

### Tapo MCP (`tapo_mcp/`)
FastMCP server for discovering and controlling TP-Link Tapo smart lights on the local network. Bulbs are found by broadcast discovery at runtime; nothing about your devices is hardcoded.
- `list_lights` reports every bulb's state (on/off, brightness, color); `control_light` sets power, brightness, hue/saturation/value, color temperature, or a hex color
- First-time pairing uses your Tapo account (`TAPO_EMAIL`/`TAPO_PASSWORD` in `.env`); the device session hash is then cached locally so no password is needed afterwards
- Per-host failure backoff protects against TP-Link auth lockouts; `forget_light` clears a stale session

**Requirements**: python-kasa; Tapo account credentials only for first-time pairing

## Common Setup
Each server follows a similar structure:
```
package_name/
├── pyproject.toml      # Modern Python packaging
├── requirements.txt    # Dependencies
├── server.py          # FastMCP server and tool definitions
├── README.md          # Server-specific documentation
└── client_lib/        # Core business logic
    ├── __init__.py
    └── client.py      # API/scraping implementation
```

## Running Servers
```bash
# Example for Grokipedia MCP
cd grokipedia_mcp
python -m venv .venv && source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
python server.py  # Launches MCP server for client integration
```

See individual server READMEs for specific setup instructions and configuration.

## Development
- Built with FastMCP for MCP compatibility
- Clean architecture with separation of concerns
- Python 3.9+ required
- Each server can be used as a standalone package
- Pull requests and pushes to `main` test each packaged MCP server independently in GitHub Actions
