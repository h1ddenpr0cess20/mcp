import functools
import os

from dotenv import load_dotenv
from fastmcp import FastMCP

from voice_client import FileServer, VoiceClient, VoiceError

load_dotenv()

_voice = VoiceClient()
_file_server = FileServer(files_dir=_voice.output_dir)
_file_server.start()

mcp = FastMCP("voice")


def _errors_as_dict(fn):
    """Return {"error": ...} for bad input instead of raising into the client."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except VoiceError as exc:
            return {"error": str(exc)}
    return wrapper


def _publish(result: dict) -> dict:
    """Register a generated file with the file server and add its URL."""
    served = _file_server.register(result["path"], result["filename"], os.path.getsize(result["path"]))
    return {**served, **result}


@mcp.tool
@_errors_as_dict
def speak(text: str, speaker: str = "", language: str = "", instruct: str = "",
          format: str = "", filename: str = "") -> dict:
    """Turn text into speech using one of the built-in preset voices.

    The quickest way to voice something. Long text is split at sentence
    boundaries and joined into one file. Call `list_speakers` to see the
    voices; for a voice that doesn't exist yet use `design_voice`, and for
    a specific person's voice use `clone_voice`.

    Args:
        text: What to say.
        speaker: Preset speaker name (empty for the model's first speaker).
        language: Language name such as "English", "Chinese", "Japanese"
            (empty to auto-detect).
        instruct: Optional delivery direction, e.g. "speak slowly and
            sadly" or "excited, like a sports announcer".
        format: wav, mp3, flac, or ogg (empty for the configured default).
        filename: Optional output file name; the extension is set by format.

    Returns:
        Dict with url (local HTTP link to the audio), path, filename,
        format, duration_seconds, sample_rate, speaker, model, chunks, and
        generation_seconds; or {"error": ...}.
    """
    return _publish(_voice.speak(text, speaker, language, instruct, format, filename))


@mcp.tool
@_errors_as_dict
def design_voice(text: str, description: str, language: str = "", format: str = "",
                 filename: str = "", save_as: str = "") -> dict:
    """Invent a new voice from a written description and speak text with it.

    Each call produces a different voice, even with the same description,
    so text is limited to 500 characters. To keep a designed voice, pass
    save_as: the clip is saved as a voice profile, and `clone_voice` with
    that profile then speaks any amount of text in the same voice.

    Args:
        text: What to say (at most 500 characters).
        description: The voice to create, e.g. "elderly British woman, calm
            and kind, slightly raspy" or "young energetic male, fast pace".
        language: Language name (empty to auto-detect).
        format: wav, mp3, flac, or ogg (empty for the configured default).
        filename: Optional output file name.
        save_as: Optional profile name to save this voice under.

    Returns:
        Dict with url, path, filename, format, duration_seconds,
        sample_rate, model, and (when save_as is set) profile; or
        {"error": ...}.
    """
    return _publish(_voice.design(text, description, language, format, filename, save_as))


@mcp.tool
@_errors_as_dict
def clone_voice(text: str, profile: str = "", ref_audio: str = "", ref_text: str = "",
                x_vector_only_mode: bool = False, language: str = "", format: str = "",
                filename: str = "") -> dict:
    """Speak text in a cloned voice, from a saved profile or a reference clip.

    Prefer a saved profile (see `list_voice_profiles`, `create_voice_profile`,
    or `design_voice` with save_as): it is faster and sounds consistent.
    Otherwise pass a 3-20 second reference clip and its exact transcript.
    Only clone voices you have permission to use.

    Args:
        text: What to say. Long text is split and joined automatically.
        profile: Saved voice profile name.
        ref_audio: Reference clip, used when no profile is given: a local
            file path, an http(s) URL, or a data:audio/...;base64 URL.
        ref_text: Exact transcript of ref_audio.
        x_vector_only_mode: Clone from the speaker embedding only, so no
            ref_text is needed (lower similarity).
        language: Language name (empty to auto-detect).
        format: wav, mp3, flac, or ogg (empty for the configured default).
        filename: Optional output file name.

    Returns:
        Dict with url, path, filename, format, duration_seconds,
        sample_rate, model, and profile; or {"error": ...}.
    """
    return _publish(_voice.clone(text, profile, ref_audio, ref_text, x_vector_only_mode,
                                 language, format, filename))


@mcp.tool
@_errors_as_dict
def create_voice_profile(name: str, ref_audio: str, ref_text: str = "",
                         x_vector_only_mode: bool = False, overwrite: bool = False) -> dict:
    """Save a reusable cloned voice from a short reference recording.

    Use a clean 3-20 second clip of one person speaking, with its exact
    transcript. Only clone voices you have permission to use.

    Args:
        name: Profile name (letters, numbers, dots, dashes, underscores).
        ref_audio: Local file path, http(s) URL, or data:audio/...;base64 URL.
        ref_text: Exact transcript of the clip.
        x_vector_only_mode: Skip the transcript and use only the speaker
            embedding (lower similarity).
        overwrite: Replace an existing profile with the same name.

    Returns:
        Dict with name, original_name, model_id, saved_at, ref_text, and
        x_vector_only_mode; or {"error": ...}.
    """
    return _voice.create_profile(name, ref_audio, ref_text, x_vector_only_mode, overwrite)


@mcp.tool
def list_voice_profiles() -> dict:
    """List saved voice profiles for `clone_voice`, newest first.

    Returns:
        Dict with profiles (list of name, original_name, model_id,
        saved_at, ref_text) and count.
    """
    profiles = _voice.profiles.list()
    return {"profiles": profiles, "count": len(profiles)}


@mcp.tool
@_errors_as_dict
def delete_voice_profile(name: str) -> dict:
    """Delete a saved voice profile.

    Args:
        name: Profile name.

    Returns:
        Dict with status and name; or {"error": ...}.
    """
    return {"status": "deleted", "name": _voice.profiles.delete(name)}


@mcp.tool
def list_speakers() -> dict:
    """List the preset speakers and languages available to `speak`.

    Loads the preset-voice model if it isn't loaded yet, which can take
    a while on first use.

    Returns:
        Dict with model, speakers (list of str), and languages (list of str).
    """
    return _voice.speakers()


@mcp.tool
def voice_status() -> dict:
    """Show the device, configured models, which are loaded, and storage paths.

    Does not load any model.

    Returns:
        Dict with device, loaded_models, max_loaded_models, models,
        output_dir, and profile_dir.
    """
    return _voice.status()


@mcp.tool
def unload_models() -> dict:
    """Free GPU/CPU memory by unloading all voice models.

    Useful when another local model needs the VRAM. Models reload
    automatically on the next generation.

    Returns:
        Dict with unloaded (list of model IDs).
    """
    return {"unloaded": _voice.models.unload_all()}


if __name__ == "__main__":
    import sys
    if sys.stdin.isatty():
        mcp.run(transport="http", host="127.0.0.1", port=9910, path="/mcp")
    else:
        mcp.run()
