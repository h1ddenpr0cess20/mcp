"""Speech generation: preset speakers, designed voices, and cloned voices."""

import os
import re
import time
import uuid

import numpy as np

from .audio import OUTPUT_FORMATS, load_reference_audio, split_text_chunks, write_audio
from .errors import VoiceError
from .models import ModelManager
from .profiles import ProfileStore, sanitize_name

# Qwen3-TTS quality drops on long inputs; the web UI used the same per-call cap.
CHUNK_CHARS = 500
# Silence inserted between chunks so sentences don't run together.
CHUNK_GAP_SECONDS = 0.15


class VoiceClient:
    def __init__(self, models: ModelManager | None = None, profiles: ProfileStore | None = None,
                 output_dir: str | None = None):
        self.models = models or ModelManager()
        self.profiles = profiles or ProfileStore()
        self.output_dir = output_dir or os.path.expanduser(os.getenv("FILES_DIR", "~/mcp-files"))
        os.makedirs(self.output_dir, exist_ok=True)
        self.max_chars = int(os.getenv("VOICE_MAX_CHARS", "20000"))
        self.default_format = os.getenv("VOICE_FORMAT", "wav").lower()
        self.download_timeout = float(os.getenv("VOICE_DOWNLOAD_TIMEOUT", "60"))

    # ── helpers ────────────────────────────────────────────────────────

    def _check_text(self, text: str, chunk: bool) -> list[str]:
        text = (text or "").strip()
        if not text:
            raise VoiceError("Text is empty.")
        if len(text) > self.max_chars:
            raise VoiceError(f"Text is {len(text)} characters; the limit is {self.max_chars} (VOICE_MAX_CHARS).")
        if not chunk:
            if len(text) > CHUNK_CHARS:
                raise VoiceError(
                    f"Voice design takes at most {CHUNK_CHARS} characters, because each call designs a new "
                    "voice. For longer text, design with save_as, then use clone_voice with that profile."
                )
            return [text]
        return split_text_chunks(text, CHUNK_CHARS)

    def _output_path(self, mode: str, fmt: str, filename: str) -> tuple[str, str]:
        fmt = (fmt or self.default_format).lower().lstrip(".")
        if fmt not in OUTPUT_FORMATS:
            raise VoiceError(f"Unsupported format '{fmt}'. Choose one of: {', '.join(OUTPUT_FORMATS)}.")
        if filename:
            stem = os.path.splitext(os.path.basename(filename))[0]
            stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem).strip("._") or mode
        else:
            stem = f"voice_{mode}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        name = f"{stem}.{fmt}"
        return os.path.join(self.output_dir, name), fmt

    @staticmethod
    def _language(language: str) -> str:
        return language.strip() if language and language.strip() else "Auto"

    @staticmethod
    def _join(parts: list[np.ndarray], sample_rates: list[int]) -> tuple[np.ndarray, int]:
        if not parts:
            raise VoiceError("The model returned no audio.")
        sr = sample_rates[0]
        if any(r != sr for r in sample_rates):
            raise VoiceError("Sample rate changed between chunks.")
        gap = np.zeros(int(sr * CHUNK_GAP_SECONDS), dtype=np.float32)
        joined: list[np.ndarray] = []
        for i, part in enumerate(parts):
            if i:
                joined.append(gap)
            joined.append(np.asarray(part, dtype=np.float32).reshape(-1))
        return np.concatenate(joined), sr

    def _run(self, chunks: list[str], generate) -> tuple[np.ndarray, int]:
        parts, rates = [], []
        for chunk in chunks:
            wavs, sr = generate(chunk)
            parts.append(wavs[0])
            rates.append(int(sr))
        return self._join(parts, rates)

    def _save(self, audio: np.ndarray, sr: int, mode: str, fmt: str, filename: str, model_id: str,
              chunks: int, started: float) -> dict:
        path, fmt = self._output_path(mode, fmt, filename)
        write_audio(path, audio, sr, fmt)
        return {
            "path": path,
            "filename": os.path.basename(path),
            "format": fmt,
            "duration_seconds": round(len(audio) / sr, 2),
            "sample_rate": sr,
            "model": model_id,
            "chunks": chunks,
            "generation_seconds": round(time.monotonic() - started, 2),
        }

    # ── generation ─────────────────────────────────────────────────────

    def speak(self, text: str, speaker: str = "", language: str = "", instruct: str = "",
              fmt: str = "", filename: str = "") -> dict:
        """Generate speech with a preset speaker, or with a saved voice profile.

        A saved voice (from design_voice with save_as, or create_voice_profile)
        is used when speaker names one, so callers don't need to know which
        tool made the voice. Saved voices take precedence over presets.
        """
        if speaker and self._saved_voice(speaker):
            result = self.clone(text, profile=speaker, language=language, fmt=fmt, filename=filename)
            result["speaker"] = result.pop("profile")
            result["saved_voice"] = True
            if instruct:
                result["note"] = "instruct was ignored: saved voices use the clone model, which takes no delivery directions."
            return result
        started = time.monotonic()
        chunks = self._check_text(text, chunk=True)
        model_id = self.models.custom_model
        with self.models.lock:
            model = self.models.get(model_id)
            supported = model.get_supported_speakers() or []
            if not speaker:
                if not supported:
                    raise VoiceError(f"Model '{model_id}' has no preset speakers.")
                speaker = supported[0]
            elif supported and speaker.lower() not in {s.lower() for s in supported}:
                saved = [p["name"] for p in self.profiles.list()]
                raise VoiceError(
                    f"Unknown speaker '{speaker}'. Preset speakers: {', '.join(supported)}. "
                    f"Saved voices: {', '.join(saved) or 'none'}. A voice from design_voice "
                    "is only saved when save_as is set."
                )
            audio, sr = self._run(chunks, lambda c: model.generate_custom_voice(
                text=c, speaker=speaker, language=self._language(language), instruct=instruct or None,
            ))
        result = self._save(audio, sr, "speak", fmt, filename, model_id, len(chunks), started)
        result["speaker"] = speaker
        return result

    def _saved_voice(self, name: str) -> bool:
        try:
            return self.profiles.exists(name)
        except VoiceError:  # not a valid profile name, so not a saved voice
            return False

    def design(self, text: str, description: str, language: str = "", fmt: str = "",
               filename: str = "", save_as: str = "") -> dict:
        """Generate speech in a new voice described in natural language."""
        started = time.monotonic()
        if not (description or "").strip():
            raise VoiceError("A voice description is required, e.g. 'warm, low-pitched male narrator'.")
        chunks = self._check_text(text, chunk=False)
        if save_as:
            sanitize_name(save_as)  # fail before generating, not after
        model_id = self.models.design_model
        with self.models.lock:
            model = self.models.get(model_id)
            audio, sr = self._run(chunks, lambda c: model.generate_voice_design(
                text=c, instruct=description.strip(), language=self._language(language),
            ))
        result = self._save(audio, sr, "design", fmt, filename, model_id, len(chunks), started)
        if save_as:
            # Qwen's recommended "design, then clone" flow: the designed clip and
            # its text become the reference for a reusable clone profile.
            result["profile"] = self._create_profile(save_as, (audio, sr), chunks[0], False)
            name = result["profile"]["name"]
            result["usage"] = f"Saved. Reuse this voice with speak(speaker='{name}') or clone_voice(profile='{name}')."
        return result

    def clone(self, text: str, profile: str = "", ref_audio: str = "", ref_text: str = "",
              x_vector_only_mode: bool = False, language: str = "", fmt: str = "",
              filename: str = "") -> dict:
        """Generate speech in a cloned voice, from a saved profile or a reference clip."""
        started = time.monotonic()
        chunks = self._check_text(text, chunk=True)
        if profile:
            data = self.profiles.load(profile)
            model_id = self.models.check_profile_model(data.get("model_id") or self.models.clone_model)
            with self.models.lock:
                model = self.models.get(model_id)
                audio, sr = self._run(chunks, lambda c: model.generate_voice_clone(
                    text=c, language=self._language(language), voice_clone_prompt=data["prompt_items"],
                ))
        else:
            if not ref_audio:
                raise VoiceError("Pass either profile (a saved voice) or ref_audio (a reference clip).")
            if not x_vector_only_mode and not ref_text:
                raise VoiceError("ref_text (the exact transcript of ref_audio) is required unless x_vector_only_mode is true.")
            ref = load_reference_audio(ref_audio, self.download_timeout)
            model_id = self.models.clone_model
            with self.models.lock:
                model = self.models.get(model_id)
                # Build the prompt once instead of re-encoding the clip per chunk.
                prompt = model.create_voice_clone_prompt(
                    ref_audio=ref, ref_text=ref_text or None, x_vector_only_mode=x_vector_only_mode,
                )
                audio, sr = self._run(chunks, lambda c: model.generate_voice_clone(
                    text=c, language=self._language(language), voice_clone_prompt=prompt,
                ))
        result = self._save(audio, sr, "clone", fmt, filename, model_id, len(chunks), started)
        if profile:
            result["profile"] = sanitize_name(profile)
        return result

    # ── profiles ───────────────────────────────────────────────────────

    def _create_profile(self, name: str, ref, ref_text: str, x_vector_only_mode: bool,
                        overwrite: bool = False) -> dict:
        if self.profiles.exists(name) and not overwrite:
            raise VoiceError(f"Voice profile '{sanitize_name(name)}' already exists. Pass overwrite=true to replace it.")
        model_id = self.models.clone_model
        with self.models.lock:
            model = self.models.get(model_id)
            prompt = model.create_voice_clone_prompt(
                ref_audio=ref, ref_text=ref_text or None, x_vector_only_mode=x_vector_only_mode,
            )
        return self.profiles.save(name, prompt, model_id, ref_text, x_vector_only_mode)

    def create_profile(self, name: str, ref_audio: str, ref_text: str = "",
                       x_vector_only_mode: bool = False, overwrite: bool = False) -> dict:
        sanitize_name(name)
        if not x_vector_only_mode and not ref_text:
            raise VoiceError("ref_text (the exact transcript of ref_audio) is required unless x_vector_only_mode is true.")
        ref = load_reference_audio(ref_audio, self.download_timeout)
        return self._create_profile(name, ref, ref_text, x_vector_only_mode, overwrite)

    # ── info ───────────────────────────────────────────────────────────

    def speakers(self) -> dict:
        model_id = self.models.custom_model
        with self.models.lock:
            model = self.models.get(model_id)
            speakers = model.get_supported_speakers() or []
            languages = model.get_supported_languages() or []
        saved = [p["name"] for p in self.profiles.list()]
        return {"model": model_id, "speakers": speakers, "saved_voices": saved, "languages": languages}

    def status(self) -> dict:
        return {
            "device": self.models.device,
            "loaded_models": self.models.loaded(),
            "max_loaded_models": self.models.max_loaded,
            "models": {
                "speak": self.models.custom_model,
                "design_voice": self.models.design_model,
                "clone_voice": self.models.clone_model,
            },
            "output_dir": self.output_dir,
            "profile_dir": str(self.profiles.dir),
        }
