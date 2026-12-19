"""Kannada voice command recognition (kn-IN) in a non-blocking background thread."""

from __future__ import annotations

import queue
import threading
import time
from typing import Optional, Tuple

from backend import config

try:
    import speech_recognition as sr
except ImportError:
    sr = None  # type: ignore

CommandAction = Tuple[str, str]  # (command_type, command_value)


def parse_kannada_command(text: str) -> Optional[CommandAction]:
    """Match recognized Kannada speech text to a canonical robot action."""
    if not text:
        return None
    cleaned = text.strip()

    # Exact match first
    if cleaned in config.VOICE_COMMANDS:
        return config.VOICE_COMMANDS[cleaned]

    # Substring match against full required commands
    for phrase, action in config.VOICE_COMMANDS.items():
        if phrase in cleaned:
            return action

    # Flexible alias match for partial/noisy recognition
    for keyword, action in config.VOICE_ALIASES.items():
        if keyword in cleaned:
            return action

    return None


class VoiceController:
    """Asynchronous Kannada speech recognizer using Google Speech API (kn-IN)."""

    def __init__(self) -> None:
        self.event_queue: queue.Queue[Tuple[str, Optional[CommandAction]]] = queue.Queue()
        self.status: str = "INITIALIZING"
        self.last_transcript: str = ""
        self.last_error: str = ""
        self.continuous: bool = False
        self.available: bool = False

        self._running: bool = True
        self._listen_trigger = threading.Event()
        self._recognizer = sr.Recognizer() if sr is not None else None
        self._mic_index: Optional[int] = None

        if self._recognizer is not None:
            self._recognizer.dynamic_energy_threshold = True
            self._recognizer.pause_threshold = 0.6

        self._check_microphone()

        self._thread = threading.Thread(
            target=self._listen_loop,
            name="KannadaVoiceListener",
            daemon=True,
        )
        self._thread.start()

    def _check_microphone(self) -> None:
        if sr is None:
            self.available = False
            self.status = "MIC_UNAVAILABLE"
            self.last_error = "SpeechRecognition not installed"
            return
        try:
            with sr.Microphone() as source:
                assert self._recognizer is not None
                self._recognizer.adjust_for_ambient_noise(source, duration=0.3)
            self.available = True
            self.status = "READY"
            self.last_error = ""
        except Exception as exc:
            self.available = False
            self.status = "MIC_UNAVAILABLE"
            self.last_error = f"Microphone unavailable: {exc}"

    def trigger_listen(self) -> bool:
        """Trigger a single voice capture cycle; returns False if mic unavailable."""
        if not self.available:
            self._check_microphone()
        if not self.available:
            return False
        self._listen_trigger.set()
        return True

    def toggle_continuous(self) -> bool:
        """Toggle continuous listening mode."""
        if not self.available:
            self._check_microphone()
        if not self.available:
            self.continuous = False
            return False
        self.continuous = not self.continuous
        if self.continuous:
            self._listen_trigger.set()
        return self.continuous

    def _listen_loop(self) -> None:
        while self._running:
            if not self.continuous:
                triggered = self._listen_trigger.wait(timeout=0.2)
                if not triggered:
                    continue
                self._listen_trigger.clear()

            if not self._running:
                break
            if not self.available or sr is None or self._recognizer is None:
                time.sleep(0.3)
                continue

            try:
                self.status = "LISTENING"
                with sr.Microphone() as source:
                    audio = self._recognizer.listen(
                        source,
                        timeout=4.0,
                        phrase_time_limit=5.0,
                    )

                if not self._running:
                    break

                self.status = "RECOGNIZING"
                transcript = self._recognizer.recognize_google(audio, language="kn-IN")
                self.last_transcript = transcript
                self.last_error = ""
                action = parse_kannada_command(transcript)
                self.event_queue.put((transcript, action))
                self.status = "READY"

            except sr.WaitTimeoutError:
                self.status = "READY"
            except sr.UnknownValueError:
                self.status = "READY"
                self.last_error = "Could not understand speech"
            except sr.RequestError as exc:
                self.status = "OFFLINE"
                self.last_error = f"Network error (kn-IN requires internet): {exc}"
                time.sleep(1.5)
            except Exception as exc:
                self.status = "MIC_UNAVAILABLE"
                self.last_error = f"Audio capture error: {exc}"
                self.available = False
                self.continuous = False
                time.sleep(1.0)

    def shutdown(self) -> None:
        """Stop the background listening thread cleanly."""
        self._running = False
        self.continuous = False
        self._listen_trigger.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
