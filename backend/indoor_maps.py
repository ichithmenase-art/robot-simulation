"""Reusable indoor building map loader, obstacle manager, and location registry."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from backend import config

MAPS_DIR = config.MAPS_DIR

OBSTACLE_TYPES = {
    "corridor_block": {
        "label": "Blocked Corridor",
        "label_kn": "ಕಾರಿಡಾರ್ ಮುಚ್ಚಲಾಗಿದೆ",
        "color": "#ff526c",
    },
    "closed_room": {
        "label": "Closed Room",
        "label_kn": "ಮುಚ್ಚಿದ ಕೊಠಡಿ",
        "color": "#9b6eff",
    },
    "restricted": {
        "label": "Restricted Area",
        "label_kn": "ನಿರ್ಬಂಧಿತ ಪ್ರದೇಶ",
        "color": "#ff9f43",
    },
    "maintenance": {
        "label": "Maintenance Zone",
        "label_kn": "ನಿರ್ವಹಣಾ ವಲಯ",
        "color": "#feca57",
    },
}

Node3D = Tuple[int, int, int]  # (floor, col, row)


@dataclass
class RoomInfo:
    id: str
    name: str
    name_kn: str
    category: str
    floor: int
    rect: Tuple[int, int, int, int]
    door: Tuple[int, int]
    color: str
    connector_id: Optional[str] = None

    @property
    def door_node(self) -> Node3D:
        return (self.floor, self.door[0], self.door[1])


@dataclass
class FloorData:
    floor: int
    label: str
    label_kn: str
    walkable: Set[Tuple[int, int]] = field(default_factory=set)
    walls: Set[Tuple[int, int]] = field(default_factory=set)
    rooms: List[RoomInfo] = field(default_factory=list)


class IndoorBuildingMap:
    """Multi-floor indoor building map loaded from JSON."""

    def __init__(self, building_id: str = "college", maps_dir: Path = MAPS_DIR) -> None:
        self.maps_dir = Path(maps_dir)
        self.building_id: str = building_id
        self.name: str = ""
        self.name_kn: str = ""
        self.cols: int = 26
        self.rows: int = 16
        self.cell_size_m: float = 2.0

        self.floors: Dict[int, FloorData] = {}
        self.rooms_by_id: Dict[str, RoomInfo] = {}
        self.connectors: Dict[str, List[RoomInfo]] = {}
        self.obstacles: Dict[Node3D, str] = {}  # (floor, col, row) -> obstacle_type

        self.load_building(building_id)

    @classmethod
    def list_buildings(cls, maps_dir: Path = MAPS_DIR) -> List[Dict[str, str]]:
        """Return available building metadata from JSON files."""
        items: List[Dict[str, str]] = []
        if not maps_dir.exists():
            return items
        for path in sorted(maps_dir.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                items.append({
                    "id": raw["id"],
                    "name": raw["name"],
                    "name_kn": raw.get("name_kn", raw["name"]),
                })
            except Exception:
                continue
        return items

    def load_building(self, building_id: str) -> None:
        path = self.maps_dir / f"{building_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"Map file not found: {path}")

        raw = json.loads(path.read_text(encoding="utf-8"))
        self.building_id = raw["id"]
        self.name = raw["name"]
        self.name_kn = raw.get("name_kn", raw["name"])
        self.cols = int(raw["cols"])
        self.rows = int(raw["rows"])
        self.cell_size_m = float(raw.get("cell_size_m", 2.0))

        self.floors.clear()
        self.rooms_by_id.clear()
        self.connectors.clear()
        self.obstacles.clear()

        for f_raw in raw["floors"]:
            f_num = int(f_raw["floor"])
            floor_data = FloorData(
                floor=f_num,
                label=f_raw["label"],
                label_kn=f_raw.get("label_kn", f_raw["label"]),
            )

            # Populate walkable corridor cells
            for c1, r1, c2, r2 in f_raw["corridors"]:
                for c in range(min(c1, c2), max(c1, c2) + 1):
                    for r in range(min(r1, r2), max(r1, r2) + 1):
                        if 0 <= c < self.cols and 0 <= r < self.rows:
                            floor_data.walkable.add((c, r))

            # Register rooms & ensure door cells are walkable
            for r_raw in f_raw["rooms"]:
                room = RoomInfo(
                    id=r_raw["id"],
                    name=r_raw["name"],
                    name_kn=r_raw.get("name_kn", r_raw["name"]),
                    category=r_raw["category"],
                    floor=f_num,
                    rect=tuple(r_raw["rect"]),  # type: ignore
                    door=tuple(r_raw["door"]),  # type: ignore
                    color=r_raw.get("color", "#00d4ff"),
                    connector_id=r_raw.get("connector_id"),
                )
                floor_data.rooms.append(room)
                self.rooms_by_id[room.id] = room
                floor_data.walkable.add(room.door)
                if room.connector_id:
                    self.connectors.setdefault(room.connector_id, []).append(room)

            # All non-walkable cells outside rooms/corridors are structural walls
            room_cells: Set[Tuple[int, int]] = set()
            for room in floor_data.rooms:
                rc1, rr1, rc2, rr2 = room.rect
                for c in range(rc1, rc2 + 1):
                    for r in range(rr1, rr2 + 1):
                        room_cells.add((c, r))

            for c in range(self.cols):
                for r in range(self.rows):
                    if (c, r) not in floor_data.walkable and (c, r) not in room_cells:
                        floor_data.walls.add((c, r))

            self.floors[f_num] = floor_data

    def is_walkable(self, floor: int, col: int, row: int) -> bool:
        f_data = self.floors.get(floor)
        if f_data is None:
            return False
        if not (0 <= col < self.cols and 0 <= row < self.rows):
            return False
        if (col, row) not in f_data.walkable:
            return False
        return (floor, col, row) not in self.obstacles

    def add_obstacle(self, floor: int, col: int, row: int, obs_type: str = "corridor_block") -> bool:
        """Add an interactive obstacle on a walkable cell."""
        f_data = self.floors.get(floor)
        if f_data is None or (col, row) not in f_data.walkable:
            return False
        if obs_type not in OBSTACLE_TYPES:
            obs_type = "corridor_block"
        self.obstacles[(floor, col, row)] = obs_type
        return True

    def remove_obstacle(self, floor: int, col: int, row: int) -> bool:
        return self.obstacles.pop((floor, col, row), None) is not None

    def toggle_obstacle(self, floor: int, col: int, row: int, obs_type: str = "corridor_block") -> bool:
        node = (floor, col, row)
        if node in self.obstacles:
            del self.obstacles[node]
            return True
        return self.add_obstacle(floor, col, row, obs_type)

    def clear_obstacles(self) -> None:
        self.obstacles.clear()

    def search_locations(self, query: str) -> List[RoomInfo]:
        q = query.strip().lower()
        rooms = list(self.rooms_by_id.values())
        if not q:
            return rooms
        return [
            r for r in rooms
            if q in r.name.lower() or q in r.name_kn.lower() or q in r.category.lower()
        ]
