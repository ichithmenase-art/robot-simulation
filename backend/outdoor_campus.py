"""JNNCE Outdoor Campus road-graph A* pathfinding, building obstacles, and simulation."""

from __future__ import annotations

import heapq
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from backend import config
from backend.geo_projection import ORIGIN_LAT, ORIGIN_LON, gps_to_local

JNNCE_DIR = config.BASE_DIR / "maps" / "jnnce"
Point2D = Tuple[float, float]


def point_in_polygon(x: float, y: float, poly: List[Point2D]) -> bool:
    """Ray-casting point-in-polygon test."""
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _dist_point_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


@dataclass
class BuildingObstacle:
    name: str
    kind: str
    polygon: List[Point2D]


@dataclass
class GroundArea:
    name: str
    kind: str
    polygon: List[Point2D]


@dataclass
class RoadSegment:
    name: str
    highway: str
    points: List[Point2D]


class RoadGraph:
    """Weighted outdoor road/footpath graph built from GeoJSON highway=* features."""

    def __init__(self, snap_tolerance_m: float = 0.75) -> None:
        self.snap_tol = snap_tolerance_m
        self.nodes: List[Point2D] = []
        self.adj: Dict[int, Dict[int, float]] = {}

    def _get_or_add_node(self, x: float, y: float) -> int:
        for idx, (nx, ny) in enumerate(self.nodes):
            if math.hypot(x - nx, y - ny) <= self.snap_tol:
                return idx
        idx = len(self.nodes)
        self.nodes.append((x, y))
        self.adj[idx] = {}
        return idx

    def add_polyline(self, points: List[Point2D]) -> None:
        if len(points) < 2:
            return
        prev_idx = self._get_or_add_node(*points[0])
        for p in points[1:]:
            cur_idx = self._get_or_add_node(*p)
            if cur_idx != prev_idx:
                ax, ay = self.nodes[prev_idx]
                bx, by = self.nodes[cur_idx]
                dist = math.hypot(bx - ax, by - ay)
                self.adj[prev_idx][cur_idx] = dist
                self.adj[cur_idx][prev_idx] = dist
            prev_idx = cur_idx

    def nearest_node(self, x: float, y: float) -> Optional[int]:
        if not self.nodes:
            return None
        return min(
            range(len(self.nodes)),
            key=lambda i: math.hypot(self.nodes[i][0] - x, self.nodes[i][1] - y),
        )

    def astar(self, start_xy: Point2D, goal_xy: Point2D) -> Tuple[List[Point2D], float]:
        """Compute shortest route strictly along the road graph using A*."""
        start_id = self.nearest_node(*start_xy)
        goal_id = self.nearest_node(*goal_xy)
        if start_id is None or goal_id is None:
            return ([], 0.0)
        if start_id == goal_id:
            return ([self.nodes[start_id]], 0.0)

        gx, gy = self.nodes[goal_id]
        open_heap: List[Tuple[float, float, int]] = []
        sx, sy = self.nodes[start_id]
        heapq.heappush(open_heap, (math.hypot(gx - sx, gy - sy), 0.0, start_id))

        came_from: Dict[int, Optional[int]] = {start_id: None}
        g_score: Dict[int, float] = {start_id: 0.0}
        closed: Set[int] = set()

        while open_heap:
            _, cur_g, cur = heapq.heappop(open_heap)
            if cur in closed:
                continue
            if cur == goal_id:
                pts: List[Point2D] = []
                node: Optional[int] = cur
                while node is not None:
                    pts.append(self.nodes[node])
                    node = came_from[node]
                pts.reverse()
                return (pts, round(cur_g, 2))

            closed.add(cur)
            for nb, weight in self.adj.get(cur, {}).items():
                if nb in closed:
                    continue
                tg = cur_g + weight
                if tg < g_score.get(nb, float("inf")):
                    came_from[nb] = cur
                    g_score[nb] = tg
                    nx, ny = self.nodes[nb]
                    f = tg + math.hypot(gx - nx, gy - ny)
                    heapq.heappush(open_heap, (f, tg, nb))

        return ([], 0.0)


