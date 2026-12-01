# Configuration

How to install, run, and connect the Voice MCP server to an MCP client.

---

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Running the Server](#running-the-server)
- [Device and Models](#device-and-models)
- [Voice Profiles](#voice-profiles)
- [Output and File Server](#output-and-file-server)
- [Transport Options](#transport-options)
- [Connecting to an MCP Client](#connecting-to-an-mcp-client)

---

## Requirements

- Python 3.10 or later
- PyTorch. Use a CUDA build on NVIDIA GPUs; Apple Silicon (`mps`) and CPU also work, but slowly.
- Disk space and bandwidth for model downloads (several GB per model, on first use)
- Optional: FlashAttention 2 on supported NVIDIA GPUs

---

## Installation

### Step 1: Clone the monorepo

```bash
git clone https://github.com/h1ddenpr0cess20/mcp.git
cd mcp
```

### Step 2: Create and activate the virtual environment

**macOS and Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (Command Prompt):**

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

### Step 3: Install PyTorch for your hardware

Install PyTorch first, using the command for your platform and CUDA version from [pytorch.org](https://pytorch.org/get-started/locally/). Otherwise pip picks a default build, which may not match your GPU.

### Step 4: Install dependencies

```bash
pip install -r voice_mcp/requirements.txt
```

### Step 5: Configure (optional)

```bash
cp voice_mcp/.env.example voice_mcp/.env
```

### Step 6: Pre-download models (optional)

Models download automatically on first use. To fetch them ahead of time, or for a machine without internet access:

```bash
huggingface-cli download Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice --local-dir ./models/CustomVoice
```

Then set `QWEN_TTS_CUSTOM_MODEL=./models/CustomVoice` (and likewise for the other models).

---

## Running the Server

```bash
python voice_mcp/server.py
```

The server starts immediately; models load the first time a tool needs them.

---

## Device and Models

| Variable | Default | Description |
|---|---|---|
| `QWEN_TTS_DEVICE` | `cuda:0` if available, then `mps`, then `cpu` | Device for all models |
| `QWEN_TTS_USE_FLASH` | `false` | Load models with FlashAttention 2 |
| `QWEN_TTS_CUSTOM_MODEL` | `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` | Preset-speaker model used by `speak` and `list_speakers`. `QWEN_TTS_MODEL` is accepted as a fallback. |
| `QWEN_TTS_VD_MODEL` | `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` | Voice-design model used by `design_voice` |
| `QWEN_TTS_CLONE_MODEL` | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | Base model used by `clone_voice` and to build new profiles |
| `QWEN_TTS_MAX_LOADED` | `2` | Models kept in memory at once |

Models are bf16 on CUDA and MPS, and float32 on CPU. When a tool needs a model that isn't loaded and the cache is full, the least recently used model is unloaded first. `design_voice` with `save_as` uses two models (design, then clone), so a cache of 2 avoids reloading in that workflow. On small GPUs, set `QWEN_TTS_MAX_LOADED=1`, use the 0.6B models (`Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice`, `Qwen/Qwen3-TTS-12Hz-0.6B-Base`), or both.

The `unload_models` tool frees memory on demand, for example when a local LLM needs the GPU.

Only one generation runs at a time. Concurrent calls wait their turn.

---

## Voice Profiles

| Variable | Default | Description |
|---|---|---|
| `VOICE_PROFILE_DIR` | `~/.voice_mcp/voices` | Directory for profiles |

Each profile is a `<name>.pt` file (the clone prompt) plus a `<name>.meta.json` file. The format is the same as qwen-tts-webui's, so you can point this at that app's `voices/` folder.

A profile remembers which model built it, and `clone_voice` uses that model even if `QWEN_TTS_CLONE_MODEL` has changed since. That model must be either the configured clone model or one of the official `Qwen/Qwen3-TTS-12Hz-{0.6B,1.7B}-Base` checkpoints; any other model named in a profile is refused rather than downloaded.

Profiles load with PyTorch's restricted unpickler (`weights_only=True`), which refuses anything other than tensors and the clone-prompt class.

---

## Output and File Server

| Variable | Default | Description |
|---|---|---|
| `FILES_DIR` | `~/mcp-files` | Where generated audio is saved |
| `VOICE_FORMAT` | `wav` | Default format: `wav`, `mp3`, `flac`, or `ogg` |
| `VOICE_MAX_CHARS` | `20000` | Longest text accepted per call |
| `VOICE_DOWNLOAD_TIMEOUT` | `60` | Seconds to wait when downloading `ref_audio` from a URL |
| `FILE_SERVER_HOST` | `127.0.0.1` | File server bind address |
| `FILE_SERVER_PORT` | `9911` | File server port |

Files are served at `http://<host>:<port>/files/<file_id>/content` with an inline `Content-Disposition`, so browsers play them directly. Files are never deleted automatically.

---

## Transport Options

The active transport is set in the `__main__` block of `server.py`. When started from a terminal it uses HTTP; when started by a client over a pipe it uses stdio.

### HTTP

```python
mcp.run(transport="http", host="127.0.0.1", port=9910, path="/mcp")
```

Server listens at `http://127.0.0.1:9910/mcp`.

### stdio

```python
mcp.run()
```

---

## Connecting to an MCP Client

### Option A: stdio

```json
{
  "mcpServers": {
    "voice": {
      "command": "/absolute/path/to/mcp/.venv/bin/python",
      "args": ["/absolute/path/to/mcp/voice_mcp/server.py"]
    }
  }
}
```

The first call to a tool loads a model, which can take a minute or more. If your client has a per-call timeout, raise it.

### Option B: HTTP

```bash
python voice_mcp/server.py
```

Point your client at:

```
http://127.0.0.1:9910/mcp
```

Do not expose the server to the public internet without additional authentication.
