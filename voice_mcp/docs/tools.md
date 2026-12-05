# Tool Reference

Complete reference for all tools exposed by the Voice MCP server.

---

## Table of Contents

- [speak](#speak)
- [design\_voice](#design_voice)
- [clone\_voice](#clone_voice)
- [create\_voice\_profile](#create_voice_profile)
- [list\_voice\_profiles](#list_voice_profiles)
- [delete\_voice\_profile](#delete_voice_profile)
- [list\_speakers](#list_speakers)
- [voice\_status](#voice_status)
- [unload\_models](#unload_models)
- [Generated Audio Result](#generated-audio-result)
- [Error Handling](#error-handling)

---

## speak

Speak text with one of the CustomVoice model's preset speakers, or with a saved voice (from `design_voice` with `save_as`, or `create_voice_profile`). A saved voice with the same name as a preset takes precedence.

**Parameters**

| Parameter | Type   | Required | Description |
|-----------|--------|----------|-------------|
| text      | string | yes      | What to say. Long text is split at sentence boundaries and joined. |
| speaker   | string | no       | Preset speaker or saved voice name (see `list_speakers`). Default: the model's first preset speaker. |
| language  | string | no       | Language name, e.g. `English`, `Chinese`, `Japanese`. Default: auto-detect. |
| instruct  | string | no       | Delivery direction for preset speakers, e.g. `speak slowly and sadly`. Saved voices ignore it, and the result includes a `note` saying so. |
| format    | string | no       | `wav`, `mp3`, `flac`, or `ogg`. Default: `VOICE_FORMAT`. |
| filename  | string | no       | Output file name. The extension is replaced to match `format`. |

**Returns:** a [generated audio result](#generated-audio-result) plus `speaker`, and `saved_voice: true` when a saved voice was used.

---

## design\_voice

Create a new voice from a natural-language description and speak text with it. Each call invents a different voice, so the text is limited to 500 characters and isn't split.

**Parameters**

| Parameter   | Type   | Required | Description |
|-------------|--------|----------|-------------|
| text        | string | yes      | What to say, up to 500 characters. |
| description | string | yes      | The voice to create, e.g. `elderly British woman, calm, slightly raspy`. |
| language    | string | no       | Language name. Default: auto-detect. |
| format      | string | no       | Output format. |
| filename    | string | no       | Output file name. |
| save_as     | string | no       | Save the designed voice as a profile with this name. |

**Returns:** a [generated audio result](#generated-audio-result). With `save_as`, it also includes `profile` (the same fields as `create_voice_profile`) and `usage` (how to reuse the voice).

With `save_as`, the generated clip and its text become the reference for a new clone profile, which is the "design, then clone" workflow Qwen recommends. Use the voice afterward with `speak(speaker="<name>")` (or `clone_voice(profile="<name>")`), for text of any length. Without `save_as`, the designed voice is not kept.

---

## clone\_voice

Speak text in a cloned voice, from a saved profile or a reference clip.

**Parameters**

| Parameter          | Type    | Required | Description |
|--------------------|---------|----------|-------------|
| text               | string  | yes      | What to say. Long text is split and joined. |
| profile            | string  | one of   | Saved profile name. |
| ref_audio          | string  | one of   | Reference clip: a local path, an `http(s)` URL, or a `data:audio/...;base64,` URL. |
| ref_text           | string  | with ref_audio | Exact transcript of `ref_audio`. |
| x_vector_only_mode | boolean | no       | Use only the speaker embedding, so no `ref_text` is needed. Similarity is lower. |
| language           | string  | no       | Language name. Default: auto-detect. |
| format             | string  | no       | Output format. |
| filename           | string  | no       | Output file name. |

`profile` takes precedence over `ref_audio`. With `ref_audio`, the clip is encoded once per call and reused for every chunk.

**Returns:** a [generated audio result](#generated-audio-result). With a profile, it also includes `profile`.

---

## create\_voice\_profile

Save a reusable cloned voice from a short recording.

**Parameters**

| Parameter          | Type    | Required | Description |
|--------------------|---------|----------|-------------|
| name               | string  | yes      | Profile name. Characters other than letters, digits, `.`, `-`, and `_` become `_`. |
| ref_audio          | string  | yes      | Local path, `http(s)` URL, or `data:audio/...;base64,` URL. WAV, FLAC, OGG, or MP3. |
| ref_text           | string  | unless x-vector | Exact transcript of the clip. |
| x_vector_only_mode | boolean | no       | Skip the transcript; lower similarity. |
| overwrite          | boolean | no       | Replace an existing profile with the same name. |

**Returns**

| Field              | Type    | Description |
|--------------------|---------|-------------|
| name               | string  | Stored (sanitized) name |
| original_name      | string  | Name as given |
| model_id           | string  | Model that built the profile |
| saved_at           | number  | Unix timestamp |
| ref_text           | string  | Transcript, if given |
| x_vector_only_mode | boolean | Whether the transcript was skipped |

For best results use a clean 3–20 second clip of one speaker, without music or background noise.

---

## list\_voice\_profiles

List saved profiles, newest first.

**Returns:** `profiles` (a list of `name`, `original_name`, `model_id`, `saved_at`, `ref_text`) and `count`.

---

## delete\_voice\_profile

| Parameter | Type   | Required | Description |
|-----------|--------|----------|-------------|
| name      | string | yes      | Profile name. |

**Returns:** `status` (`"deleted"`) and `name`.

---

## list\_speakers

List every voice `speak` accepts: `speakers` (presets), `saved_voices`, and `languages`. Loads the preset model if it isn't loaded yet.

**Returns:** `model`, `speakers` (list), and `languages` (list).

---

## voice\_status

Show the current setup without loading anything.

**Returns:** `device`, `loaded_models`, `max_loaded_models`, `models` (the model per tool), `output_dir`, and `profile_dir`.

---

## unload\_models

Unload all models and free GPU memory. They reload automatically when needed.

**Returns:** `unloaded` (list of model IDs).

---

## Generated Audio Result

`speak`, `design_voice`, and `clone_voice` all return:

| Field              | Type    | Description |
|--------------------|---------|-------------|
| url                | string  | `http://127.0.0.1:9911/files/<file_id>/content` |
| path               | string  | Absolute path of the saved file |
| file_id            | string  | File server ID |
| filename           | string  | File name |
| size               | integer | Bytes |
| mime_type          | string  | e.g. `audio/wav`, `audio/mpeg` |
| format             | string  | `wav`, `mp3`, `flac`, or `ogg` |
| duration_seconds   | number  | Audio length |
| sample_rate        | integer | Hz (24000 for Qwen3-TTS) |
| model              | string  | Model that generated it |
| chunks             | integer | Pieces the text was split into |
| generation_seconds | number  | Wall-clock generation time |

---

## Error Handling

Invalid input (an unknown speaker, a missing profile, an unreadable reference clip, an unsupported format, text over the limit) returns:

```json
{"error": "Unknown speaker 'bob'. Available: aiden, serena, ..."}
```

Unexpected failures, such as running out of GPU memory or a model download failing, are raised as MCP tool errors.
