"""Webcam hand gesture recognition using OpenCV and MediaPipe HandLandmarker."""

from __future__ import annotations

import queue
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

import numpy as np

from backend import config

try:
    import cv2
except ImportError:
    cv2 = None  # type: ignore

try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision
except ImportError:
    mp = None  # type: ignore
    mp_python = None  # type: ignore
    mp_vision = None  # type: ignore

HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
HAND_MODEL_PATH = config.ASSETS_DIR / "hand_landmarker.task"

# Connections between the 21 hand landmarks for clean OpenCV overlay drawing
HAND_CONNECTIONS: Tuple[Tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
)


def classify_hand_landmarks(landmarks: Sequence[Any]) -> str:
    """Classify 21 hand landmarks into FORWARD, LEFT, RIGHT, STOP, or NONE.

    Finger mapping (upright hand):
      - 1 finger (Index)                  -> FORWARD
      - 2 fingers (Index + Middle)        -> LEFT
      - 3 fingers (Index + Middle + Ring) -> RIGHT
      - 4 fingers / Open Palm             -> STOP
    """
    if not landmarks or len(landmarks) < 21:
        return "NONE"

    index_up = landmarks[8].y < landmarks[6].y
    middle_up = landmarks[12].y < landmarks[10].y
    ring_up = landmarks[16].y < landmarks[14].y
    pinky_up = landmarks[20].y < landmarks[18].y

    if index_up and middle_up and ring_up and pinky_up:
        return "STOP"
    if index_up and middle_up and ring_up and not pinky_up:
        return "RIGHT"
    if index_up and middle_up and not ring_up and not pinky_up:
        return "LEFT"
    if index_up and not middle_up and not ring_up and not pinky_up:
        return "FORWARD"
    return "NONE"


class GestureController:
    """Background webcam hand-tracking controller."""

    def __init__(self, model_path: Path = HAND_MODEL_PATH) -> None:
        self.model_path = Path(model_path)
        self.event_queue: queue.Queue[str] = queue.Queue()

        self.enabled: bool = True
        self.camera_available: bool = False
        self.status: str = "INITIALIZING"
        self.current_gesture: str = "NONE"
        self.last_error: str = ""

        self._lock = threading.Lock()
        self._latest_rgb_frame: Optional[np.ndarray] = None
        self._running: bool = True

        self._candidate_gesture: str = "NONE"
        self._candidate_count: int = 0
        self._last_emit_time: float = 0.0

        self._landmarker = self._init_landmarker()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name="GestureTracker",
            daemon=True,
        )
        self._thread.start()

    def _ensure_model(self) -> bool:
        if self.model_path.exists() and self.model_path.stat().st_size > 0:
            return True
        try:
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(HAND_MODEL_URL, str(self.model_path))
            return True
        except Exception as exc:
            self.last_error = f"Hand model unavailable: {exc}"
            return False

    def _init_landmarker(self) -> Any:
        if mp is None or mp_vision is None or mp_python is None:
            self.last_error = "MediaPipe not installed"
            return None
        if not self._ensure_model():
            return None
        try:
            base_options = mp_python.BaseOptions(model_asset_path=str(self.model_path))
            options = mp_vision.HandLandmarkerOptions(
                base_options=base_options,
                num_hands=1,
                min_hand_detection_confidence=0.55,
                min_hand_presence_confidence=0.55,
                min_tracking_confidence=0.55,
            )
            return mp_vision.HandLandmarker.create_from_options(options)
        except Exception as exc:
            self.last_error = f"Landmarker init error: {exc}"
            return None

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            self.current_gesture = "NONE"
            self.status = "PAUSED"

    def get_latest_frame(self) -> Optional[np.ndarray]:
        """Return a copy of the latest RGB frame (H, W, 3) or None."""
        with self._lock:
            if self._latest_rgb_frame is None:
                return None
            return self._latest_rgb_frame.copy()

    def _draw_landmarks(self, bgr_frame: np.ndarray, landmarks: Sequence[Any]) -> None:
        if cv2 is None:
            return
        h, w, _ = bgr_frame.shape
        pts = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]
        for a, b in HAND_CONNECTIONS:
            if a < len(pts) and b < len(pts):
                cv2.line(bgr_frame, pts[a], pts[b], (0, 212, 255), 2)
        for px, py in pts:
            cv2.circle(bgr_frame, (px, py), 4, (46, 213, 115), -1)

    def _update_debounce(self, gesture: str) -> None:
        self.current_gesture = gesture
        if gesture == "NONE":
            self._candidate_gesture = "NONE"
            self._candidate_count = 0
            return

        if gesture == self._candidate_gesture:
            self._candidate_count += 1
        else:
            self._candidate_gesture = gesture
            self._candidate_count = 1

        now = time.monotonic()
        if (
            self._candidate_count >= config.GESTURE_DEBOUNCE_FRAMES
            and (now - self._last_emit_time) >= config.GESTURE_COOLDOWN_SEC
        ):
            self._last_emit_time = now
            self.event_queue.put(gesture)

    def _capture_loop(self) -> None:
        if cv2 is None:
            self.status = "NO_OPENCV"
            self.last_error = "OpenCV not installed"
            return

        cap = cv2.VideoCapture(config.CAMERA_INDEX)
        if not cap.isOpened():
            self.camera_available = False
            self.status = "NO_CAMERA"
            self.last_error = "Webcam not detected"
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_HEIGHT)
        self.camera_available = True
        self.status = "ACTIVE"

        try:
            while self._running:
                if not self.enabled:
                    time.sleep(0.1)
                    continue

                ok, frame = cap.read()
                if not ok or frame is None:
                    self.status = "NO_CAMERA"
                    time.sleep(0.2)
                    continue

                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                gesture = "NONE"

                if self._landmarker is not None and mp is not None:
                    try:
                        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                        result = self._landmarker.detect(mp_image)
                        if result.hand_landmarks:
                            hand_lms = result.hand_landmarks[0]
                            self._draw_landmarks(frame, hand_lms)
                            gesture = classify_hand_landmarks(hand_lms)
                            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        self.status = "ACTIVE"
                    except Exception as exc:
                        self.last_error = f"Tracking error: {exc}"
                else:
                    self.status = "NO_MODEL"

                self._update_debounce(gesture)
                with self._lock:
                    self._latest_rgb_frame = rgb

                time.sleep(0.02)
        finally:
            cap.release()

    def shutdown(self) -> None:
        """Stop webcam capture and release MediaPipe resources."""
        self._running = False
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
