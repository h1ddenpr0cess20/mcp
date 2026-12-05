"""Saved voice-clone profiles.

A profile is the clone prompt (speaker embedding + reference codes) computed
once from a reference clip, so later generations skip re-encoding the audio.
The on-disk format (``<name>.pt`` + ``<name>.meta.json``) is the same as
qwen-tts-webui's, so a ``voices/`` folder from that app can be reused as is.
"""

import json
import os
import re
import time
from pathlib import Path

from .errors import VoiceError


def _deps():
    import torch
    from qwen_tts import VoiceClonePromptItem

    return torch, VoiceClonePromptItem


def sanitize_name(name: str) -> str:
    """Turn a display name into a safe file stem."""
    base = (name or "").strip()
    if base.lower().endswith(".pt"):
        base = base[:-3]
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    if not safe:
        raise VoiceError("Invalid profile name. Use letters, numbers, dots, dashes, or underscores.")
    return safe[:64]


class ProfileStore:
    def __init__(self, directory: str | None = None):
        self.dir = Path(
            directory or os.path.expanduser(os.getenv("VOICE_PROFILE_DIR", "~/.voice_mcp/voices"))
        )
        self.dir.mkdir(parents=True, exist_ok=True)

    def _paths(self, name: str) -> tuple[Path, Path]:
        safe = sanitize_name(name)
        return self.dir / f"{safe}.pt", self.dir / f"{safe}.meta.json"

    def exists(self, name: str) -> bool:
        return self._paths(name)[0].exists()

    def save(self, name: str, prompt_items: object, model_id: str, ref_text: str | None,
             x_vector_only_mode: bool) -> dict:
        torch, _ = _deps()
        safe = sanitize_name(name)
        pt_path, meta_path = self._paths(safe)
        meta = {
            "name": safe,
            "original_name": name,
            "model_id": model_id,
            "saved_at": time.time(),
            "ref_text": ref_text or None,
            "x_vector_only_mode": x_vector_only_mode,
        }
        torch.save({"prompt_items": prompt_items, **meta}, pt_path)
        meta_path.write_text(json.dumps(meta))
        return meta

    def load(self, name: str) -> dict:
        """Load a profile. Uses torch's restricted unpickler (``weights_only=True``)
        so a tampered ``.pt`` file cannot run code."""
        torch, VoiceClonePromptItem = _deps()
        pt_path, _ = self._paths(name)
        if not pt_path.exists():
            raise VoiceError(f"Voice profile '{name}' not found. Use list_voice_profiles to see saved voices.")
        try:
            with torch.serialization.safe_globals([VoiceClonePromptItem]):
                data = torch.load(pt_path, map_location="cpu", weights_only=True)
        except Exception as exc:
            raise VoiceError(f"Voice profile '{name}' could not be loaded; it may be corrupted ({exc}).") from exc
        if not isinstance(data, dict) or "prompt_items" not in data:
            raise VoiceError(f"Voice profile '{name}' is corrupted (no clone prompt).")
        return data

    def list(self) -> list[dict]:
        items = []
        for pt in self.dir.glob("*.pt"):
            meta_path = pt.with_name(f"{pt.stem}.meta.json")
            meta: dict = {}
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text())
                except (OSError, ValueError):
                    meta = {}
            items.append({
                "name": pt.stem,
                "original_name": meta.get("original_name") or pt.stem,
                "model_id": meta.get("model_id"),
                "saved_at": meta.get("saved_at"),
                "ref_text": meta.get("ref_text"),
            })
        return sorted(items, key=lambda x: x.get("saved_at") or 0, reverse=True)

    def delete(self, name: str) -> str:
        pt_path, meta_path = self._paths(name)
        if not pt_path.exists() and not meta_path.exists():
            raise VoiceError(f"Voice profile '{name}' not found.")
        for path in (pt_path, meta_path):
            path.unlink(missing_ok=True)
        return pt_path.stem
