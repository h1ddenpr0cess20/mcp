import os

import pytest
import soundfile as sf
import torch

from voice_client.client import CHUNK_CHARS
from voice_client.errors import VoiceError
from voice_client.models import DEFAULT_CLONE_MODEL, DEFAULT_CUSTOM_MODEL, DEFAULT_DESIGN_MODEL


def _last_model(client, model_id):
    return client.models._models[model_id]


class TestSpeak:
    def test_writes_wav_with_default_speaker(self, client):
        result = client.speak("Hello world.")
        assert result["speaker"] == "aiden"
        assert result["model"] == DEFAULT_CUSTOM_MODEL
        assert result["format"] == "wav"
        assert os.path.dirname(result["path"]) == client.output_dir
        info = sf.info(result["path"])
        assert info.samplerate == 24000
        assert result["duration_seconds"] == pytest.approx(info.duration, abs=0.01)

    def test_passes_speaker_language_and_instruct(self, client):
        client.speak("Hi.", speaker="Serena", language="English", instruct="whisper")
        _, kwargs = _last_model(client, DEFAULT_CUSTOM_MODEL).calls[-1]
        assert kwargs == {"text": "Hi.", "speaker": "Serena", "language": "English", "instruct": "whisper"}

    def test_language_defaults_to_auto_and_empty_instruct_is_none(self, client):
        client.speak("Hi.")
        _, kwargs = _last_model(client, DEFAULT_CUSTOM_MODEL).calls[-1]
        assert kwargs["language"] == "Auto"
        assert kwargs["instruct"] is None

    def test_unknown_speaker_lists_presets_and_saved_voices(self, client, ref_wav):
        with pytest.raises(VoiceError, match="Preset speakers: aiden, serena. Saved voices: none. .*save_as"):
            client.speak("Hi.", speaker="bob")
        client.create_profile("narrator", ref_wav, "words")
        with pytest.raises(VoiceError, match="Saved voices: narrator."):
            client.speak("Hi.", speaker="bob")

    def test_designed_voice_is_reusable_by_name(self, client):
        designed = client.design("Ahoy there.", "gruff sea captain", save_as="captain")
        assert "speak(speaker='captain')" in designed["usage"]
        result = client.speak("A much longer line for the captain to say.", speaker="captain")
        assert result["speaker"] == "captain"
        assert result["saved_voice"] is True
        assert result["model"] == DEFAULT_CLONE_MODEL
        kind, kwargs = _last_model(client, DEFAULT_CLONE_MODEL).calls[-1]
        assert kind == "clone" and "voice_clone_prompt" in kwargs
        assert "note" not in result

    def test_saved_voice_ignores_instruct_with_a_note(self, client, ref_wav):
        client.create_profile("narrator", ref_wav, "words")
        result = client.speak("Hi.", speaker="narrator", instruct="whisper")
        assert "instruct was ignored" in result["note"]

    def test_preset_speaker_still_uses_custom_model(self, client):
        result = client.speak("Hi.", speaker="serena")
        assert result["model"] == DEFAULT_CUSTOM_MODEL
        assert "saved_voice" not in result

    def test_speaker_that_is_not_a_valid_profile_name(self, client):
        with pytest.raises(VoiceError, match="Unknown speaker '///'"):
            client.speak("Hi.", speaker="///")

    def test_long_text_is_chunked_and_joined(self, client):
        sentence = "This is a sentence of moderate length. "
        text = sentence * 40
        result = client.speak(text)
        assert result["chunks"] > 1
        calls = _last_model(client, DEFAULT_CUSTOM_MODEL).calls
        assert all(len(kw["text"]) <= CHUNK_CHARS for _, kw in calls)
        # Fake audio is 10 samples per character, plus a gap between chunks.
        assert result["duration_seconds"] > len(text.strip()) * 10 / 24000

    def test_empty_text(self, client):
        with pytest.raises(VoiceError, match="empty"):
            client.speak("  ")

    def test_max_chars(self, client):
        client.max_chars = 10
        with pytest.raises(VoiceError, match="limit is 10"):
            client.speak("x" * 11)

    def test_format_and_filename(self, client):
        result = client.speak("Hi.", fmt="MP3", filename="../intro.wav")
        assert result["filename"] == "intro.mp3"
        assert result["path"] == os.path.join(client.output_dir, "intro.mp3")
        assert sf.info(result["path"]).format == "MP3"

    def test_bad_format(self, client):
        with pytest.raises(VoiceError, match="Unsupported format"):
            client.speak("Hi.", fmt="aac")


