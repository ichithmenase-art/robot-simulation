"""Kannada text-to-speech engine using gTTS and non-blocking pygame.mixer."""

from __future__ import annotations

import hashlib
import queue
import threading
import time
from pathlib import Path
from typing import Optional

from backend import config

try:
    from gtts import gTTS
except ImportError:
    gTTS = None  # type: ignore

try:
    import pygame
except ImportError:
    pygame = None  # type: ignore


class KannadaVoiceEngine:
    """Non-blocking Kannada TTS engine with local MP3 caching."""

    def __init__(self, cache_dir: Path = config.AUDIO_CACHE_DIR) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._queue: queue.Queue[Optional[str]] = queue.Queue()
        self._lock = threading.Lock()
        self._running = True
        self._mixer_ready = False

        self.is_speaking: bool = False
        self.current_text: str = ""
        self.last_error: str = ""

        self._init_mixer()
        self._worker = threading.Thread(
            target=self._speech_loop,
            name="KannadaTTSWorker",
            daemon=True,
        )
        self._worker.start()

    def _init_mixer(self) -> None:
        if pygame is None:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self._mixer_ready = True
        except Exception as exc:
            self._mixer_ready = False
            self.last_error = f"Audio output unavailable: {exc}"

    def _cache_path(self, text: str, lang: str = "kn") -> Path:
        digest = hashlib.sha256(f"{lang}:{text}".encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"{lang}_{digest}.mp3"

    def speak(self, text: str, interrupt: bool = True, lang: str = "kn") -> None:
        """Queue text to be spoken asynchronously in Kannada ('kn') or English ('en')."""
        if not text:
            return
        if interrupt:
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
            if self._mixer_ready and pygame is not None:
                try:
                    pygame.mixer.music.stop()
                except Exception:
                    pass
        self._queue.put((text, lang))

    def synthesize_to_cache(self, text: str, lang: str = "kn") -> Optional[Path]:
        """Generate and cache MP3 for text; returns Path or None on failure."""
        target = self._cache_path(text, lang=lang)
        if target.exists() and target.stat().st_size > 0:
            return target
        if gTTS is None:
            self.last_error = "gTTS not installed"
            return None
        try:
            tts = gTTS(text=text, lang=lang, slow=False)
            tmp_path = target.with_suffix(".tmp")
            tts.save(str(tmp_path))
            tmp_path.replace(target)
            self.last_error = ""
            return target
        except Exception as exc:
            self.last_error = f"TTS offline/error: {exc}"
            return None

    def _speech_loop(self) -> None:
        while self._running:
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                break

            text, lang = item if isinstance(item, tuple) else (item, "kn")

            with self._lock:
                self.current_text = text
                self.is_speaking = True

            audio_path = self.synthesize_to_cache(text, lang=lang)
            if audio_path is not None and self._mixer_ready and pygame is not None:
                try:
                    pygame.mixer.music.load(str(audio_path))
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy() and self._running:
                        if not self._queue.empty():
                            pygame.mixer.music.stop()
                            break
                        time.sleep(0.05)
                except Exception as exc:
                    self.last_error = f"Playback error: {exc}"
                    time.sleep(1.2)
            else:
                # Visual-only fallback when offline or audio device is missing
                time.sleep(min(2.2, max(1.0, len(text) * 0.05)))

            with self._lock:
                self.is_speaking = False

    def shutdown(self) -> None:
        """Stop worker thread and release mixer resources."""
        self._running = False
        self._queue.put(None)
        if self._mixer_ready and pygame is not None:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
        if self._worker.is_alive():
            self._worker.join(timeout=1.0)
