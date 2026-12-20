"""FastAPI Python AI backend for the ROBO-KANNADALLI web dashboard."""

from __future__ import annotations

import asyncio
import datetime
import queue
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import config
from backend.gesture_control import GestureController
from backend.indoor_navigator import IndoorNavigator
from backend.kannada_voice import KannadaVoiceEngine
from backend.navigation import GridMap
from backend.outdoor_campus import OutdoorCampusSimulator
from backend.robot import VirtualRobot
from backend.voice_control import VoiceController, parse_kannada_command
from database.db import DatabaseManager

WEB_DIR = config.FRONTEND_WEB_DIR


class CommandRequest(BaseModel):
    source: str = "WEB"
    cmd_type: str
    cmd_val: Optional[str] = None


class IndoorActionRequest(BaseModel):
    action: str
    value: Optional[str] = None
    floor: int = 1
    col: int = 0
    row: int = 0
    obs_type: str = "corridor_block"


class CampusActionRequest(BaseModel):
    action: str
    value: Optional[str] = None
    x: float = 0.0
    y: float = 0.0


class SimulationBackend:
    """Thread-safe simulation & AI coordinator shared by REST, WS, and MJPEG."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.grid_map = GridMap("hospital")
        self.robot = VirtualRobot(self.grid_map)
        self.tts = KannadaVoiceEngine()
        self.voice = VoiceController()
        self.gesture = GestureController()
        self.db = DatabaseManager(config.DB_PATH)
        self.indoor = IndoorNavigator(building_id="college", speak_callback=self._prepare_speech)
        self.campus = OutdoorCampusSimulator(speak_callback=self._prepare_speech)

        self.history: List[str] = []
        self.speech_text: str = config.KANNADA_RESPONSES["welcome"]
        self.speech_id: int = 1
        self.speech_audio_file: Optional[str] = None
        self.voice_transcript: str = ""

        self._running = True
        self._log_history("SYS", "ROBO-KANNADALLI Web Backend Ready")
        self._prepare_speech(self.speech_text)

        self._sim_thread = threading.Thread(
            target=self._sim_loop,
            name="WebSimLoop",
            daemon=True,
        )
        self._sim_thread.start()

    def _log_history(self, source: str, message: str) -> None:
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.history.append(f"[{stamp}] [{source}] {message}")
        if len(self.history) > 40:
            self.history = self.history[-40:]
        if hasattr(self, "db"):
            try:
                self.db.log_command(source, message)
            except Exception:
                pass

    def _prepare_speech(self, text: str, lang: str = "kn") -> None:
        self.speech_text = text
        self.speech_id += 1
        self.tts.speak(text, lang=lang)
        audio_path = self.tts._cache_path(text, lang=lang)
        self.speech_audio_file = audio_path.name if audio_path.exists() else None
        if self.speech_audio_file is None:
            threading.Thread(
                target=self._cache_for_browser,
                args=(text, lang),
                daemon=True,
            ).start()

    def _cache_for_browser(self, text: str, lang: str = "kn") -> None:
        path = self.tts.synthesize_to_cache(text, lang=lang)
        if path is not None:
            with self.lock:
                if self.speech_text == text:
                    self.speech_audio_file = path.name

    def execute_action(self, source: str, cmd_type: str, cmd_val: Optional[str]) -> Dict[str, Any]:
        with self.lock:
            return self._execute_locked(source, cmd_type, cmd_val)

    def _execute_locked(self, source: str, cmd_type: str, cmd_val: Optional[str]) -> Dict[str, Any]:
        if cmd_type == "MOVE" and cmd_val:
            if cmd_val == "FORWARD":
                self.robot.command_forward()
                self._prepare_speech(config.KANNADA_RESPONSES["forward"])
                self._log_history(source, "Forward / ಮುಂದೆ ಹೋಗು")
            elif cmd_val == "BACKWARD":
                self.robot.command_backward()
                self._prepare_speech(config.KANNADA_RESPONSES["backward"])
                self._log_history(source, "Backward / ಹಿಂದೆ ಹೋಗು")
            elif cmd_val == "LEFT":
                self.robot.command_turn_left()
                self._prepare_speech(config.KANNADA_RESPONSES["turn_left"])
                self._log_history(source, "Turn Left / ಎಡಕ್ಕೆ ತಿರುಗು")
            elif cmd_val == "RIGHT":
                self.robot.command_turn_right()
                self._prepare_speech(config.KANNADA_RESPONSES["turn_right"])
                self._log_history(source, "Turn Right / ಬಲಕ್ಕೆ ತಿರುಗು")
            elif cmd_val == "STOP":
                self.robot.stop()
                self._prepare_speech(config.KANNADA_RESPONSES["stopped"])
                self._log_history(source, "Stop / ನಿಲ್ಲು")

        elif cmd_type in ("NAVIGATE", "DEST") and cmd_val:
            dest = self.grid_map.destinations.get(cmd_val)
            if dest is None:
                self._prepare_speech(config.KANNADA_RESPONSES["unknown"])
                self._log_history(source, f"Unknown destination: {cmd_val}")
            else:
                ok = self.robot.navigate_to_cell(
                    tuple(dest["cell"]),
                    dest["name_en"],
                    dest["name_kn"],
                )
                if ok:
                    msg = config.KANNADA_RESPONSES["moving_to"].format(dest=dest["name_kn"])
                    self._prepare_speech(msg)
                    self._log_history(source, f"Navigate -> {dest['name_en']} ({dest['name_kn']})")
                else:
                    self._prepare_speech(config.KANNADA_RESPONSES["unreachable"])
                    self._log_history(source, f"Unreachable: {dest['name_en']}")

        elif cmd_type == "MAP_NAV" and cmd_val:
            col_s, row_s = cmd_val.split(",")
            cell = (int(col_s), int(row_s))
            if self.grid_map.is_walkable(*cell):
                ok = self.robot.navigate_to_cell(cell, f"Cell {cell}", "ನಿಗದಿತ ಸ್ಥಳ")
                if ok:
                    self._prepare_speech(config.KANNADA_RESPONSES["moving_to"].format(dest="ನಿಗದಿತ ಸ್ಥಳ"))
                    self._log_history(source, f"Navigate -> {cell}")
                else:
                    self._prepare_speech(config.KANNADA_RESPONSES["unreachable"])
            else:
                self._prepare_speech(config.KANNADA_RESPONSES["unreachable"])

        elif cmd_type == "MAP_OBSTACLE" and cmd_val:
            col_s, row_s = cmd_val.split(",")
            cell = (int(col_s), int(row_s))
            if cell != self.robot.grid_cell and self.grid_map.toggle_dynamic_obstacle(*cell):
                self._log_history(source, f"Toggled obstacle at {cell}")

        elif cmd_type == "ENV" and cmd_val:
            if cmd_val in config.ENVIRONMENTS and cmd_val != self.grid_map.env_key:
                self.grid_map.load_environment(cmd_val)
                self.robot.reset_to_start()
                msg = config.KANNADA_RESPONSES["env_switched"].format(env=self.grid_map.name_kn)
                self._prepare_speech(msg)
                self._log_history(source, f"Switched to {self.grid_map.name_en}")

        elif cmd_type == "RESET":
            self.grid_map.load_environment(self.grid_map.env_key)
            self.robot.reset_to_start()
            self._prepare_speech(config.KANNADA_RESPONSES["welcome"])
            self._log_history(source, "Reset simulation")

        elif cmd_type == "VOICE_ONCE":
            if self.voice.trigger_listen():
                self._prepare_speech(config.KANNADA_RESPONSES["listening"])
                self._log_history(source, "Listening for Kannada...")
            else:
                self._log_history("SYS", self.voice.last_error or "Mic unavailable")

        elif cmd_type == "VOICE_TOGGLE":
            enabled = self.voice.toggle_continuous()
            self._log_history(source, f"Continuous voice: {'ON' if enabled else 'OFF'}")

        elif cmd_type == "VOICE_TEXT" and cmd_val:
            self.voice_transcript = cmd_val
            parsed = parse_kannada_command(cmd_val)
            if parsed is not None:
                self._execute_locked(source, parsed[0], parsed[1])
            else:
                self._prepare_speech(config.KANNADA_RESPONSES["unknown"])
                self._log_history(source, f"Unmatched: {cmd_val}")

        elif cmd_type == "GESTURE_TOGGLE":
            self.gesture.set_enabled(not self.gesture.enabled)
            self._log_history(source, f"Gesture cam: {'ON' if self.gesture.enabled else 'OFF'}")

        return {"ok": True, "state": self._snapshot_locked()}

    def _sim_loop(self) -> None:
        last = time.monotonic()
        while self._running:
            now = time.monotonic()
            dt = min(0.05, now - last)
            last = now

            with self.lock:
                # Poll voice queue
                while True:
                    try:
                        transcript, action = self.voice.event_queue.get_nowait()
                    except queue.Empty:
                        break
                    self.voice_transcript = transcript
                    if action is not None:
                        self._execute_locked("VOICE", action[0], action[1])
                    else:
                        self._prepare_speech(config.KANNADA_RESPONSES["unknown"])
                        self._log_history("VOICE", f"Unmatched: {transcript}")

                # Poll gesture queue
                while True:
                    try:
                        gesture_cmd = self.gesture.event_queue.get_nowait()
                    except queue.Empty:
                        break
                    if gesture_cmd in ("FORWARD", "LEFT", "RIGHT", "STOP"):
                        self._execute_locked("GESTURE", "MOVE", gesture_cmd)

                self.robot.is_speaking = self.tts.is_speaking
                self.robot.is_listening = self.voice.status == "LISTENING"
                self.robot.update(dt)

                if self.robot.just_reached_destination:
                    self.robot.just_reached_destination = False
                    msg = config.KANNADA_RESPONSES["reached"].format(
                        dest=self.robot.destination_name_kn or "ಗುರಿ"
                    )
                    self._prepare_speech(msg)
                    self._log_history("NAV", f"Reached {self.robot.destination_name_en}")

                if self.robot.just_rerouted:
                    self.robot.just_rerouted = False
                    self._prepare_speech(config.KANNADA_RESPONSES["blocked"])
                    self._log_history("NAV", "Obstacle detected -> A* rerouted")

                if self.robot.just_blocked:
                    self.robot.just_blocked = False
                    self._log_history("NAV", "Path blocked by obstacle")

                self.indoor.update(dt)
                self.campus.update(dt)

            time.sleep(1.0 / 30.0)

    def get_snapshot(self) -> Dict[str, Any]:
        with self.lock:
            return self._snapshot_locked()

    def _snapshot_locked(self) -> Dict[str, Any]:
        return {
            "map": {
                "env_key": self.grid_map.env_key,
                "name_en": self.grid_map.name_en,
                "name_kn": self.grid_map.name_kn,
                "cols": self.grid_map.cols,
                "rows": self.grid_map.rows,
                "tile_size": self.grid_map.tile_size,
                "obstacles": [list(c) for c in self.grid_map.obstacles],
                "dynamic_obstacles": [list(c) for c in self.grid_map.dynamic_obstacles],
                "destinations": {
                    k: {
                        "name_en": v["name_en"],
                        "name_kn": v["name_kn"],
                        "cell": list(v["cell"]),
                        "color": f"rgb({v['color'][0]}, {v['color'][1]}, {v['color'][2]})",
                    }
                    for k, v in self.grid_map.destinations.items()
                },
            },
            "robot": {
                "x": round(self.robot.x, 2),
                "y": round(self.robot.y, 2),
                "angle": round(self.robot.angle, 2),
                "radius": self.robot.radius,
                "state": self.robot.state,
                "active_mode": self.robot.active_mode,
                "destination_name_en": self.robot.destination_name_en,
                "destination_name_kn": self.robot.destination_name_kn,
                "path": [list(c) for c in self.robot.path],
                "waypoint_index": self.robot.waypoint_index,
                "is_speaking": self.robot.is_speaking,
                "is_listening": self.robot.is_listening,
            },
            "voice": {
                "status": self.voice.status,
                "transcript": self.voice_transcript,
                "continuous": self.voice.continuous,
                "error": self.voice.last_error,
            },
            "gesture": {
                "status": self.gesture.status,
                "label": self.gesture.current_gesture,
                "enabled": self.gesture.enabled,
                "camera_available": self.gesture.camera_available,
            },
            "speech": {
                "id": self.speech_id,
                "text": self.speech_text,
                "audio_url": f"/api/audio/{self.speech_audio_file}" if self.speech_audio_file else None,
            },
            "history": self.history[-12:][::-1],
        }

    def get_indoor_snapshot(self) -> Dict[str, Any]:
        with self.lock:
            snap = self.indoor.get_snapshot()
            snap["speech"] = {
                "id": self.speech_id,
                "text": self.speech_text,
                "audio_url": f"/api/audio/{self.speech_audio_file}" if self.speech_audio_file else None,
            }
            snap["voice"] = {
                "status": self.voice.status,
                "transcript": self.voice_transcript,
            }
            return snap

    def execute_indoor_action(self, req: IndoorActionRequest) -> Dict[str, Any]:
        with self.lock:
            act = req.action
            if act == "building" and req.value:
                self.indoor.switch_building(req.value)
            elif act == "start" and req.value:
                self.indoor.set_start(req.value)
            elif act == "dest" and req.value:
                self.indoor.set_destination(req.value)
            elif act == "floor" and req.value:
                self.indoor.active_floor = int(req.value)
            elif act == "speed" and req.value:
                self.indoor.set_speed(float(req.value))
            elif act == "language" and req.value:
                self.indoor.set_language(req.value)
            elif act == "start_nav":
                if self.indoor.start_navigation():
                    self.db.log_navigation(
                        self.indoor.bmap.building_id,
                        self.indoor.start_id,
                        self.indoor.dest_id,
                        self.indoor.path_result.distance_m,
                        "STARTED",
                    )
            elif act == "pause":
                self.indoor.pause()
            elif act == "resume":
                self.indoor.resume()
            elif act == "stop":
                self.indoor.stop()
            elif act == "reset":
                self.indoor.reset()
            elif act == "toggle_obstacle":
                self.indoor.toggle_obstacle(req.floor, req.col, req.row, req.obs_type)
            elif act == "voice_text" and req.value:
                self.voice_transcript = req.value
                self.indoor.execute_voice_command(req.value)
            elif act == "voice_once":
                self.voice.trigger_listen()

        return {"ok": True, "state": self.get_indoor_snapshot()}

    def get_campus_snapshot(self) -> Dict[str, Any]:
        with self.lock:
            return self.campus.get_snapshot()

    def execute_campus_action(self, req: CampusActionRequest) -> Dict[str, Any]:
        with self.lock:
            act = req.action
            if act == "waypoint" and req.value:
                self.campus.navigate_to_waypoint(req.value)
            elif act == "point":
                self.campus.navigate_to_point(req.x, req.y)
            elif act == "pause":
                self.campus.pause()
            elif act == "resume":
                self.campus.resume()
            elif act == "stop":
                self.campus.stop()
            elif act == "reset":
                self.campus.reset()
            elif act == "speed" and req.value:
                self.campus.speed_mps = max(1.0, min(15.0, float(req.value)))
        return {"ok": True, "state": self.get_campus_snapshot()}

    def shutdown(self) -> None:
        self._running = False
        if self._sim_thread.is_alive():
            self._sim_thread.join(timeout=1.0)
        self.voice.shutdown()
        self.gesture.shutdown()
        self.tts.shutdown()


backend: Optional[SimulationBackend] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global backend
    backend = SimulationBackend()
    yield
    if backend is not None:
        backend.shutdown()
        backend = None


app = FastAPI(title="ROBO-KANNADALLI Web API", lifespan=lifespan)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def _get_backend() -> SimulationBackend:
    if backend is None:
        raise HTTPException(status_code=503, detail="Backend not initialized")
    return backend


@app.get("/")
async def serve_index():
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="web/index.html not found")
    return FileResponse(str(index_path))


@app.get("/indoor")
async def serve_indoor():
    indoor_path = WEB_DIR / "indoor.html"
    if not indoor_path.exists():
        raise HTTPException(status_code=404, detail="web/indoor.html not found")
    return FileResponse(str(indoor_path))


@app.get("/indoor3d")
async def serve_indoor3d():
    indoor3d_path = WEB_DIR / "indoor3d.html"
    if not indoor3d_path.exists():
        raise HTTPException(status_code=404, detail="web/indoor3d.html not found")
    return FileResponse(str(indoor3d_path))


@app.get("/campus")
async def serve_campus():
    campus_path = WEB_DIR / "campus.html"
    if not campus_path.exists():
        raise HTTPException(status_code=404, detail="web/campus.html not found")
    return FileResponse(str(campus_path))


@app.get("/api/campus/state")
async def get_campus_state():
    return _get_backend().get_campus_snapshot()


@app.post("/api/campus/action")
async def post_campus_action(req: CampusActionRequest):
    return _get_backend().execute_campus_action(req)


@app.websocket("/ws/campus")
async def campus_websocket_endpoint(ws: WebSocket):
    await ws.accept()
    sim = _get_backend()
    try:
        while True:
            await ws.send_json(sim.get_campus_snapshot())
            await asyncio.sleep(0.05)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


@app.get("/api/indoor/state")
async def get_indoor_state():
    return _get_backend().get_indoor_snapshot()


@app.get("/api/db/logs")
async def get_db_logs():
    sim = _get_backend()
    return {
        "commands": sim.db.get_recent_commands(),
        "navigations": sim.db.get_recent_navigations(),
    }


@app.post("/api/indoor/action")
async def post_indoor_action(req: IndoorActionRequest):
    return _get_backend().execute_indoor_action(req)


@app.websocket("/ws/indoor")
async def indoor_websocket_endpoint(ws: WebSocket):
    await ws.accept()
    sim = _get_backend()
    try:
        while True:
            await ws.send_json(sim.get_indoor_snapshot())
            await asyncio.sleep(0.04)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


@app.get("/api/state")
async def get_state():
    return _get_backend().get_snapshot()


@app.post("/api/command")
async def post_command(req: CommandRequest):
    return _get_backend().execute_action(req.source, req.cmd_type, req.cmd_val)


@app.get("/api/audio/{filename}")
async def get_audio(filename: str):
    safe_name = Path(filename).name
    audio_path = config.AUDIO_CACHE_DIR / safe_name
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Audio clip not found")
    return FileResponse(str(audio_path), media_type="audio/mpeg")


def _placeholder_jpeg(text: str) -> bytes:
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    img[:] = (28, 18, 12)
    cv2.putText(img, text, (24, 115), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 212, 0), 2)
    cv2.putText(img, "1:Fwd 2:Left 3:Right 4+:Stop", (22, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 200, 220), 1)
    _, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


@app.get("/api/video_feed")
async def video_feed():
    sim = _get_backend()

    async def frame_generator():
        while True:
            frame = sim.gesture.get_latest_frame()
            if frame is not None and sim.gesture.enabled:
                bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                _, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 75])
                jpg = buf.tobytes()
            else:
                msg = "Webcam Paused" if not sim.gesture.enabled else f"Cam: {sim.gesture.status}"
                jpg = _placeholder_jpeg(msg)
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(0.05)

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    sim = _get_backend()
    try:
        while True:
            await ws.send_json(sim.get_snapshot())
            await asyncio.sleep(0.04)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("web_server:app", host="127.0.0.1", port=8000, reload=False)
