"""Shared fixtures.

Real torch and qwen_tts are imported (profiles are saved and loaded for
real), but Qwen3TTSModel is replaced with a fake so no weights download.
"""

import numpy as np
import pytest
import torch
from qwen_tts import VoiceClonePromptItem

SAMPLE_RATE = 24000


class FakeModel:
    """Stands in for Qwen3TTSModel: returns short tones and records calls."""

    def __init__(self, model_id, **kwargs):
        self.model_id = model_id
        self.load_kwargs = kwargs
        self.calls = []

    @classmethod
    def from_pretrained(cls, model_id, **kwargs):
        cls.loads.append(model_id)
        return cls(model_id, **kwargs)

    def get_supported_speakers(self):
        return ["aiden", "serena"] if "CustomVoice" in self.model_id else None

    def get_supported_languages(self):
        return ["auto", "chinese", "english"]

    def _tone(self, text):
        return [np.full(len(text) * 10, 0.1, dtype=np.float32)], SAMPLE_RATE

    def generate_custom_voice(self, **kwargs):
        self.calls.append(("custom", kwargs))
        return self._tone(kwargs["text"])

    def generate_voice_design(self, **kwargs):
        self.calls.append(("design", kwargs))
        return self._tone(kwargs["text"])

    def generate_voice_clone(self, **kwargs):
        self.calls.append(("clone", kwargs))
        return self._tone(kwargs["text"])

    def create_voice_clone_prompt(self, **kwargs):
        self.calls.append(("prompt", kwargs))
        return [VoiceClonePromptItem(
            ref_code=torch.zeros(4, 16, dtype=torch.long),
            ref_spk_embedding=torch.ones(8),
            x_vector_only_mode=kwargs["x_vector_only_mode"],
            icl_mode=not kwargs["x_vector_only_mode"],
            ref_text=kwargs["ref_text"],
        )]


@pytest.fixture
def fake_model(monkeypatch):
    FakeModel.loads = []
    monkeypatch.setattr("voice_client.models._deps", lambda: (torch, FakeModel))
    return FakeModel


@pytest.fixture
def voice_env(monkeypatch, tmp_path):
    for name in ("QWEN_TTS_MODEL", "QWEN_TTS_CUSTOM_MODEL", "QWEN_TTS_VD_MODEL", "QWEN_TTS_CLONE_MODEL",
                 "QWEN_TTS_USE_FLASH", "QWEN_TTS_MAX_LOADED", "VOICE_FORMAT", "VOICE_MAX_CHARS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("QWEN_TTS_DEVICE", "cpu")
    monkeypatch.setenv("FILES_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("VOICE_PROFILE_DIR", str(tmp_path / "voices"))
    return tmp_path


@pytest.fixture
def client(voice_env, fake_model):
    from voice_client import VoiceClient

    return VoiceClient()


@pytest.fixture
def ref_wav(tmp_path):
    """A one-second stereo WAV, to check reference audio is mixed to mono."""
    import soundfile as sf

    path = tmp_path / "ref.wav"
    sf.write(path, np.zeros((16000, 2), dtype=np.float32), 16000)
    return str(path)
