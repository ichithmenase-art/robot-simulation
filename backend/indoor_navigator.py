"""Indoor navigation simulator controller with A* rerouting and voice commands."""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from backend.indoor_maps import OBSTACLE_TYPES, IndoorBuildingMap, Node3D, RoomInfo
from backend.indoor_pathfinder import DEFAULT_WALK_SPEED_MPS, IndoorAStar, NavStep, PathResult


class IndoorNavigator:
    """Interactive indoor navigation simulator with obstacle rerouting."""

    def __init__(
        self,
        building_id: str = "college",
        speak_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.bmap = IndoorBuildingMap(building_id)
        self.speak_callback = speak_callback

        self.start_id: str = ""
        self.dest_id: str = ""
        self.active_floor: int = 1

        # Marker continuous pose in grid coordinates (col + 0.5, row + 0.5)
        self.marker_floor: int = 1
        self.marker_x: float = 0.0
        self.marker_y: float = 0.0
        self.marker_angle: float = -90.0

        self.state: str = "IDLE"  # IDLE, NAVIGATING, PAUSED, STOPPED, REACHED, UNREACHABLE
        self.language: str = "kn"  # "kn" or "en"
        self.speed_multiplier: float = 1.0
        self.path_result: PathResult = PathResult(found=False)
        self.path_index: int = 0
        self.current_step_index: int = 0

        self.spoken_en: str = "You are at the main entrance."
        self.spoken_kn: str = "ನೀವು ಈಗ ಮುಖ್ಯ ಪ್ರವೇಶದ್ವಾರದಲ್ಲಿದ್ದೀರಿ."
        self.error_message: str = ""
        self.voice_history: List[str] = []

        self._init_default_locations()

    def _init_default_locations(self) -> None:
        rooms = list(self.bmap.rooms_by_id.values())
        if not rooms:
            return
        start_room = next((r for r in rooms if r.category == "entrance"), rooms[0])
        dest_room = next((r for r in rooms if r.id != start_room.id and r.category in ("library", "room", "shop")), rooms[-1])
        self.start_id = start_room.id
        self.dest_id = dest_room.id
        self._place_marker_at_room(start_room)
        self.recalculate_route()

    def _place_marker_at_room(self, room: RoomInfo) -> None:
        self.marker_floor = room.floor
        self.active_floor = room.floor
        self.marker_x = room.door[0] + 0.5
        self.marker_y = room.door[1] + 0.5
        self.marker_angle = -90.0

    def switch_building(self, building_id: str) -> None:
        self.bmap.load_building(building_id)
        self.state = "IDLE"
        self.error_message = ""
        self._init_default_locations()

    def set_start(self, room_id: str) -> bool:
        room = self.bmap.rooms_by_id.get(room_id)
        if room is None:
            return False
        self.start_id = room_id
        self._place_marker_at_room(room)
        self.state = "IDLE"
        self.recalculate_route()
        return True

    def set_destination(self, room_id: str) -> bool:
        room = self.bmap.rooms_by_id.get(room_id)
        if room is None:
            return False
        self.dest_id = room_id
        self.recalculate_route()
        return True

    def set_speed(self, speed_mult: float) -> None:
        self.speed_multiplier = max(0.5, min(3.5, float(speed_mult)))

    def set_language(self, lang: str) -> None:
        self.language = "en" if lang == "en" else "kn"

    def recalculate_route(self, from_current_marker: bool = False) -> PathResult:
        """Compute shortest A* path from start (or current marker) to destination."""
        dest_room = self.bmap.rooms_by_id.get(self.dest_id)
        if dest_room is None:
            self.path_result = PathResult(found=False, error_en="No destination selected.", error_kn="ಗುರಿ ಆಯ್ಕೆಮಾಡಿಲ್ಲ.")
            return self.path_result

        if from_current_marker:
            start_node: Node3D = (self.marker_floor, int(self.marker_x), int(self.marker_y))
        else:
            start_room = self.bmap.rooms_by_id.get(self.start_id)
            if start_room is None:
                return PathResult(found=False)
            start_node = start_room.door_node

        speed_mps = DEFAULT_WALK_SPEED_MPS * self.speed_multiplier
        result = IndoorAStar.find_path(
            self.bmap,
            start_node,
            dest_room.door_node,
            dest_name_en=dest_room.name,
            dest_name_kn=dest_room.name_kn,
            walk_speed_mps=speed_mps,
        )
        self.path_result = result
        self.path_index = 1 if len(result.nodes) > 1 else 0
        self.current_step_index = 0

        if result.found:
            self.error_message = ""
            if result.steps:
                self.spoken_en = result.steps[0].text_en
                self.spoken_kn = result.steps[0].text_kn
        else:
            self.error_message = result.error_en
            self.spoken_en = result.error_en
            self.spoken_kn = result.error_kn
            if self.state == "NAVIGATING":
                self.state = "UNREACHABLE"
                self._speak(self.spoken_kn)

        return result

    def start_navigation(self) -> bool:
        result = self.recalculate_route(from_current_marker=False)
        start_room = self.bmap.rooms_by_id.get(self.start_id)
        if start_room is not None:
            self._place_marker_at_room(start_room)

        if not result.found:
            self.state = "UNREACHABLE"
            self._speak(result.error_kn)
            return False

        self.state = "NAVIGATING"
        self.path_index = 1 if len(result.nodes) > 1 else 0
        self.current_step_index = 0
        self._speak(self.spoken_kn)
        return True

    def pause(self) -> None:
        if self.state == "NAVIGATING":
            self.state = "PAUSED"
            self.spoken_en = "Navigation paused."
            self.spoken_kn = "ಮಾರ್ಗದರ್ಶನ ವಿರಾಮಗೊಳಿಸಲಾಗಿದೆ."

    def resume(self) -> None:
        if self.state in ("PAUSED", "STOPPED") and self.path_result.found:
            self.state = "NAVIGATING"
            self.spoken_en = "Resuming navigation."
            self.spoken_kn = "ಮಾರ್ಗದರ್ಶನ ಮುಂದುವರಿಸಲಾಗುತ್ತಿದೆ."
            self._speak_active()

    def stop(self) -> None:
        # Highest priority immediate stop: preserves current position & path_index
        self.state = "STOPPED"
        self.spoken_en = "Navigation stopped."
        self.spoken_kn = "ನ್ಯಾವಿಗೇಶನ್ ನಿಲ್ಲಿಸಲಾಗಿದೆ."
        self._speak_active()

    def reset(self) -> None:
        self.bmap.clear_obstacles()
        self.state = "IDLE"
        self.error_message = ""
        start_room = self.bmap.rooms_by_id.get(self.start_id)
        if start_room is not None:
            self._place_marker_at_room(start_room)
        self.recalculate_route(from_current_marker=False)

    def toggle_obstacle(self, floor: int, col: int, row: int, obs_type: str = "corridor_block") -> bool:
        """Toggle an obstacle and automatically recalculate A* if needed."""
        cur_node = (self.marker_floor, int(self.marker_x), int(self.marker_y))
        if (floor, col, row) == cur_node:
            return False

        changed = self.bmap.toggle_obstacle(floor, col, row, obs_type)
        if not changed:
            return False

        # Recalculate route from current position if navigating/paused, or from start if idle
        from_marker = self.state in ("NAVIGATING", "PAUSED", "UNREACHABLE")
        prev_found = self.path_result.found
        res = self.recalculate_route(from_current_marker=from_marker)
        if res.found and self.state == "UNREACHABLE":
            self.state = "NAVIGATING"
        if res.found and prev_found:
            self.spoken_en = "Route updated around obstacle using A*."
            self.spoken_kn = "ಅಡಚಣೆಯನ್ನು ತಪ್ಪಿಸಿ ಹೊಸ A* ಮಾರ್ಗ ಕಂಡುಹಿಡಿಯಲಾಗಿದೆ."
            self._speak(self.spoken_kn)
        elif not res.found:
            self.state = "UNREACHABLE"
            self._speak(res.error_kn)
        return True

    def step_manual_move(self, direction: str) -> bool:
        """Execute manual step (FORWARD, LEFT, RIGHT, STOP) with strict wall/obstacle check."""
        if direction == "STOP":
            self.stop()
            return True
        if direction == "LEFT":
            self.marker_angle = (self.marker_angle - 90.0) % 360.0
            self.spoken_en = "Turned left."
            self.spoken_kn = "ಎಡಕ್ಕೆ ತಿರುಗಲಾಗಿದೆ."
            self._speak(self.spoken_kn)
            return True
        if direction == "RIGHT":
            self.marker_angle = (self.marker_angle + 90.0) % 360.0
            self.spoken_en = "Turned right."
            self.spoken_kn = "ಬಲಕ್ಕೆ ತಿರುಗಲಾಗಿದೆ."
            self._speak(self.spoken_kn)
            return True
        if direction == "FORWARD":
            rad = math.radians(self.marker_angle)
            nx = self.marker_x + math.cos(rad)
            ny = self.marker_y + math.sin(rad)
            nc, nr = int(nx), int(ny)
            if self.bmap.is_walkable(self.marker_floor, nc, nr):
                self.marker_x = nc + 0.5
                self.marker_y = nr + 0.5
                self.spoken_en = "Moved forward."
                self.spoken_kn = "ಮುಂದೆ ಸಾಗಲಾಗಿದೆ."
                self._speak(self.spoken_kn)
                return True
            self.spoken_en = "Cannot move forward: wall or obstacle ahead."
            self.spoken_kn = "ಮುಂದೆ ಗೋಡೆ ಅಥವಾ ಅಡಚಣೆ ಇದೆ."
            self._speak(self.spoken_kn)
            return False
        return False

    def execute_voice_command(self, text: str) -> Dict[str, Any]:
        """Parse Kannada or English indoor navigation command with STOP highest priority."""
        cleaned = text.strip().lower()
        if not cleaned:
            return {"matched": False, "message": "Empty command"}

        self.voice_history.append(text.strip())
        if len(self.voice_history) > 25:
            self.voice_history = self.voice_history[-25:]

        # 1. HIGHEST PRIORITY: STOP overrides all other movement/navigation commands
        if any(k in cleaned for k in ("ನಿಲ್ಲು", "ಹಾಲ್ಟ್", "stop", "halt", "pause")):
            self.stop()
            return {"matched": True, "action": "STOP", "priority": "CRITICAL"}

        # 2. RESUME navigation from saved position
        if any(k in cleaned for k in ("ಮತ್ತೆ ಪ್ರಾರಂಭಿಸು", "ಪ್ರಾರಂಭಿಸು", "resume")):
            self.resume()
            return {"matched": True, "action": "RESUME"}

        # 3. Directional movement commands
        if any(k in cleaned for k in ("ಮುಂದೆ ಹೋಗು", "ಮುಂದೆ", "move forward", "forward")):
            self.step_manual_move("FORWARD")
            return {"matched": True, "action": "FORWARD"}
        if any(k in cleaned for k in ("ಎಡಕ್ಕೆ ತಿರುಗು", "ಎಡಕ್ಕೆ", "turn left", "left")):
            self.step_manual_move("LEFT")
            return {"matched": True, "action": "LEFT"}
        if any(k in cleaned for k in ("ಬಲಕ್ಕೆ ತಿರುಗು", "ಬಲಕ್ಕೆ", "turn right", "right")):
            self.step_manual_move("RIGHT")
            return {"matched": True, "action": "RIGHT"}

        # 4. Destination commands (Library, Laboratory, or any room name)
        if any(k in cleaned for k in ("ಲೈಬ್ರರಿ", "ಗ್ರಂಥಾಲಯ", "library")):
            lib = next((r for r in self.bmap.rooms_by_id.values() if "library" in r.id or "library" in r.name.lower()), None)
            if lib:
                self.set_destination(lib.id)
                self.start_navigation()
                return {"matched": True, "action": "NAVIGATE", "dest": lib.name}

        if any(k in cleaned for k in ("ಲ್ಯಾಬ್‌ಗೆ", "ಲ್ಯಾಬ್", "ಪ್ರಯೋಗಾಲಯ", "laboratory", "lab")):
            lab = next((r for r in self.bmap.rooms_by_id.values() if r.category == "lab" or "lab" in r.name.lower()), None)
            if lab:
                self.set_destination(lab.id)
                self.start_navigation()
                return {"matched": True, "action": "NAVIGATE", "dest": lab.name}

        for room in self.bmap.rooms_by_id.values():
            if room.name.lower() in cleaned or room.name_kn.lower() in cleaned:
                self.set_destination(room.id)
                self.start_navigation()
                return {"matched": True, "action": "NAVIGATE", "dest": room.name}

        self.spoken_en = f"Command not recognized: {text}"
        self.spoken_kn = "ಕ್ಷಮಿಸಿ, ಆದೇಶ ಅರ್ಥವಾಗಲಿಲ್ಲ."
        return {"matched": False, "message": self.spoken_en}

    def update(self, dt: float) -> None:
        """Advance marker along the A* path by dt seconds."""
        if self.state != "NAVIGATING" or not self.path_result.found:
            return

        nodes = self.path_result.nodes
        if not nodes or self.path_index >= len(nodes):
            self._finish_arrival()
            return

        # Verify remaining path is still obstacle-free
        for node in nodes[self.path_index :]:
            if not self.bmap.is_walkable(*node):
                res = self.recalculate_route(from_current_marker=True)
                if not res.found:
                    self.state = "UNREACHABLE"
                return

        target = nodes[self.path_index]
        # Floor transition
        if target[0] != self.marker_floor:
            self.marker_floor = target[0]
            self.active_floor = target[0]
            self.marker_x = target[1] + 0.5
            self.marker_y = target[2] + 0.5
            self.path_index += 1
            self._sync_step_instruction()
            return

        tx = target[1] + 0.5
        ty = target[2] + 0.5
        dx = tx - self.marker_x
        dy = ty - self.marker_y
        dist = math.hypot(dx, dy)

        if dist > 0.01:
            self.marker_angle = math.degrees(math.atan2(dy, dx))

        # Cells per second
        cell_speed = (DEFAULT_WALK_SPEED_MPS * self.speed_multiplier) / self.bmap.cell_size_m
        step = cell_speed * dt

        if dist <= step:
            if self.bmap.is_walkable(target[0], target[1], target[2]):
                self.marker_x = tx
                self.marker_y = ty
                self.path_index += 1
                self._sync_step_instruction()
                if self.path_index >= len(nodes):
                    self._finish_arrival()
        else:
            nx = self.marker_x + (dx / dist) * step
            ny = self.marker_y + (dy / dist) * step
            if self.bmap.is_walkable(self.marker_floor, int(nx), int(ny)):
                self.marker_x = nx
                self.marker_y = ny

    def _sync_step_instruction(self) -> None:
        steps = self.path_result.steps
        for idx, s in enumerate(steps):
            if s.node_index <= self.path_index:
                if idx > self.current_step_index:
                    self.current_step_index = idx
                    self.spoken_en = s.text_en
                    self.spoken_kn = s.text_kn
                    self._speak(s.text_kn)

    def _finish_arrival(self) -> None:
        self.state = "REACHED"
        dest_room = self.bmap.rooms_by_id.get(self.dest_id)
        if dest_room:
            self.spoken_en = f"Arrived at {dest_room.name}."
            self.spoken_kn = f"ನೀವು {dest_room.name_kn} ತಲುಪಿದ್ದೀರಿ."
        else:
            self.spoken_en = "Destination reached."
            self.spoken_kn = "ಗುರಿ ತಲುಪಲಾಗಿದೆ."
        if self.path_result.steps:
            self.current_step_index = len(self.path_result.steps) - 1
        self._speak(self.spoken_kn)

    def _speak_active(self) -> None:
        text = self.spoken_en if self.language == "en" else self.spoken_kn
        self._speak(text)

    def _speak(self, text: str) -> None:
        if self.speak_callback and text:
            try:
                self.speak_callback(text, self.language)  # type: ignore
            except TypeError:
                self.speak_callback(text)

    @property
    def progress_percent(self) -> float:
        if self.state == "REACHED":
            return 100.0
        total = len(self.path_result.nodes)
        if total <= 1:
            return 0.0
        return round(min(100.0, max(0.0, (self.path_index / (total - 1)) * 100.0)), 1)

    @property
    def distance_remaining_m(self) -> float:
        if not self.path_result.found or self.state == "REACHED":
            return 0.0
        rem_nodes = max(0, len(self.path_result.nodes) - self.path_index)
        return round(rem_nodes * self.bmap.cell_size_m, 1)

    @property
    def time_remaining_sec(self) -> float:
        speed = DEFAULT_WALK_SPEED_MPS * self.speed_multiplier
        return round(self.distance_remaining_m / max(0.3, speed), 1)

    def get_snapshot(self) -> Dict[str, Any]:
        return {
            "building": {
                "id": self.bmap.building_id,
                "name": self.bmap.name,
                "name_kn": self.bmap.name_kn,
                "cols": self.bmap.cols,
                "rows": self.bmap.rows,
                "cell_size_m": self.bmap.cell_size_m,
                "available": IndoorBuildingMap.list_buildings(self.bmap.maps_dir),
            },
            "floors": {
                str(f_num): {
                    "floor": f_num,
                    "label": f_data.label,
                    "label_kn": f_data.label_kn,
                    "walkable": [list(c) for c in f_data.walkable],
                    "walls": [list(c) for c in f_data.walls],
                    "rooms": [
                        {
                            "id": r.id,
                            "name": r.name,
                            "name_kn": r.name_kn,
                            "category": r.category,
                            "floor": r.floor,
                            "rect": list(r.rect),
                            "door": list(r.door),
                            "color": r.color,
                        }
                        for r in f_data.rooms
                    ],
                }
                for f_num, f_data in self.bmap.floors.items()
            },
            "obstacles": [
                {"floor": k[0], "col": k[1], "row": k[2], "type": v, **OBSTACLE_TYPES[v]}
                for k, v in self.bmap.obstacles.items()
            ],
            "obstacle_types": OBSTACLE_TYPES,
            "navigation": {
                "state": self.state,
                "language": self.language,
                "start_id": self.start_id,
                "dest_id": self.dest_id,
                "active_floor": self.active_floor,
                "speed_multiplier": self.speed_multiplier,
                "marker": {
                    "floor": self.marker_floor,
                    "x": round(self.marker_x, 3),
                    "y": round(self.marker_y, 3),
                    "angle": round(self.marker_angle, 1),
                },
                "path_found": self.path_result.found,
                "path": [list(n) for n in self.path_result.nodes],
                "path_index": self.path_index,
                "distance_total_m": self.path_result.distance_m,
                "distance_remaining_m": self.distance_remaining_m,
                "time_remaining_sec": self.time_remaining_sec,
                "progress": self.progress_percent,
                "current_step_index": self.current_step_index,
                "steps": [
                    {
                        "node_index": s.node_index,
                        "floor": s.floor,
                        "action": s.action,
                        "text_en": s.text_en,
                        "text_kn": s.text_kn,
                    }
                    for s in self.path_result.steps
                ],
                "spoken_en": self.spoken_en,
                "spoken_kn": self.spoken_kn,
                "error_message": self.error_message,
                "voice_history": self.voice_history[-10:][::-1],
            },
        }
