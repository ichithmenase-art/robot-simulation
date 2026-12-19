"""Grid environment and A* intelligent pathfinding for ROBO-KANNADALLI."""

from __future__ import annotations

import heapq
import math
from typing import Dict, List, Optional, Set, Tuple

from backend import config

GridCell = Tuple[int, int]
WorldPos = Tuple[float, float]


class GridMap:
    """2D top-down grid map supporting multiple environments and obstacles."""

    def __init__(self, env_key: str = "hospital") -> None:
        self.cols: int = config.GRID_COLS
        self.rows: int = config.GRID_ROWS
        self.tile_size: int = config.TILE_SIZE
        self.world_width: int = self.cols * self.tile_size
        self.world_height: int = self.rows * self.tile_size

        self.env_key: str = env_key
        self.name_en: str = ""
        self.name_kn: str = ""
        self.start_cell: GridCell = (2, 13)
        self.obstacles: Set[GridCell] = set()
        self.dynamic_obstacles: Set[GridCell] = set()
        self.destinations: Dict[str, dict] = {}

        self.load_environment(env_key)

    def load_environment(self, env_key: str) -> None:
        """Load obstacles and destinations for the given environment key."""
        if env_key not in config.ENVIRONMENTS:
            raise ValueError(f"Unknown environment: {env_key}")

        env = config.ENVIRONMENTS[env_key]
        self.env_key = env_key
        self.name_en = env["name_en"]
        self.name_kn = env["name_kn"]
        self.start_cell = tuple(env["start"])
        self.destinations = {
            k: dict(v) for k, v in env["destinations"].items()
        }

        self.obstacles.clear()
        self.dynamic_obstacles.clear()
        for c1, r1, c2, r2 in env["obstacle_rects"]:
            for c in range(min(c1, c2), max(c1, c2) + 1):
                for r in range(min(r1, r2), max(r1, r2) + 1):
                    if self.in_bounds(c, r):
                        self.obstacles.add((c, r))

        # Ensure start and destination cells are always walkable
        self.obstacles.discard(self.start_cell)
        for dest in self.destinations.values():
            self.obstacles.discard(tuple(dest["cell"]))

    def in_bounds(self, col: int, row: int) -> bool:
        return 0 <= col < self.cols and 0 <= row < self.rows

    def is_walkable(self, col: int, row: int) -> bool:
        if not self.in_bounds(col, row):
            return False
        return (col, row) not in self.obstacles and (col, row) not in self.dynamic_obstacles

    def toggle_dynamic_obstacle(self, col: int, row: int) -> bool:
        """Toggle a user-placed obstacle cell; returns True if map changed."""
        if not self.in_bounds(col, row):
            return False
        cell = (col, row)
        if cell in self.obstacles or cell == self.start_cell:
            return False
        for dest in self.destinations.values():
            if tuple(dest["cell"]) == cell:
                return False

        if cell in self.dynamic_obstacles:
            self.dynamic_obstacles.remove(cell)
        else:
            self.dynamic_obstacles.add(cell)
        return True

    def grid_to_world(self, col: int, row: int) -> WorldPos:
        """Return the center world (x, y) coordinates of a grid cell."""
        return (
            (col + 0.5) * self.tile_size,
            (row + 0.5) * self.tile_size,
        )

    def world_to_grid(self, x: float, y: float) -> GridCell:
        """Return the (col, row) grid cell containing world (x, y)."""
        col = max(0, min(self.cols - 1, int(x // self.tile_size)))
        row = max(0, min(self.rows - 1, int(y // self.tile_size)))
        return (col, row)

    def collides_circle(self, x: float, y: float, radius: float) -> bool:
        """Check if a circle at (x, y) collides with boundaries or obstacles."""
        if (
            x - radius < 0
            or x + radius > self.world_width
            or y - radius < 0
            or y + radius > self.world_height
        ):
            return True

        min_col = max(0, int((x - radius) // self.tile_size))
        max_col = min(self.cols - 1, int((x + radius) // self.tile_size))
        min_row = max(0, int((y - radius) // self.tile_size))
        max_row = min(self.rows - 1, int((y + radius) // self.tile_size))

        for col in range(min_col, max_col + 1):
            for row in range(min_row, max_row + 1):
                if not self.is_walkable(col, row):
                    rx1 = col * self.tile_size
                    ry1 = row * self.tile_size
                    rx2 = rx1 + self.tile_size
                    ry2 = ry1 + self.tile_size
                    closest_x = max(rx1, min(x, rx2))
                    closest_y = max(ry1, min(y, ry2))
                    dx = x - closest_x
                    dy = y - closest_y
                    if dx * dx + dy * dy < radius * radius:
                        return True
        return False


class AStarPlanner:
    """A* pathfinding with corner-cutting prevention."""

    # (dcol, drow, cost)
    _MOVES: Tuple[Tuple[int, int, float], ...] = (
        (1, 0, 1.0),
        (-1, 0, 1.0),
        (0, 1, 1.0),
        (0, -1, 1.0),
        (1, 1, math.sqrt(2)),
        (1, -1, math.sqrt(2)),
        (-1, 1, math.sqrt(2)),
        (-1, -1, math.sqrt(2)),
    )

    @staticmethod
    def _heuristic(a: GridCell, b: GridCell) -> float:
        return math.hypot(b[0] - a[0], b[1] - a[1])

    @classmethod
    def find_path(
        cls,
        grid_map: GridMap,
        start: GridCell,
        goal: GridCell,
    ) -> List[GridCell]:
        """Compute shortest obstacle-free path from start to goal using A*.

        Returns a list of grid cells [start, ..., goal], or [] if unreachable.
        """
        if not grid_map.is_walkable(*start) or not grid_map.is_walkable(*goal):
            return []
        if start == goal:
            return [start]

        open_heap: List[Tuple[float, float, GridCell]] = []
        heapq.heappush(open_heap, (cls._heuristic(start, goal), 0.0, start))

        came_from: Dict[GridCell, Optional[GridCell]] = {start: None}
        g_score: Dict[GridCell, float] = {start: 0.0}
        closed: Set[GridCell] = set()

        while open_heap:
            _, current_g, current = heapq.heappop(open_heap)
            if current in closed:
                continue
            if current == goal:
                path: List[GridCell] = []
                node: Optional[GridCell] = current
                while node is not None:
                    path.append(node)
                    node = came_from[node]
                path.reverse()
                return path

            closed.add(current)
            cx, cy = current

            for dc, dr, step_cost in cls._MOVES:
                nx, ny = cx + dc, cy + dr
                if not grid_map.is_walkable(nx, ny):
                    continue
                # Prevent cutting corners diagonally past an obstacle
                if dc != 0 and dr != 0:
                    if not (grid_map.is_walkable(cx + dc, cy) and grid_map.is_walkable(cx, cy + dr)):
                        continue

                neighbor = (nx, ny)
                if neighbor in closed:
                    continue

                tentative_g = current_g + step_cost
                if tentative_g < g_score.get(neighbor, float("inf")):
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_score = tentative_g + cls._heuristic(neighbor, goal)
                    heapq.heappush(open_heap, (f_score, tentative_g, neighbor))

        return []

    @staticmethod
    def is_path_clear(grid_map: GridMap, path: List[GridCell]) -> bool:
        """Return True if every cell in the path is still walkable."""
        return all(grid_map.is_walkable(c, r) for c, r in path)
