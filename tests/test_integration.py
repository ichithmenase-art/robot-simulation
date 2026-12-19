"""End-to-end headless integration tests for RoboKannadalliApp."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from backend import config
from main import RoboKannadalliApp


def test_full_app_integration_voice_gesture_navigation_and_render():
    app = RoboKannadalliApp(headless=True)
    try:
        # 1. Voice queue command -> Navigate to Reception Counter
        app.voice.event_queue.put(("ಸ್ವಾಗತ ಕೌಂಟರ್", ("NAVIGATE", "reception")))
        app.step(1.0 / 60.0)
        assert app.robot.active_mode == "AUTO"
        assert app.robot.destination_name_en == "Reception Counter"

        # Simulate until robot reaches Reception Counter
        for _ in range(20 * 60):
            app.step(1.0 / 60.0)
            if app.robot.state == config.STATE_REACHED:
                break
        assert app.robot.state == config.STATE_REACHED

        # 2. Gesture queue command -> Turn Left & Stop
        app.gesture.event_queue.put("LEFT")
        app.step(1.0 / 60.0)
        assert app.robot.state == config.STATE_MOVING

        app.gesture.event_queue.put("STOP")
        app.step(1.0 / 60.0)
        assert app.robot.state == config.STATE_STOPPED

        # 3. Switch environment to College Campus
        app.execute_action("UI", "ENV", "college")
        assert app.grid_map.env_key == "college"
        assert app.robot.grid_cell == app.grid_map.start_cell

        # 4. Render full dashboard without errors
        app.render()
    finally:
        app.shutdown()
