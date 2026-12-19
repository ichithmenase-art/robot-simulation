"""Configuration constants for ROBO-KANNADALLI."""

from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
DATABASE_DIR = BASE_DIR / "database"
MAPS_DIR = DATABASE_DIR / "maps"
AUDIO_CACHE_DIR = DATABASE_DIR / "audio_cache"
DB_PATH = DATABASE_DIR / "robo_kannadalli.db"
FRONTEND_WEB_DIR = BASE_DIR / "frontend" / "web"

# Window & Simulation
WINDOW_WIDTH = 1440
WINDOW_HEIGHT = 860
FPS = 60
APP_TITLE = "ROBO-KANNADALLI | AI Kannada Voice & Vision Virtual Robot"

# Grid & Map Dimensions
GRID_COLS = 24
GRID_ROWS = 16
TILE_SIZE = 32  # Used for canonical world coordinates (768 x 512)

# Robot Physics
ROBOT_SPEED = 135.0          # World pixels per second
ROBOT_TURN_SPEED = 240.0     # Degrees per second
ROBOT_RADIUS = 11.5          # Collision radius in world pixels
MANUAL_STEP_DURATION = 0.85  # Seconds to move on a single voice/gesture pulse

# Futuristic Color Palette
COLORS = {
    "bg_top": (10, 15, 30),
    "bg_bottom": (18, 28, 52),
    "panel_bg": (19, 28, 48),
    "panel_bg_alt": (25, 37, 62),
    "panel_border": (45, 85, 135),
    "panel_glow": (0, 212, 255),
    "text_primary": (235, 244, 255),
    "text_secondary": (150, 175, 210),
    "text_muted": (95, 120, 155),
    "accent_cyan": (0, 212, 255),
    "accent_teal": (20, 220, 180),
    "accent_emerald": (46, 213, 115),
    "accent_amber": (255, 184, 48),
    "accent_rose": (255, 82, 108),
    "accent_violet": (155, 110, 255),
    "grid_line": (32, 48, 76),
    "floor_hospital": (22, 34, 56),
    "floor_college": (24, 32, 54),
    "obstacle_fill": (52, 68, 96),
    "obstacle_border": (92, 120, 165),
    "path_line": (0, 230, 200),
    "robot_body": (0, 195, 255),
    "robot_core": (220, 250, 255),
}

# Fonts (Windows Nirmala UI supports Kannada script natively)
KANNADA_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\NirmalaB.ttf",
    r"C:\Windows\Fonts\tunga.ttf",
]
UI_FONT_NAME = "segoeui"
MONO_FONT_NAME = "consolas"

# Robot States
STATE_IDLE = "IDLE"
STATE_LISTENING = "LISTENING"
STATE_MOVING = "MOVING"
STATE_STOPPED = "STOPPED"
STATE_REACHED = "REACHED"
STATE_BLOCKED = "BLOCKED"

# Kannada State Messages (for TTS & UI display)
KANNADA_RESPONSES = {
    "welcome": "ನಮಸ್ಕಾರ! ನಾನು ರೋಬೋ ಕನ್ನಡದಲ್ಲಿ. ನಿಮ್ಮ ಆದೇಶಕ್ಕಾಗಿ ಕಾಯುತ್ತಿದ್ದೇನೆ.",
    "listening": "ನಾನು ಕೇಳುತ್ತಿದ್ದೇನೆ. ದಯವಿಟ್ಟು ಮಾತನಾಡಿ.",
    "forward": "ಮುಂದೆ ಹೋಗುತ್ತಿದ್ದೇನೆ.",
    "backward": "ಹಿಂದೆ ಹೋಗುತ್ತಿದ್ದೇನೆ.",
    "turn_left": "ಎಡಕ್ಕೆ ತಿರುಗುತ್ತಿದ್ದೇನೆ.",
    "turn_right": "ಬಲಕ್ಕೆ ತಿರುಗುತ್ತಿದ್ದೇನೆ.",
    "stopped": "ನಿಲ್ಲಲಾಗಿದೆ.",
    "moving_to": "{dest} ಕಡೆಗೆ ಹೋಗುತ್ತಿದ್ದೇನೆ.",
    "reached": "ನಾನು {dest} ತಲುಪಿದ್ದೇನೆ.",
    "blocked": "ದಾರಿ ಮುಚ್ಚಿದೆ. ಪರ್ಯಾಯ ದಾರಿ ಹುಡುಕುತ್ತಿದ್ದೇನೆ.",
    "unreachable": "ಕ್ಷಮಿಸಿ, ಅಲ್ಲಿಗೆ ದಾರಿ ಸಿಗುತ್ತಿಲ್ಲ.",
    "env_switched": "{env} ಪರಿಸರಕ್ಕೆ ಬದಲಾಯಿಸಲಾಗಿದೆ.",
    "unknown": "ಕ್ಷಮಿಸಿ, ಆದೇಶ ಅರ್ಥವಾಗಲಿಲ್ಲ.",
}

# Required Kannada Voice Commands -> Canonical Actions
VOICE_COMMANDS = {
    "ಮುಂದೆ ಹೋಗು": ("MOVE", "FORWARD"),
    "ಹಿಂದೆ ಹೋಗು": ("MOVE", "BACKWARD"),
    "ಎಡಕ್ಕೆ ತಿರುಗು": ("MOVE", "LEFT"),
    "ಬಲಕ್ಕೆ ತಿರುಗು": ("MOVE", "RIGHT"),
    "ನಿಲ್ಲು": ("MOVE", "STOP"),
    "ಆಸ್ಪತ್ರೆ": ("NAVIGATE", "hospital_ward"),
    "ಸ್ವಾಗತ ಕೌಂಟರ್": ("NAVIGATE", "reception"),
}

