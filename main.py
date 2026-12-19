"""Main entry point for ROBO-KANNADALLI Virtual Robot Application."""

from __future__ import annotations

import datetime
import queue
from typing import List, Optional, Tuple

import pygame

from backend import config
from backend.gesture_control import GestureController
from backend.kannada_voice import KannadaVoiceEngine
from backend.navigation import GridMap
from backend.robot import VirtualRobot
from backend.voice_control import VoiceController
from frontend.desktop_ui import DashboardUI


class RoboKannadalliApp:
    """Orchestrates simulation, voice, gesture, navigation, TTS, and UI."""

    def __init__(self, headless: bool = False) -> None:
        self.headless = headless
        if not headless:
            pygame.init()
            self.screen = pygame.display.set_mode(
                (config.WINDOW_WIDTH, config.WINDOW_HEIGHT),
                pygame.RESIZABLE,
            )
            pygame.display.set_caption(config.APP_TITLE)
        else:
            pygame.font.init()
            self.screen = pygame.Surface((config.WINDOW_WIDTH, config.WINDOW_HEIGHT))

        self.clock = pygame.time.Clock()
        self.running = True

        self.grid_map = GridMap("hospital")
        self.robot = VirtualRobot(self.grid_map)
        self.tts = KannadaVoiceEngine()
        self.voice = VoiceController()
        self.gesture = GestureController()
        self.ui = DashboardUI()

        self.history: List[str] = []
        self.speech_text: str = config.KANNADA_RESPONSES["welcome"]
        self.voice_transcript: str = ""
        self._last_voice_status: str = ""

        self._log_history("SYS", "ROBO-KANNADALLI Ready")
        if not headless:
            self.tts.speak(self.speech_text)

    def _log_history(self, source: str, message: str) -> None:
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.history.append(f"[{stamp}] [{source}] {message}")
        if len(self.history) > 40:
            self.history = self.history[-40:]

    def _speak_response(self, text: str) -> None:
        self.speech_text = text
        self.tts.speak(text)

    def execute_action(self, source: str, cmd_type: str, cmd_val: Optional[str]) -> None:
        """Unified command dispatcher for voice, gesture, UI, and keyboard."""
        if cmd_type == "MOVE" and cmd_val:
            if cmd_val == "FORWARD":
                self.robot.command_forward()
                self._speak_response(config.KANNADA_RESPONSES["forward"])
                self._log_history(source, "Forward / ಮುಂದೆ ಹೋಗು")
            elif cmd_val == "BACKWARD":
                self.robot.command_backward()
                self._speak_response(config.KANNADA_RESPONSES["backward"])
                self._log_history(source, "Backward / ಹಿಂದೆ ಹೋಗು")
            elif cmd_val == "LEFT":
                self.robot.command_turn_left()
                self._speak_response(config.KANNADA_RESPONSES["turn_left"])
                self._log_history(source, "Turn Left / ಎಡಕ್ಕೆ ತಿರುಗು")
            elif cmd_val == "RIGHT":
                self.robot.command_turn_right()
                self._speak_response(config.KANNADA_RESPONSES["turn_right"])
                self._log_history(source, "Turn Right / ಬಲಕ್ಕೆ ತಿರುಗು")
            elif cmd_val == "STOP":
                self.robot.stop()
                self._speak_response(config.KANNADA_RESPONSES["stopped"])
                self._log_history(source, "Stop / ನಿಲ್ಲು")

        elif cmd_type in ("NAVIGATE", "DEST") and cmd_val:
            dest = self.grid_map.destinations.get(cmd_val)
            if dest is None:
                # Fallback to first destination if voice said a room not in current env
                self._speak_response(config.KANNADA_RESPONSES["unknown"])
                self._log_history(source, f"Unknown destination: {cmd_val}")
                return
            ok = self.robot.navigate_to_cell(
                tuple(dest["cell"]),
                dest["name_en"],
                dest["name_kn"],
            )
            if ok:
                msg = config.KANNADA_RESPONSES["moving_to"].format(dest=dest["name_kn"])
                self._speak_response(msg)
                self._log_history(source, f"Navigate -> {dest['name_en']} ({dest['name_kn']})")
            else:
                self._speak_response(config.KANNADA_RESPONSES["unreachable"])
                self._log_history(source, f"Unreachable: {dest['name_en']}")

        elif cmd_type == "MAP_NAV" and cmd_val:
            col_s, row_s = cmd_val.split(",")
            cell = (int(col_s), int(row_s))
            if self.grid_map.is_walkable(*cell):
                ok = self.robot.navigate_to_cell(cell, f"Cell {cell}", "ಗುರಿ")
                if ok:
                    self._speak_response(config.KANNADA_RESPONSES["moving_to"].format(dest="ನಿಗದಿತ ಸ್ಥಳ"))
                    self._log_history(source, f"Navigate -> {cell}")
                else:
                    self._speak_response(config.KANNADA_RESPONSES["unreachable"])
            else:
                self._speak_response(config.KANNADA_RESPONSES["unreachable"])

        elif cmd_type == "MAP_OBSTACLE" and cmd_val:
            col_s, row_s = cmd_val.split(",")
            cell = (int(col_s), int(row_s))
            if cell != self.robot.grid_cell and self.grid_map.toggle_dynamic_obstacle(*cell):
                self._log_history(source, f"Toggled obstacle at {cell}")

        elif cmd_type == "ENV" and cmd_val:
            if cmd_val != self.grid_map.env_key:
                self.grid_map.load_environment(cmd_val)
                self.robot.reset_to_start()
                msg = config.KANNADA_RESPONSES["env_switched"].format(env=self.grid_map.name_kn)
                self._speak_response(msg)
                self._log_history(source, f"Switched to {self.grid_map.name_en}")

        elif cmd_type == "RESET":
            self.grid_map.load_environment(self.grid_map.env_key)
            self.robot.reset_to_start()
            self._speak_response(config.KANNADA_RESPONSES["welcome"])
            self._log_history(source, "Reset simulation")

        elif cmd_type == "VOICE_ONCE":
            if self.voice.trigger_listen():
                self._speak_response(config.KANNADA_RESPONSES["listening"])
                self._log_history(source, "Listening for Kannada...")
            else:
                self._log_history("SYS", self.voice.last_error or "Mic unavailable")

        elif cmd_type == "VOICE_TOGGLE":
            enabled = self.voice.toggle_continuous()
            self._log_history(source, f"Continuous voice: {'ON' if enabled else 'OFF'}")

        elif cmd_type == "GESTURE_TOGGLE":
            self.gesture.set_enabled(not self.gesture.enabled)
            self._log_history(source, f"Gesture cam: {'ON' if self.gesture.enabled else 'OFF'}")

    def _poll_background_queues(self) -> None:
        # Poll Voice events
        while True:
            try:
                transcript, action = self.voice.event_queue.get_nowait()
            except queue.Empty:
                break
            self.voice_transcript = transcript
            if action is not None:
                self.execute_action("VOICE", action[0], action[1])
            else:
                self._speak_response(config.KANNADA_RESPONSES["unknown"])
                self._log_history("VOICE", f"Unmatched: {transcript}")

        # Poll Gesture events
        while True:
            try:
                gesture_cmd = self.gesture.event_queue.get_nowait()
            except queue.Empty:
                break
            if gesture_cmd in ("FORWARD", "LEFT", "RIGHT", "STOP"):
                self.execute_action("GESTURE", "MOVE", gesture_cmd)

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.VIDEORESIZE and not self.headless:
                self.screen = pygame.display.set_mode((event.w, event.h), pygame.RESIZABLE)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                action = self.ui.handle_click(event.pos, event.button)
                if action is not None:
                    self.execute_action("UI", action[0], action[1])
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_SPACE:
                    self.execute_action("KEY", "MOVE", "STOP")
                elif event.key == pygame.K_v:
                    self.execute_action("KEY", "VOICE_ONCE", None)
                elif event.key == pygame.K_g:
                    self.execute_action("KEY", "GESTURE_TOGGLE", None)
                elif event.key == pygame.K_e:
                    next_env = "college" if self.grid_map.env_key == "hospital" else "hospital"
                    self.execute_action("KEY", "ENV", next_env)
                elif event.key == pygame.K_r:
                    self.execute_action("KEY", "RESET", None)

        # Continuous keyboard movement fallback (WASD / Arrow keys)
        keys = pygame.key.get_pressed()
        linear = 0.0
        angular = 0.0
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            linear += 1.0
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            linear -= 1.0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            angular -= 1.0
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            angular += 1.0
        self.robot.set_keyboard_input(linear, angular)

    def step(self, dt: float) -> None:
        """Advance one simulation frame."""
        self._poll_background_queues()
        self.robot.is_speaking = self.tts.is_speaking
        self.robot.is_listening = self.voice.status == "LISTENING"
        self.robot.update(dt)

        if self.robot.just_reached_destination:
            self.robot.just_reached_destination = False
            msg = config.KANNADA_RESPONSES["reached"].format(
                dest=self.robot.destination_name_kn or "ಗುರಿ"
            )
            self._speak_response(msg)
            self._log_history("NAV", f"Reached {self.robot.destination_name_en}")

        if self.robot.just_rerouted:
            self.robot.just_rerouted = False
            self._speak_response(config.KANNADA_RESPONSES["blocked"])
            self._log_history("NAV", "Obstacle detected -> A* rerouted")

        if self.robot.just_blocked:
            self.robot.just_blocked = False
            self._log_history("NAV", "Path blocked by obstacle")

        if self.tts.current_text and self.tts.is_speaking:
            self.speech_text = self.tts.current_text

    def render(self) -> None:
        self.ui.render(
            surface=self.screen,
            grid_map=self.grid_map,
            robot=self.robot,
            voice_status=self.voice.status,
            voice_transcript=self.voice_transcript,
            voice_continuous=self.voice.continuous,
            speech_text=self.speech_text,
            gesture_frame=self.gesture.get_latest_frame(),
            gesture_label=self.gesture.current_gesture,
            gesture_status=self.gesture.status,
            gesture_enabled=self.gesture.enabled,
            history=self.history,
        )
        if not self.headless:
            pygame.display.flip()

    def run(self) -> None:
        try:
            while self.running:
                dt = self.clock.tick(config.FPS) / 1000.0
                self._handle_events()
                self.step(dt)
                self.render()
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        self.voice.shutdown()
        self.gesture.shutdown()
        self.tts.shutdown()
        pygame.quit()


def main() -> None:
    app = RoboKannadalliApp(headless=False)
    app.run()


if __name__ == "__main__":
    main()