class TestDesign:
    def test_uses_design_model(self, client):
        result = client.design("Hello.", "deep calm narrator")
        assert result["model"] == DEFAULT_DESIGN_MODEL
        _, kwargs = _last_model(client, DEFAULT_DESIGN_MODEL).calls[-1]
        assert kwargs["instruct"] == "deep calm narrator"

    def test_requires_description(self, client):
        with pytest.raises(VoiceError, match="description is required"):
            client.design("Hello.", " ")

    def test_rejects_long_text_instead_of_chunking(self, client):
        with pytest.raises(VoiceError, match="design with save_as"):
            client.design("x" * (CHUNK_CHARS + 1), "voice")

    def test_save_as_creates_clone_profile_from_generated_clip(self, client):
        result = client.design("Hello there.", "bright voice", save_as="Narrator One")
        assert result["profile"]["name"] == "Narrator_One"
        assert result["profile"]["ref_text"] == "Hello there."
        _, kwargs = _last_model(client, DEFAULT_CLONE_MODEL).calls[-1]
        audio, sr = kwargs["ref_audio"]
        assert sr == 24000 and len(audio) == len("Hello there.") * 10
        assert client.profiles.exists("Narrator_One")

    def test_bad_save_as_fails_before_generating(self, client):
        with pytest.raises(VoiceError, match="Invalid profile name"):
            client.design("Hi.", "voice", save_as="///")
        assert client.models.loaded() == []


class TestClone:
    def test_from_reference_builds_prompt_once(self, client, ref_wav):
        text = "A sentence here. " * 60
        result = client.clone(text, ref_audio=ref_wav, ref_text="reference words")
        calls = _last_model(client, DEFAULT_CLONE_MODEL).calls
        assert [c[0] for c in calls].count("prompt") == 1
        assert result["chunks"] == [c[0] for c in calls].count("clone") > 1

    def test_reference_requires_transcript(self, client, ref_wav):
        with pytest.raises(VoiceError, match="ref_text"):
            client.clone("Hi.", ref_audio=ref_wav)

    def test_x_vector_only_needs_no_transcript(self, client, ref_wav):
        client.clone("Hi.", ref_audio=ref_wav, x_vector_only_mode=True)
        _, kwargs = _last_model(client, DEFAULT_CLONE_MODEL).calls[0]
        assert kwargs["x_vector_only_mode"] is True and kwargs["ref_text"] is None

    def test_requires_profile_or_reference(self, client):
        with pytest.raises(VoiceError, match="profile .* or ref_audio"):
            client.clone("Hi.")

    def test_from_profile_uses_profile_model(self, client, fake_model):
        client.profiles.save("small", [], "Qwen/Qwen3-TTS-12Hz-0.6B-Base", "x", False)
        result = client.clone("Hi.", profile="small")
        assert result["model"] == "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
        assert result["profile"] == "small"
        assert fake_model.loads[-1] == "Qwen/Qwen3-TTS-12Hz-0.6B-Base"

    def test_profile_cannot_point_at_an_arbitrary_model(self, client, fake_model):
        client.profiles.save("evil", [], "attacker/Qwen/Qwen3-TTS-12Hz-1.7B-Base", "x", False)
        with pytest.raises(VoiceError, match="not the configured clone model"):
            client.clone("Hi.", profile="evil")
        assert fake_model.loads == []

    def test_profile_may_use_configured_clone_model(self, client, fake_model):
        client.models.clone_model = "/models/my-base"
        client.profiles.save("local", [], "/models/my-base", "x", False)
        assert client.clone("Hi.", profile="local")["model"] == "/models/my-base"

    def test_unknown_profile(self, client):
        with pytest.raises(VoiceError, match="not found"):
            client.clone("Hi.", profile="ghost")


