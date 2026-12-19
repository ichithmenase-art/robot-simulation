"""Multi-floor A* pathfinding and bilingual (English + Kannada) instruction generator."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from backend.indoor_maps import IndoorBuildingMap, Node3D

DEFAULT_WALK_SPEED_MPS = 1.4
FLOOR_CHANGE_COST_CELLS = 3.0  # Equivalent distance penalty for stairs/elevator


@dataclass
class NavStep:
    node_index: int
    floor: int
    action: str  # start, forward, left, right, floor_change, arrive
    text_en: str
    text_kn: str


@dataclass
class PathResult:
    found: bool
    nodes: List[Node3D] = field(default_factory=list)
    distance_m: float = 0.0
    estimated_time_sec: float = 0.0
    steps: List[NavStep] = field(default_factory=list)
    error_en: str = ""
    error_kn: str = ""


class IndoorAStar:
    """Multi-floor A* pathfinder over connected walkable building nodes."""

    _DIRS_2D: Tuple[Tuple[int, int], ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))

    @staticmethod
    def _heuristic(a: Node3D, b: Node3D) -> float:
        return abs(b[1] - a[1]) + abs(b[2] - a[2]) + abs(b[0] - a[0]) * FLOOR_CHANGE_COST_CELLS

    @classmethod
    def _neighbors(cls, bmap: IndoorBuildingMap, node: Node3D) -> List[Tuple[Node3D, float]]:
        floor, col, row = node
        res: List[Tuple[Node3D, float]] = []

        # Same-floor 4-directional corridor neighbors
        for dc, dr in cls._DIRS_2D:
            nc, nr = col + dc, row + dr
            if bmap.is_walkable(floor, nc, nr):
                res.append(((floor, nc, nr), 1.0))

        # Floor transitions via stairs/elevator connectors
        for conn_rooms in bmap.connectors.values():
            door_nodes = [r.door_node for r in conn_rooms]
            if node in door_nodes:
                for other_room in conn_rooms:
                    other_node = other_room.door_node
                    if other_node != node and bmap.is_walkable(*other_node):
                        res.append((other_node, FLOOR_CHANGE_COST_CELLS))

        return res

    @classmethod
    def find_path(
        cls,
        bmap: IndoorBuildingMap,
        start: Node3D,
        goal: Node3D,
        dest_name_en: str = "Destination",
        dest_name_kn: str = "ಗುರಿ",
        walk_speed_mps: float = DEFAULT_WALK_SPEED_MPS,
    ) -> PathResult:
        """Compute shortest multi-floor path and generate step-by-step instructions."""
        if not bmap.is_walkable(*start):
            return PathResult(
                found=False,
                error_en="Start location is blocked by an obstacle.",
                error_kn="ಪ್ರಾರಂಭದ ಸ್ಥಳವು ಅಡಚಣೆಯಿಂದ ಮುಚ್ಚಿದೆ.",
            )
        if not bmap.is_walkable(*goal):
            return PathResult(
                found=False,
                error_en=f"{dest_name_en} is currently blocked or closed.",
                error_kn=f"{dest_name_kn} ಪ್ರಸ್ತುತ ಮುಚ್ಚಲಾಗಿದೆ ಅಥವಾ ನಿರ್ಬಂಧಿಸಲಾಗಿದೆ.",
            )

        if start == goal:
            return PathResult(
                found=True,
                nodes=[start],
                distance_m=0.0,
                estimated_time_sec=0.0,
                steps=[
                    NavStep(
                        node_index=0,
                        floor=start[0],
                        action="arrive",
                        text_en=f"You are already at {dest_name_en}.",
                        text_kn=f"ನೀವು ಈಗಾಗಲೇ {dest_name_kn} ಬಳಿ ಇದ್ದೀರಿ.",
                    )
                ],
            )

        open_heap: List[Tuple[float, float, Node3D]] = []
        heapq.heappush(open_heap, (cls._heuristic(start, goal), 0.0, start))

        came_from: Dict[Node3D, Optional[Node3D]] = {start: None}
        g_score: Dict[Node3D, float] = {start: 0.0}
        closed: Set[Node3D] = set()

        while open_heap:
            _, cur_g, current = heapq.heappop(open_heap)
            if current in closed:
                continue
            if current == goal:
                path: List[Node3D] = []
                node: Optional[Node3D] = current
                while node is not None:
                    path.append(node)
                    node = came_from[node]
                path.reverse()

                distance_m = round(cur_g * bmap.cell_size_m, 1)
                est_time = round(distance_m / max(0.3, walk_speed_mps), 1)
                steps = cls.build_instructions(bmap, path, dest_name_en, dest_name_kn)
                return PathResult(
                    found=True,
                    nodes=path,
                    distance_m=distance_m,
                    estimated_time_sec=est_time,
                    steps=steps,
                )

            closed.add(current)
            for neighbor, step_cost in cls._neighbors(bmap, current):
                if neighbor in closed:
                    continue
                tentative_g = cur_g + step_cost
                if tentative_g < g_score.get(neighbor, float("inf")):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_score = tentative_g + cls._heuristic(neighbor, goal)
                    heapq.heappush(open_heap, (f_score, tentative_g, neighbor))

        return PathResult(
            found=False,
            error_en=f"No walkable route found to {dest_name_en}. Path is blocked.",
            error_kn=f"{dest_name_kn} ಗೆ ದಾರಿ ಲಭ್ಯವಿಲ್ಲ. ಮಾರ್ಗ ಮುಚ್ಚಿದೆ.",
        )

    @staticmethod
    def _turn_direction(prev_dir: Tuple[int, int], next_dir: Tuple[int, int]) -> str:
        # Screen coordinates: +x right, +y down. Cross product z = dx1*dy2 - dy1*dx2
        cross = prev_dir[0] * next_dir[1] - prev_dir[1] * next_dir[0]
        if cross > 0:
            return "right"
        if cross < 0:
            return "left"
        return "forward"

    @classmethod
    def build_instructions(
        cls,
        bmap: IndoorBuildingMap,
        path: List[Node3D],
        dest_name_en: str,
        dest_name_kn: str,
    ) -> List[NavStep]:
        """Convert a 3D node path into human-readable English & Kannada steps."""
        if not path:
            return []

        steps: List[NavStep] = [
            NavStep(
                node_index=0,
                floor=path[0][0],
                action="start",
                text_en=f"Start navigation on Floor {path[0][0]} toward {dest_name_en}.",
                text_kn=f"ಮಹಡಿ {path[0][0]} ರಿಂದ {dest_name_kn} ಕಡೆಗೆ ಮಾರ್ಗದರ್ಶನ ಪ್ರಾರಂಭಿಸಿ.",
            )
        ]

        i = 0
        prev_dir: Optional[Tuple[int, int]] = None
        while i < len(path) - 1:
            cur = path[i]
            nxt = path[i + 1]

            # Floor transition
            if cur[0] != nxt[0]:
                # Find connector name
                conn_en, conn_kn = "Stairs/Elevator", "ಮೆಟ್ಟಿಲು/ಲಿಫ್ಟ್"
                for room in bmap.floors[cur[0]].rooms:
                    if room.door_node == cur and room.connector_id:
                        conn_en = room.name
                        conn_kn = room.name_kn
                        break
                steps.append(
                    NavStep(
                        node_index=i,
                        floor=nxt[0],
                        action="floor_change",
                        text_en=f"Use {conn_en} to reach Floor {nxt[0]}.",
                        text_kn=f"ಮಹಡಿ {nxt[0]} ತಲುಪಲು {conn_kn} ಬಳಸಿ.",
                    )
                )
                prev_dir = None
                i += 1
                continue

            cur_dir = (nxt[1] - cur[1], nxt[2] - cur[2])
            if prev_dir is not None and cur_dir != prev_dir:
                turn = cls._turn_direction(prev_dir, cur_dir)
                if turn == "left":
                    steps.append(
                        NavStep(
                            node_index=i,
                            floor=cur[0],
                            action="left",
                            text_en="Turn left at corridor.",
                            text_kn="ಕಾರಿಡಾರ್‌ನಲ್ಲಿ ಎಡಕ್ಕೆ ತಿರುಗಿ.",
                        )
                    )
                elif turn == "right":
                    steps.append(
                        NavStep(
                            node_index=i,
                            floor=cur[0],
                            action="right",
                            text_en="Turn right at corridor.",
                            text_kn="ಕಾರಿಡಾರ್‌ನಲ್ಲಿ ಬಲಕ್ಕೆ ತಿರುಗಿ.",
                        )
                    )

            # Group straight segments
            run_len = 0
            j = i
            while j < len(path) - 1 and path[j][0] == path[j + 1][0]:
                d = (path[j + 1][1] - path[j][1], path[j + 1][2] - path[j][2])
                if d != cur_dir:
                    break
                run_len += 1
                j += 1

            dist_m = round(run_len * bmap.cell_size_m, 1)
            steps.append(
                NavStep(
                    node_index=i,
                    floor=cur[0],
                    action="forward",
                    text_en=f"Move forward {dist_m} m along corridor.",
                    text_kn=f"ಕಾರಿಡಾರ್‌ನಲ್ಲಿ {dist_m} ಮೀಟರ್ ಮುಂದೆ ಹೋಗಿ.",
                )
            )
            prev_dir = cur_dir
            i = j

        steps.append(
            NavStep(
                node_index=len(path) - 1,
                floor=path[-1][0],
                action="arrive",
                text_en=f"Arrived at {dest_name_en}.",
                text_kn=f"ನೀವು {dest_name_kn} ತಲುಪಿದ್ದೀರಿ.",
            )
        )
        return steps
