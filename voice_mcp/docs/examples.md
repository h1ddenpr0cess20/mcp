# Usage Examples

Practical workflows for the Voice MCP server.

---

## Table of Contents

- [Quick Narration](#quick-narration)
- [Directing the Delivery](#directing-the-delivery)
- [Designing a Character Voice](#designing-a-character-voice)
- [Cloning a Voice](#cloning-a-voice)
- [Long Text](#long-text)
- [Sharing the GPU with a Local LLM](#sharing-the-gpu-with-a-local-llm)
- [Sample Requests for an AI Assistant](#sample-requests-for-an-ai-assistant)

---

## Quick Narration

```
list_speakers()
speak(text="Welcome back. Here's your morning briefing.", speaker="ryan", format="mp3")
```

The result's `url` plays in a browser, and `path` is the file on disk.

---

## Directing the Delivery

`instruct` steers tone, pace, and emotion for preset speakers:

```
speak(text="We won the championship!", instruct="ecstatic, shouting over a crowd")
speak(text="I'm sorry. I didn't mean it.", instruct="quiet, sad, almost whispering")
```

---

## Designing a Character Voice

Each `design_voice` call invents a new voice, so design once and save it:

```
design_voice(
    text="Ahoy there! Many a storm have I weathered on these seas.",
    description="gruff old sea captain, deep gravelly voice, slow and dramatic",
    save_as="captain",
)
```

Listen to the result. If it isn't right, delete the profile with `delete_voice_profile(name="captain")` and design again. You can also design without `save_as` until you hear one you like, then save that take with `create_voice_profile(name="captain", ref_audio=<its path>, ref_text=<its text>)`. Once you're happy, use the voice by name for everything else:

```
speak(text="<a whole chapter of dialogue>", speaker="captain")
```

---

## Cloning a Voice

From a recording you have permission to use:

```
create_voice_profile(
    name="narrator",
    ref_audio="/home/me/recordings/sample.wav",
    ref_text="The exact words spoken in the recording.",
)
clone_voice(text="This was never actually recorded.", profile="narrator")
```

For a one-off, skip the profile:

```
clone_voice(text="...", ref_audio="/path/clip.wav", ref_text="...")
```

---

## Long Text

`speak` and `clone_voice` accept up to `VOICE_MAX_CHARS` characters (20,000 by default). Text is split at sentence boundaries into pieces of at most 500 characters, generated in order, and joined into one file with a short pause between pieces. The result's `chunks` field says how many pieces there were.

---

## Sharing the GPU with a Local LLM

```
voice_status()     # which models are loaded
unload_models()    # free the VRAM
```

Models reload automatically on the next generation. On small GPUs, set `QWEN_TTS_MAX_LOADED=1` so only one voice model is resident at a time.

---

## Sample Requests for an AI Assistant

- "Read this paragraph aloud in a calm female voice and give me an MP3."
- "Make a voice for a nervous teenage wizard, save it as 'apprentice', and have it read these lines."
- "Turn my blog post into an audio file using the 'narrator' voice."
- "What voices do you have?"
- "Free up the GPU, I need it for something else."
