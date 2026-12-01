# Voice MCP Server (FastMCP)

FastMCP server for local text-to-speech with [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS): preset voices, voices designed from a text description, and voice cloning from a short clip. Everything runs on your machine. Generated audio is saved to disk and served by a built-in HTTP file server, so clients get both a file path and a URL.

This is the generation logic from [qwen-tts-webui](https://github.com/h1ddenpr0cess20/qwen-tts-webui), reworked as an MCP server.

## Quickstart

```bash
# From the repo root (mcp/)
pip install -r voice_mcp/requirements.txt
python voice_mcp/server.py
```

The server runs on HTTP transport at `127.0.0.1:9910` by default, with the audio file server on port `9911`. Models download from Hugging Face on first use (several GB per model), so the first call to each tool is slow.

## Prerequisites

- Python 3.10 or later
- An NVIDIA GPU with a CUDA build of PyTorch is strongly recommended. Apple Silicon (`mps`) and CPU work, but slowly.
- About 4 GB of VRAM or more per loaded 1.7B model (bf16); the 0.6B models need less. Set `QWEN_TTS_MAX_LOADED=1` on small GPUs.
- Optional: FlashAttention 2 (`pip install -U flash-attn --no-build-isolation`, then `QWEN_TTS_USE_FLASH=true`)

## Tools

- **`speak`**: Speak text with a preset speaker (with optional delivery directions like "whisper" or "excited") or with any saved voice, by name.
- **`design_voice`**: Create a new voice from a description ("calm elderly British woman") and speak up to 500 characters. `save_as` saves the voice so `speak` can use it by name.
- **`clone_voice`**: Speak any amount of text in a saved profile's voice, or in the voice of a reference clip.
- **`create_voice_profile`**: Save a reusable cloned voice from a 3–20 second clip and its transcript.
- **`list_voice_profiles`**: List saved voice profiles.
- **`delete_voice_profile`**: Delete a saved voice profile.
- **`list_speakers`**: List the preset speakers, saved voices, and supported languages.
- **`voice_status`**: Show the device, configured models, which models are loaded, and storage paths.
- **`unload_models`**: Free GPU memory, for example before running a local LLM.

Every generation tool returns `url`, `path`, `filename`, `format`, `duration_seconds`, `sample_rate`, `model`, `chunks`, and `generation_seconds`. Errors come back as `{"error": "..."}`.

## Configuration

Copy `.env.example` to `.env` and uncomment what you need. Every setting is optional.

| Variable | Default | Description |
|---|---|---|
| `QWEN_TTS_DEVICE` | `cuda:0`, then `mps`, then `cpu` | Device to load models on |
| `QWEN_TTS_USE_FLASH` | `false` | Use FlashAttention 2 |
| `QWEN_TTS_CUSTOM_MODEL` | `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` | Model for `speak` (`QWEN_TTS_MODEL` is also accepted) |
| `QWEN_TTS_VD_MODEL` | `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` | Model for `design_voice` |
| `QWEN_TTS_CLONE_MODEL` | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | Model for `clone_voice` and new profiles |
| `QWEN_TTS_MAX_LOADED` | `2` | Models kept in memory at once (least recently used is unloaded) |
| `VOICE_PROFILE_DIR` | `~/.voice_mcp/voices` | Where voice profiles are stored |
| `VOICE_FORMAT` | `wav` | Default output format: `wav`, `mp3`, `flac`, or `ogg` |
| `VOICE_MAX_CHARS` | `20000` | Longest text accepted per call |
| `VOICE_DOWNLOAD_TIMEOUT` | `60` | Seconds to wait when `ref_audio` is a URL |
| `FILE_SERVER_HOST` | `127.0.0.1` | Audio file server bind address |
| `FILE_SERVER_PORT` | `9911` | Audio file server port |
| `FILES_DIR` | `~/mcp-files` | Where generated audio is saved |

See [docs/configuration.md](docs/configuration.md) for details, [docs/tools.md](docs/tools.md) for the full tool reference, and [docs/examples.md](docs/examples.md) for workflows.

## Code Structure

- `voice_client/client.py`: `VoiceClient`. Generation for all three modes, text chunking, output files, profile creation.
- `voice_client/models.py`: `ModelManager`. Lazy model loading, device and dtype selection, LRU cache, a lock so one generation runs at a time.
- `voice_client/profiles.py`: `ProfileStore`. Saves and loads voice profiles.
- `voice_client/audio.py`: Reference audio loading (path, URL, or data URL), output encoding, sentence-aware text splitting.
- `voice_client/file_server.py`: `FileServer`. Local HTTP server for generated audio.
- `server.py`: FastMCP tool definitions.

## Notes

- **Coming from qwen-tts-webui:** point `VOICE_PROFILE_DIR` at the web UI's `voices/` folder to reuse your saved voices. The `QWEN_TTS_*` variables work the same way, except that the default `speak` model is now the 1.7B CustomVoice model (set `QWEN_TTS_CUSTOM_MODEL` to the 0.6B one to keep the old default).
- Profiles load with PyTorch's restricted unpickler (`weights_only=True`), so a tampered `.pt` file can't run code. The web UI used an unrestricted load.
- A profile can only name the configured clone model or an official Qwen3-TTS Base model, so an edited profile can't make the server download and load an arbitrary repository.
- **Dependency audit:** `qwen-tts` 0.1.1 (the latest release) pins `transformers==4.57.3` and `accelerate==1.12.0`, which have published vulnerabilities, and its `gradio` dependency holds Pillow below 13. The known exploits need a malicious model, config, or checkpoint, or call code this server doesn't use (training, image handling, saving tokenizers). Model IDs aren't tool parameters, so only the models you configure are loaded. Only point the `QWEN_TTS_*_MODEL` variables at repositories you trust. Re-check with `pip-audit` when `qwen-tts` releases a new version.
- MP3, OGG, and FLAC are written by libsndfile (bundled with `soundfile`), so ffmpeg isn't needed.
- Text longer than 500 characters is split at sentence boundaries, and the pieces are joined with a short pause. `design_voice` doesn't split text, because every call invents a new voice; design once with `save_as`, then use `speak` with that name.
- Only clone voices you have permission to use.
- See `server.py` for transport options (stdio, HTTP, SSE).
