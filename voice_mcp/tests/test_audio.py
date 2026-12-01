import base64

import numpy as np
import pytest
import soundfile as sf

from voice_client.audio import load_reference_audio, split_text_chunks, write_audio
from voice_client.errors import VoiceError


class TestSplitTextChunks:
    def test_short_text_is_one_chunk(self):
        assert split_text_chunks("Hello there.", 500) == ["Hello there."]

    def test_empty_text_has_no_chunks(self):
        assert split_text_chunks("   ", 500) == []

    def test_groups_sentences_under_limit(self):
        text = "One two. Three four. Five six."
        assert split_text_chunks(text, 20) == ["One two. Three four.", "Five six."]

    def test_long_sentence_falls_back_to_words(self):
        text = "word " * 30
        chunks = split_text_chunks(text, 22)
        assert all(len(c) <= 22 for c in chunks)
        assert " ".join(chunks).split() == text.split()

    def test_token_longer_than_limit_is_hard_split(self):
        token = "x" * 25
        chunks = split_text_chunks(f"Go to {token} now.", 10)
        assert all(len(c) <= 10 for c in chunks)
        assert "".join(chunks).replace(" ", "") == f"Goto{token}now."

    def test_cjk_sentence_boundaries(self):
        text = "你好。" * 5
        chunks = split_text_chunks(text, 6)
        assert all(len(c) <= 6 for c in chunks)


class TestLoadReferenceAudio:
    def test_local_file_is_mixed_to_mono(self, ref_wav):
        audio, sr = load_reference_audio(ref_wav)
        assert sr == 16000
        assert audio.ndim == 1
        assert audio.dtype == np.float32

    def test_data_url(self, ref_wav):
        with open(ref_wav, "rb") as f:
            url = "data:audio/wav;base64," + base64.b64encode(f.read()).decode()
        audio, sr = load_reference_audio(url)
        assert sr == 16000 and len(audio) == 16000

    def test_missing_file(self, tmp_path):
        with pytest.raises(VoiceError, match="not found"):
            load_reference_audio(str(tmp_path / "nope.wav"))

    def test_undecodable_file(self, tmp_path):
        bad = tmp_path / "bad.wav"
        bad.write_bytes(b"not audio")
        with pytest.raises(VoiceError, match="Could not decode"):
            load_reference_audio(str(bad))

    def test_data_url_without_base64(self):
        with pytest.raises(VoiceError, match="base64"):
            load_reference_audio("data:audio/wav,abc")

    def test_url_download_uses_timeout(self, mocker, ref_wav):
        with open(ref_wav, "rb") as f:
            payload = f.read()
        resp = mocker.MagicMock()
        resp.__enter__.return_value.read.return_value = payload
        urlopen = mocker.patch("voice_client.audio.urllib.request.urlopen", return_value=resp)
        audio, sr = load_reference_audio("https://example.com/ref.wav", timeout=7)
        assert urlopen.call_args.kwargs["timeout"] == 7
        assert sr == 16000

    def test_empty_source(self):
        with pytest.raises(VoiceError, match="required"):
            load_reference_audio("")


class TestWriteAudio:
    @pytest.mark.parametrize("fmt", ["wav", "flac", "ogg", "mp3"])
    def test_formats_round_trip(self, tmp_path, fmt):
        path = tmp_path / f"out.{fmt}"
        tone = 0.2 * np.sin(np.linspace(0, 440 * 2 * np.pi, 24000)).astype(np.float32)
        write_audio(str(path), tone, 24000, fmt)
        info = sf.info(str(path))
        assert info.samplerate == 24000
        assert info.duration == pytest.approx(1.0, abs=0.1)

    def test_unknown_format(self, tmp_path):
        with pytest.raises(VoiceError, match="Unsupported format"):
            write_audio(str(tmp_path / "x.aac"), np.zeros(10, dtype=np.float32), 24000, "aac")
