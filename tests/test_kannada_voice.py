"""Unit tests for KannadaVoiceEngine caching and non-blocking queue."""

import tempfile
from pathlib import Path

from backend.kannada_voice import KannadaVoiceEngine


def test_kannada_voice_engine_queue_and_cache(tmp_path: Path):
    engine = KannadaVoiceEngine(cache_dir=tmp_path)
    try:
        # Pre-seed a cached file to test offline cache hit without network
        sample_text = "ನಿಲ್ಲಲಾಗಿದೆ."
        cached = engine._cache_path(sample_text)
        cached.write_bytes(b"FAKE_MP3_HEADER")

        resolved = engine.synthesize_to_cache(sample_text)
        assert resolved == cached

        engine.speak(sample_text)
        assert engine.last_error is not None  # No crash even if fake mp3 fails mixer
    finally:
        engine.shutdown()