class CampusMap:
    """Decoupled JNNCE outdoor campus map data (roads, buildings, grounds, waypoints)."""

    def __init__(self, map_dir: Path = JNNCE_DIR) -> None:
        self.map_dir = Path(map_dir)
        self.origin_lat: float = ORIGIN_LAT
        self.origin_lon: float = ORIGIN_LON
        self.roads: List[RoadSegment] = []
        self.buildings: List[BuildingObstacle] = []
        self.grounds: List[GroundArea] = []
        self.waypoints: Dict[str, Dict[str, Any]] = {}
        self.graph = RoadGraph()
        self.bounds: Dict[str, float] = {"min_x": -180.0, "max_x": 180.0, "min_y": -40.0, "max_y": 260.0}

        self.load()

    def _project_ring(self, ring: List[List[float]]) -> List[Point2D]:
        return [gps_to_local(c[1], c[0], self.origin_lat, self.origin_lon) for c in ring]

    def load(self) -> None:
        wp_path = self.map_dir / "waypoints.json"
        if wp_path.exists():
            wp_raw = json.loads(wp_path.read_text(encoding="utf-8"))
            self.origin_lat = float(wp_raw.get("origin", {}).get("lat", ORIGIN_LAT))
            self.origin_lon = float(wp_raw.get("origin", {}).get("lon", ORIGIN_LON))
            self.waypoints = wp_raw.get("waypoints", {})

        geo_path = self.map_dir / "jnnce_campus.geojson"
        if not geo_path.exists():
            raise FileNotFoundError(f"Campus GeoJSON not found: {geo_path}")

        geo = json.loads(geo_path.read_text(encoding="utf-8"))
        self.roads.clear()
        self.buildings.clear()
        self.grounds.clear()
        self.graph = RoadGraph()

        xs: List[float] = []
        ys: List[float] = []

        for feat in geo.get("features", []):
            props = feat.get("properties", {}) or {}
            geom = feat.get("geometry", {}) or {}
            gtype = geom.get("type", "")
            coords = geom.get("coordinates", [])

            if "highway" in props:
                lines = [coords] if gtype == "LineString" else (coords if gtype == "MultiLineString" else [])
                for line in lines:
                    pts = self._project_ring(line)
                    if len(pts) >= 2:
                        self.roads.append(RoadSegment(
                            name=props.get("name", "Campus Road"),
                            highway=str(props["highway"]),
                            points=pts,
                        ))
                        self.graph.add_polyline(pts)
                        for x, y in pts:
                            xs.append(x)
                            ys.append(y)

            elif "building" in props:
                polys = [coords] if gtype == "Polygon" else (coords if gtype == "MultiPolygon" else [])
                for poly in polys:
                    if not poly:
                        continue
                    pts = self._project_ring(poly[0])
                    if len(pts) >= 3:
                        self.buildings.append(BuildingObstacle(
                            name=props.get("name", "Building"),
                            kind=str(props["building"]),
                            polygon=pts,
                        ))
                        for x, y in pts:
                            xs.append(x)
                            ys.append(y)

            elif "leisure" in props or props.get("amenity") == "college":
                if gtype == "Polygon" and coords:
                    pts = self._project_ring(coords[0])
                    if len(pts) >= 3:
                        self.grounds.append(GroundArea(
                            name=props.get("name", "Campus Ground"),
                            kind=str(props.get("leisure", props.get("amenity", "ground"))),
                            polygon=pts,
                        ))

        if xs and ys:
            self.bounds = {
                "min_x": round(min(xs) - 25.0, 1),
                "max_x": round(max(xs) + 25.0, 1),
                "min_y": round(min(ys) - 25.0, 1),
                "max_y": round(max(ys) + 25.0, 1),
            }

    def collides_building(self, x: float, y: float, radius: float = 1.0) -> bool:
        """Return True if (x, y) is inside or within radius of any building=* footprint."""
        for b in self.buildings:
            if point_in_polygon(x, y, b.polygon):
                return True
            n = len(b.polygon)
            for i in range(n):
                ax, ay = b.polygon[i]
                bx, by = b.polygon[(i + 1) % n]
                if _dist_point_to_segment(x, y, ax, ay, bx, by) < radius:
                    return True
        return False