# Flexible keyword aliases for noisy speech recognition
VOICE_ALIASES = {
    "ಮುಂದೆ": ("MOVE", "FORWARD"),
    "ಹಿಂದೆ": ("MOVE", "BACKWARD"),
    "ಎಡಕ್ಕೆ": ("MOVE", "LEFT"),
    "ಎಡ": ("MOVE", "LEFT"),
    "ಬಲಕ್ಕೆ": ("MOVE", "RIGHT"),
    "ಬಲ": ("MOVE", "RIGHT"),
    "ನಿಲ್ಲು": ("MOVE", "STOP"),
    "ನಿಲ್ಲಿ": ("MOVE", "STOP"),
    "ಆಸ್ಪತ್ರೆ": ("NAVIGATE", "hospital_ward"),
    "ವಾರ್ಡ್": ("NAVIGATE", "hospital_ward"),
    "ಸ್ವಾಗತ": ("NAVIGATE", "reception"),
    "ಕೌಂಟರ್": ("NAVIGATE", "reception"),
    "ಪ್ರಯೋಗಾಲಯ": ("NAVIGATE", "lab"),
    "ಗ್ರಂಥಾಲಯ": ("NAVIGATE", "library"),
    "ತರಗತಿ": ("NAVIGATE", "classroom"),
}

# Gesture Recognition Settings
GESTURE_DEBOUNCE_FRAMES = 4
GESTURE_COOLDOWN_SEC = 0.75
CAMERA_INDEX = 0
CAMERA_WIDTH = 320
CAMERA_HEIGHT = 240

# Environments: 24 cols x 16 rows
# Obstacles are defined as (col, row) tuples or rectangular blocks (c1, r1, c2, r2)
ENVIRONMENTS = {
    "hospital": {
        "name_en": "Hospital",
        "name_kn": "ಆಸ್ಪತ್ರೆ ಪರಿಸರ",
        "start": (2, 13),
        "obstacle_rects": [
            # Outer walls / room dividers with doorways
            (5, 0, 5, 5),
            (5, 7, 5, 11),
            (11, 2, 11, 6),
            (11, 9, 11, 15),
            (17, 0, 17, 4),
            (17, 7, 17, 12),
            # Furniture / Equipment blocks
            (1, 3, 2, 4),
            (7, 2, 8, 3),
            (7, 11, 9, 12),
            (13, 4, 15, 5),
            (13, 11, 14, 12),
            (19, 9, 21, 10),
        ],
        "destinations": {
            "reception": {
                "name_en": "Reception Counter",
                "name_kn": "ಸ್ವಾಗತ ಕೌಂಟರ್",
                "cell": (2, 2),
                "color": (0, 212, 255),
            },
            "hospital_ward": {
                "name_en": "Hospital Ward",
                "name_kn": "ಆಸ್ಪತ್ರೆ ವಾರ್ಡ್",
                "cell": (20, 2),
                "color": (46, 213, 115),
            },
            "pharmacy": {
                "name_en": "Pharmacy",
                "name_kn": "ಔಷಧಾಲಯ",
                "cell": (8, 8),
                "color": (255, 184, 48),
            },
            "icu": {
                "name_en": "Emergency / ICU",
                "name_kn": "ತುರ್ತು ಚಿಕಿತ್ಸೆ",
                "cell": (21, 13),
                "color": (255, 82, 108),
            },
        },
    },
    "college": {
        "name_en": "College Campus",
        "name_kn": "ಕಾಲೇಜು ಆವರಣ",
        "start": (2, 13),
        "obstacle_rects": [
            # Campus building walls & corridors
            (6, 0, 6, 4),
            (6, 6, 6, 10),
            (12, 3, 12, 8),
            (12, 11, 12, 15),
            (18, 0, 18, 5),
            (18, 8, 18, 13),
            # Desks / Pillars / Gardens
            (2, 4, 3, 5),
            (8, 2, 9, 3),
            (8, 12, 10, 13),
            (14, 5, 16, 6),
            (20, 3, 21, 4),
            (15, 11, 16, 12),
        ],
        "destinations": {
            "reception": {
                "name_en": "Reception Counter",
                "name_kn": "ಸ್ವಾಗತ ಕೌಂಟರ್",
                "cell": (2, 2),
                "color": (0, 212, 255),
            },
            "hospital_ward": {
                "name_en": "Medical Room",
                "name_kn": "ಆಸ್ಪತ್ರೆ ಕೊಠಡಿ",
                "cell": (21, 14),
                "color": (46, 213, 115),
            },
            "lab": {
                "name_en": "Robotics Lab",
                "name_kn": "ರೋಬೋಟಿಕ್ಸ್ ಪ್ರಯೋಗಾಲಯ",
                "cell": (21, 2),
                "color": (155, 110, 255),
            },
            "library": {
                "name_en": "Central Library",
                "name_kn": "ಗ್ರಂಥಾಲಯ",
                "cell": (9, 7),
                "color": (255, 184, 48),
            },
        },
    },
}
