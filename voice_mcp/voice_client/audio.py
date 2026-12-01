"""Audio input/output and text chunking helpers."""

import base64
import io
import os
import re
import urllib.request
from urllib.parse import urlparse

import numpy as np
import soundfile as sf

from .errors import VoiceError

# libsndfile formats that soundfile can write without ffmpeg.
OUTPUT_FORMATS = {
    "wav": {"format": "WAV", "subtype": "PCM_16"},
    "flac": {"format": "FLAC", "subtype": "PCM_16"},
    "ogg": {"format": "OGG", "subtype": "VORBIS"},
    "mp3": {"format": "MP3", "subtype": "MPEG_LAYER_III"},
}

# Reference clips are a few seconds of speech; anything far beyond that is a mistake.
MAX_REFERENCE_BYTES = 50 * 1024 * 1024


def _decode_audio_bytes(data: bytes) -> tuple[np.ndarray, int]:
    try:
        audio, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
    except Exception as exc:
        raise VoiceError(f"Could not decode reference audio ({exc}). Use WAV, FLAC, OGG, or MP3.") from exc
    if audio.ndim > 1:
        audio = np.mean(audio, axis=-1)
    if audio.size == 0:
        raise VoiceError("Reference audio is empty.")
    return audio.astype(np.float32), int(sr)


def load_reference_audio(source: str, timeout: float = 60) -> tuple[np.ndarray, int]:
    """Load reference audio for voice cloning as a mono float32 waveform.

    Accepts a local file path, an http(s) URL, or a base64 ``data:audio/...`` URL.
    Audio is decoded here (rather than handing the string to qwen-tts) so that
    URL downloads honor a timeout and a size cap.
    """
    source = (source or "").strip()
    if not source:
        raise VoiceError("Reference audio is required.")

    if source.startswith("data:"):
        if ";base64," not in source:
            raise VoiceError("Data URLs must be base64-encoded (data:audio/wav;base64,...).")
        try:
            data = base64.b64decode(source.split(";base64,", 1)[1], validate=True)
        except Exception as exc:
            raise VoiceError("Invalid base64 in data URL.") from exc
        return _decode_audio_bytes(data)

    parsed = urlparse(source)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        try:
            with urllib.request.urlopen(source, timeout=timeout) as resp:
                data = resp.read(MAX_REFERENCE_BYTES + 1)
        except Exception as exc:
            raise VoiceError(f"Could not download reference audio: {exc}") from exc
        if len(data) > MAX_REFERENCE_BYTES:
            raise VoiceError("Reference audio is larger than 50 MB; use a short clip (3-20 seconds).")
        return _decode_audio_bytes(data)

    path = os.path.expanduser(source)
    if not os.path.isfile(path):
        raise VoiceError(f"Reference audio file not found: {source}")
    if os.path.getsize(path) > MAX_REFERENCE_BYTES:
        raise VoiceError("Reference audio is larger than 50 MB; use a short clip (3-20 seconds).")
    with open(path, "rb") as f:
        return _decode_audio_bytes(f.read())


def write_audio(path: str, audio: np.ndarray, sample_rate: int, fmt: str) -> None:
    """Write a waveform to ``path`` in the given output format."""
    spec = OUTPUT_FORMATS.get(fmt)
    if spec is None:
        raise VoiceError(f"Unsupported format '{fmt}'. Choose one of: {', '.join(OUTPUT_FORMATS)}.")
    try:
        sf.write(path, audio, sample_rate, format=spec["format"], subtype=spec["subtype"])
    except Exception as exc:
        if os.path.exists(path):
            os.remove(path)
        raise VoiceError(f"Could not write {fmt} audio ({exc}). Try format='wav'.") from exc


def split_text_chunks(text: str, limit: int = 500) -> list[str]:
    """Split text into chunks of at most ``limit`` characters.

    Prefers sentence boundaries, falls back to word boundaries for sentences
    that are too long on their own, and hard-splits single tokens longer than
    the limit (e.g. long URLs) so generation never fails on chunking.
    """
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []

    def by_words(segment: str) -> list[str]:
        parts: list[str] = []
        current = ""
        for tok in segment.split():
            while len(tok) > limit:
                if current:
                    parts.append(current)
                    current = ""
                parts.append(tok[:limit])
                tok = tok[limit:]
            if not current:
                current = tok
            elif len(current) + 1 + len(tok) <= limit:
                current = f"{current} {tok}"
            else:
                parts.append(current)
                current = tok
        if current:
            parts.append(current)
        return parts

    sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", text) if s.strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        pieces = by_words(sentence) if len(sentence) > limit else [sentence]
        for piece in pieces:
            if not current:
                current = piece
            elif len(current) + 1 + len(piece) <= limit:
                current = f"{current} {piece}"
            else:
                chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return chunks
