"""Unit tests for GridMap and A* pathfinding."""

from backend import config
from backend.navigation import AStarPlanner, GridMap


def test_environments_load_cleanly():
    for env_key in ("hospital", "college"):
        gm = GridMap(env_key)
        assert gm.cols == config.GRID_COLS
        assert gm.rows == config.GRID_ROWS
        assert gm.is_walkable(*gm.start_cell)
        for dest in gm.destinations.values():
            assert gm.is_walkable(*dest["cell"])


def test_astar_finds_valid_path_in_hospital_and_college():
    for env_key in ("hospital", "college"):
        gm = GridMap(env_key)
        for dest_key, dest in gm.destinations.items():
            path = AStarPlanner.find_path(gm, gm.start_cell, tuple(dest["cell"]))
            assert len(path) > 1, f"No path to {dest_key} in {env_key}"
            assert path[0] == gm.start_cell
            assert path[-1] == tuple(dest["cell"])
            assert AStarPlanner.is_path_clear(gm, path)


def test_astar_reroutes_around_dynamic_obstacle():
    gm = GridMap("hospital")
    goal = tuple(gm.destinations["reception"]["cell"])
    original_path = AStarPlanner.find_path(gm, gm.start_cell, goal)
    assert len(original_path) > 3

    # Block an intermediate cell on the original path
    mid_cell = original_path[len(original_path) // 2]
    assert gm.toggle_dynamic_obstacle(*mid_cell) is True
    assert not AStarPlanner.is_path_clear(gm, original_path)

    rerouted_path = AStarPlanner.find_path(gm, gm.start_cell, goal)
    assert len(rerouted_path) > 1
    assert mid_cell not in rerouted_path
    assert AStarPlanner.is_path_clear(gm, rerouted_path)


def test_astar_returns_empty_when_goal_is_walled_off():
    gm = GridMap("hospital")
    goal = (2, 2)
    # Surround (2, 2) completely with dynamic obstacles
    for dc in (-1, 0, 1):
        for dr in (-1, 0, 1):
            if dc == 0 and dr == 0:
                continue
            gm.dynamic_obstacles.add((goal[0] + dc, goal[1] + dr))

    path = AStarPlanner.find_path(gm, gm.start_cell, goal)
    assert path == []
