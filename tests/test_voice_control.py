"""Unit tests for Kannada voice command parsing and graceful fallback."""

from backend.voice_control import VoiceController, parse_kannada_command


def test_required_kannada_commands_parse_correctly():
    expected = {
        "ಮುಂದೆ ಹೋಗು": ("MOVE", "FORWARD"),
        "ಹಿಂದೆ ಹೋಗು": ("MOVE", "BACKWARD"),
        "ಎಡಕ್ಕೆ ತಿರುಗು": ("MOVE", "LEFT"),
        "ಬಲಕ್ಕೆ ತಿರುಗು": ("MOVE", "RIGHT"),
        "ನಿಲ್ಲು": ("MOVE", "STOP"),
        "ಆಸ್ಪತ್ರೆ": ("NAVIGATE", "hospital_ward"),
        "ಸ್ವಾಗತ ಕೌಂಟರ್": ("NAVIGATE", "reception"),
    }
    for phrase, action in expected.items():
        assert parse_kannada_command(phrase) == action


def test_partial_and_noisy_kannada_phrases():
    assert parse_kannada_command("ದಯವಿಟ್ಟು ಮುಂದೆ ಹೋಗು") == ("MOVE", "FORWARD")
    assert parse_kannada_command("ಎಡಕ್ಕೆ") == ("MOVE", "LEFT")
    assert parse_kannada_command("ಅಜ್ಞಾತ ಪದ") is None
    assert parse_kannada_command("") is None


def test_voice_controller_handles_missing_mic_gracefully():
    vc = VoiceController()
    try:
        # Whether mic is present or missing, status must be valid and non-crashing
        assert vc.status in ("READY", "MIC_UNAVAILABLE", "OFFLINE", "LISTENING")
    finally:
        vc.shutdown()