class TestProfiles:
    def test_create_list_delete(self, client, ref_wav):
        meta = client.create_profile("My Voice", ref_wav, "words")
        assert meta["name"] == "My_Voice"
        assert meta["original_name"] == "My Voice"
        listed = client.profiles.list()
        assert [p["name"] for p in listed] == ["My_Voice"]
        assert listed[0]["ref_text"] == "words"
        deleted = client.profiles.delete("My Voice")
        assert deleted == "My_Voice"
        assert client.profiles.list() == []

    def test_create_refuses_overwrite_unless_asked(self, client, ref_wav):
        client.create_profile("me", ref_wav, "one")
        with pytest.raises(VoiceError, match="already exists"):
            client.create_profile("me", ref_wav, "two")
        replaced = client.create_profile("me", ref_wav, "two", overwrite=True)
        assert replaced["ref_text"] == "two"

    def test_saved_prompt_round_trips_through_safe_load(self, client, ref_wav):
        client.create_profile("me", ref_wav, "words")
        data = client.profiles.load("me")
        item = data["prompt_items"][0]
        assert item.ref_text == "words"
        assert torch.equal(item.ref_spk_embedding, torch.ones(8))

    def test_load_rejects_arbitrary_pickles(self, client):
        class Evil:
            def __reduce__(self):
                return (os.system, ("echo pwned",))

        torch.save({"prompt_items": Evil()}, client.profiles.dir / "evil.pt")
        with pytest.raises(VoiceError, match="could not be loaded"):
            client.profiles.load("evil")

    def test_list_without_meta_file(self, client):
        torch.save({"prompt_items": []}, client.profiles.dir / "bare.pt")
        assert client.profiles.list()[0]["name"] == "bare"

    def test_delete_missing(self, client):
        with pytest.raises(VoiceError, match="not found"):
            client.profiles.delete("nope")


class TestModels:
    def test_lru_eviction(self, client, fake_model):
        client.models.max_loaded = 1
        client.speak("Hi.")
        client.design("Hi.", "voice")
        assert client.models.loaded() == [DEFAULT_DESIGN_MODEL]
        client.speak("Hi.")
        assert fake_model.loads == [DEFAULT_CUSTOM_MODEL, DEFAULT_DESIGN_MODEL, DEFAULT_CUSTOM_MODEL]

    def test_reuses_loaded_model(self, client, fake_model):
        client.speak("Hi.")
        client.speak("Again.")
        assert fake_model.loads == [DEFAULT_CUSTOM_MODEL]

    def test_cpu_loads_float32_without_flash(self, client):
        client.speak("Hi.")
        kwargs = _last_model(client, DEFAULT_CUSTOM_MODEL).load_kwargs
        assert kwargs == {"device_map": "cpu", "dtype": torch.float32}

    def test_flash_and_model_overrides(self, monkeypatch, voice_env, fake_model):
        monkeypatch.setenv("QWEN_TTS_USE_FLASH", "true")
        monkeypatch.setenv("QWEN_TTS_MODEL", "local/custom")
        monkeypatch.setenv("QWEN_TTS_DEVICE", "cuda:1")
        from voice_client import VoiceClient

        client = VoiceClient()
        model = client.models.get(client.models.custom_model)
        assert model.model_id == "local/custom"
        assert model.load_kwargs["attn_implementation"] == "flash_attention_2"
        assert model.load_kwargs["dtype"] == torch.bfloat16

    def test_unload_all(self, client):
        client.speak("Hi.")
        assert client.models.unload_all() == [DEFAULT_CUSTOM_MODEL]
        assert client.models.loaded() == []

    def test_status_does_not_load(self, client, fake_model):
        status = client.status()
        assert status["device"] == "cpu"
        assert status["loaded_models"] == []
        assert fake_model.loads == []

    def test_speakers_include_saved_voices(self, client, ref_wav):
        client.create_profile("narrator", ref_wav, "words")
        result = client.speakers()
        assert result["speakers"] == ["aiden", "serena"]
        assert result["saved_voices"] == ["narrator"]


def test_calls_match_real_qwen_tts_signatures(client, ref_wav):
    """Guards the fake: every call the client makes must bind to the real API."""
    import inspect

    from qwen_tts import Qwen3TTSModel

    client.models.max_loaded = 5
    client.speak("Hi.", instruct="calm")
    client.design("Hi.", "voice", save_as="v")
    client.clone("Hi.", profile="v")
    client.clone("Hi.", ref_audio=ref_wav, ref_text="words")
    methods = {
        "custom": Qwen3TTSModel.generate_custom_voice,
        "design": Qwen3TTSModel.generate_voice_design,
        "clone": Qwen3TTSModel.generate_voice_clone,
        "prompt": Qwen3TTSModel.create_voice_clone_prompt,
    }
    seen = set()
    for model in client.models._models.values():
        for kind, kwargs in model.calls:
            inspect.signature(methods[kind]).bind(None, **kwargs)
            seen.add(kind)
    assert seen == set(methods)
