"""Unit tests for MediaPipe hand landmark gesture classification."""

from dataclasses import dataclass

from backend.gesture_control import GestureController, classify_hand_landmarks


@dataclass
class _Pt:
    x: float
    y: float


def _make_hand(index_up=False, middle_up=False, ring_up=False, pinky_up=False):
    # Create 21 landmarks; PIP joints at y=0.6, TIP joints at y=0.3 (up) or y=0.8 (down)
    lms = [_Pt(0.5, 0.9) for _ in range(21)]
    finger_pairs = [
        (6, 8, index_up),
        (10, 12, middle_up),
        (14, 16, ring_up),
        (18, 20, pinky_up),
    ]
    for pip, tip, up in finger_pairs:
        lms[pip] = _Pt(0.5, 0.6)
        lms[tip] = _Pt(0.5, 0.3 if up else 0.8)
    return lms


def test_classify_hand_landmarks_all_supported_gestures():
    assert classify_hand_landmarks(_make_hand(index_up=True)) == "FORWARD"
    assert classify_hand_landmarks(_make_hand(index_up=True, middle_up=True)) == "LEFT"
    assert classify_hand_landmarks(_make_hand(index_up=True, middle_up=True, ring_up=True)) == "RIGHT"
    assert classify_hand_landmarks(_make_hand(True, True, True, True)) == "STOP"
    assert classify_hand_landmarks(_make_hand()) == "NONE"
    assert classify_hand_landmarks([]) == "NONE"


def test_gesture_controller_graceful_init_and_shutdown():
    gc = GestureController()
    try:
        assert gc.status in ("INITIALIZING", "ACTIVE", "NO_CAMERA", "NO_MODEL", "PAUSED")
    finally:
        gc.shutdown()