class OutdoorCampusSimulator:
    """Outdoor JNNCE campus robot navigator decoupled from map data."""

    def __init__(
        self,
        map_dir: Path = JNNCE_DIR,
        speak_callback: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self.campus = CampusMap(map_dir)
        self.speak_callback = speak_callback

        self.x: float = 0.0
        self.y: float = 0.0
        self.heading_deg: float = 90.0  # North (+Y) up, East (+X) right
        self.speed_mps: float = 6.0     # Realistic campus shuttle/rover demo speed

        self.state: str = "IDLE"        # IDLE, NAVIGATING, PAUSED, STOPPED, REACHED, BLOCKED
        self.dest_id: Optional[str] = None
        self.dest_name: str = ""
        self.path: List[Point2D] = []
        self.path_index: int = 0
        self.total_distance_m: float = 0.0
        self.status_message: str = "Spawned at JNNCE Main Gate (0, 0) facing North."

        self.reset()

    def reset(self) -> None:
        gate = self.campus.waypoints.get("main_gate", {"x": 0.0, "y": 0.0})
        self.x = float(gate["x"])
        self.y = float(gate["y"])
        self.heading_deg = 90.0
        self.state = "IDLE"
        self.dest_id = None
        self.dest_name = ""
        self.path = []
        self.path_index = 0
        self.total_distance_m = 0.0
        self.status_message = "Ready at JNNCE Main Gate (0, 0) — North (+Y) Up."

    def navigate_to_waypoint(self, waypoint_id: str) -> bool:
        wp = self.campus.waypoints.get(waypoint_id)
        if wp is None:
            return False
        self.dest_id = waypoint_id
        self.dest_name = wp["name"]
        ok = self._plan_to(float(wp["x"]), float(wp["y"]))
        if ok and self.speak_callback:
            self.speak_callback(f"{wp.get('name_kn', wp['name'])} ಕಡೆಗೆ ಹೋಗುತ್ತಿದ್ದೇನೆ.", "kn")
        return ok

    def navigate_to_point(self, x: float, y: float) -> bool:
        if self.campus.collides_building(x, y, radius=1.0):
            self.state = "BLOCKED"
            self.status_message = "Clicked inside a building footprint (solid obstacle)."
            return False
        self.dest_id = None
        self.dest_name = f"({round(x, 1)}m, {round(y, 1)}m)"
        return self._plan_to(x, y)

    def _plan_to(self, gx: float, gy: float) -> bool:
        pts, dist_m = self.campus.graph.astar((self.x, self.y), (gx, gy))
        if not pts:
            self.state = "BLOCKED"
            self.status_message = "No outdoor road path found."
            return False
        self.path = pts
        self.path_index = 1 if len(pts) > 1 else 0
        self.total_distance_m = dist_m
        self.state = "NAVIGATING"
        self.status_message = f"Navigating to {self.dest_name} ({dist_m} m along campus roads)."
        return True

    def pause(self) -> None:
        if self.state == "NAVIGATING":
            self.state = "PAUSED"
            self.status_message = "Outdoor navigation paused."

    def resume(self) -> None:
        if self.state in ("PAUSED", "STOPPED") and self.path:
            self.state = "NAVIGATING"
            self.status_message = f"Resuming route to {self.dest_name}."

    def stop(self) -> None:
        self.state = "STOPPED"
        self.status_message = "Stopped immediately."

    def update(self, dt: float) -> None:
        if self.state != "NAVIGATING" or not self.path:
            return
        if self.path_index >= len(self.path):
            self.state = "REACHED"
            self.status_message = f"Arrived at {self.dest_name}!"
            return

        tx, ty = self.path[self.path_index]
        dx = tx - self.x
        dy = ty - self.y
        dist = math.hypot(dx, dy)

        if dist > 0.05:
            self.heading_deg = math.degrees(math.atan2(dy, dx))

        step = self.speed_mps * dt
        if dist <= step:
            if not self.campus.collides_building(tx, ty, radius=0.8):
                self.x, self.y = tx, ty
            self.path_index += 1
            if self.path_index >= len(self.path):
                self.state = "REACHED"
                self.status_message = f"Arrived at {self.dest_name}!"
        else:
            nx = self.x + (dx / dist) * step
            ny = self.y + (dy / dist) * step
            if not self.campus.collides_building(nx, ny, radius=0.8):
                self.x, self.y = nx, ny
            else:
                self.state = "BLOCKED"
                self.status_message = "Stopped: building boundary ahead."

    def distance_remaining_m(self) -> float:
        if not self.path or self.state == "REACHED" or self.path_index >= len(self.path):
            return 0.0
        rem = math.hypot(self.path[self.path_index][0] - self.x, self.path[self.path_index][1] - self.y)
        for i in range(self.path_index, len(self.path) - 1):
            ax, ay = self.path[i]
            bx, by = self.path[i + 1]
            rem += math.hypot(bx - ax, by - ay)
        return round(rem, 1)

    def get_snapshot(self) -> Dict[str, Any]:
        rem = self.distance_remaining_m()
        return {
            "origin": {"lat": self.campus.origin_lat, "lon": self.campus.origin_lon},
            "bounds": self.campus.bounds,
            "roads": [
                {"name": r.name, "highway": r.highway, "points": [list(p) for p in r.points]}
                for r in self.campus.roads
            ],
            "buildings": [
                {"name": b.name, "kind": b.kind, "polygon": [list(p) for p in b.polygon]}
                for b in self.campus.buildings
            ],
            "grounds": [
                {"name": g.name, "kind": g.kind, "polygon": [list(p) for p in g.polygon]}
                for g in self.campus.grounds
            ],
            "waypoints": self.campus.waypoints,
            "robot": {
                "x": round(self.x, 2),
                "y": round(self.y, 2),
                "heading_deg": round(self.heading_deg, 1),
                "state": self.state,
                "speed_mps": self.speed_mps,
                "dest_id": self.dest_id,
                "dest_name": self.dest_name,
                "path": [list(p) for p in self.path],
                "total_distance_m": self.total_distance_m,
                "distance_remaining_m": rem,
                "eta_sec": round(rem / max(0.5, self.speed_mps), 1),
                "status_message": self.status_message,
            },
        }
