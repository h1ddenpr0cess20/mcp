"""Lazy, cached loading of Qwen3-TTS models.

torch and qwen_tts are imported on first use, not at import time, so the
server starts instantly and the tests can run against fakes.
"""

import gc
import os
import re
import threading
from collections import OrderedDict

from .errors import VoiceError

DEFAULT_CUSTOM_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
DEFAULT_DESIGN_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
DEFAULT_CLONE_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
# Official clone (Base) checkpoints. A profile may name one of these, or the
# configured clone model, and nothing else.
OFFICIAL_CLONE_MODEL = re.compile(r"Qwen/Qwen3-TTS-12Hz-(0\.6B|1\.7B)-Base")


def _deps():
    try:
        import torch
        from qwen_tts import Qwen3TTSModel
    except ImportError as exc:  # pragma: no cover - only hit on a broken install
        raise RuntimeError("qwen-tts and torch are required: pip install -r voice_mcp/requirements.txt") from exc
    return torch, Qwen3TTSModel


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


class ModelManager:
    """Loads models on demand and keeps the most recently used ones in memory."""

    def __init__(self):
        self.custom_model = (
            os.getenv("QWEN_TTS_CUSTOM_MODEL") or os.getenv("QWEN_TTS_MODEL") or DEFAULT_CUSTOM_MODEL
        )
        self.design_model = os.getenv("QWEN_TTS_VD_MODEL") or DEFAULT_DESIGN_MODEL
        self.clone_model = os.getenv("QWEN_TTS_CLONE_MODEL") or DEFAULT_CLONE_MODEL
        self.use_flash = _env_flag("QWEN_TTS_USE_FLASH")
        self.max_loaded = max(1, int(os.getenv("QWEN_TTS_MAX_LOADED", "2")))
        self._device = os.getenv("QWEN_TTS_DEVICE", "").strip() or None
        self._models: OrderedDict[str, object] = OrderedDict()
        # One generation at a time: models share a single GPU, and qwen-tts is
        # not documented as thread-safe.
        self.lock = threading.RLock()

    @property
    def device(self) -> str:
        if self._device is None:
            torch, _ = _deps()
            if torch.cuda.is_available():
                self._device = "cuda:0"
            elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
                self._device = "mps"
            else:
                self._device = "cpu"
        return self._device

    def _dtype(self):
        torch, _ = _deps()
        if self.device.startswith(("cuda", "mps")):
            return torch.bfloat16
        return torch.float32

    def get(self, model_id: str):
        """Return a loaded model, loading (and evicting the oldest) if needed.

        Callers must hold ``self.lock``.
        """
        if model_id in self._models:
            self._models.move_to_end(model_id)
            return self._models[model_id]

        while len(self._models) >= self.max_loaded:
            self._evict_oldest()

        _, Qwen3TTSModel = _deps()
        kwargs = {"device_map": self.device, "dtype": self._dtype()}
        if self.use_flash:
            kwargs["attn_implementation"] = "flash_attention_2"
        model = Qwen3TTSModel.from_pretrained(model_id, **kwargs)
        self._models[model_id] = model
        return model

    def _evict_oldest(self) -> None:
        self._models.popitem(last=False)
        self._free_memory()

    def _free_memory(self) -> None:
        gc.collect()
        torch, _ = _deps()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def check_profile_model(self, model_id: str) -> str:
        """Refuse to load a model named by a profile unless it is trusted.

        A profile file names the model that built it, and loading a model runs
        its config through transformers, whose pinned version has known
        code-execution bugs for malicious configs. So an edited profile must
        not be able to make the server download an arbitrary repository.
        """
        if model_id == self.clone_model or OFFICIAL_CLONE_MODEL.fullmatch(model_id):
            return model_id
        raise VoiceError(
            f"This profile was built with '{model_id}', which is not the configured clone model "
            f"('{self.clone_model}') or an official Qwen3-TTS Base model. Set QWEN_TTS_CLONE_MODEL "
            "to that model if you trust it, or re-create the profile."
        )

    def loaded(self) -> list[str]:
        return list(self._models)

    def unload_all(self) -> list[str]:
        with self.lock:
            unloaded = list(self._models)
            self._models.clear()
            if unloaded:
                self._free_memory()
            return unloaded
