"""Unit tests for VirtualRobot kinematics, collision prevention, and navigation."""

from backend import config
from backend.navigation import GridMap
from backend.robot import VirtualRobot


def test_robot_initial_state():
    gm = GridMap("hospital")
    robot = VirtualRobot(gm)
    assert robot.state == config.STATE_IDLE
    assert robot.grid_cell == gm.start_cell


def test_robot_autonomous_navigation_reaches_destination():
    gm = GridMap("hospital")
    robot = VirtualRobot(gm)
    goal = tuple(gm.destinations["reception"]["cell"])
    assert robot.navigate_to_cell(goal, "Reception Counter", "ಸ್ವಾಗತ ಕೌಂಟರ್") is True

    # Simulate up to 20 seconds at 60 FPS
    for _ in range(20 * 60):
        robot.update(1.0 / 60.0)
        if robot.state == config.STATE_REACHED:
            break

    assert robot.state == config.STATE_REACHED
    assert robot.grid_cell == goal
    assert robot.just_reached_destination is True


def test_robot_cannot_pass_through_obstacles():
    gm = GridMap("hospital")
    robot = VirtualRobot(gm)

    # Place robot just below obstacle at (2, 4) facing UP (-90 deg)
    robot.x, robot.y = gm.grid_to_world(2, 5)
    robot.angle = -90.0
    robot.command_forward(duration=2.0)

    for _ in range(120):
        robot.update(1.0 / 60.0)
        assert not gm.collides_circle(robot.x, robot.y, robot.radius)


def test_robot_reroutes_when_obstacle_blocks_active_path():
    gm = GridMap("college")
    robot = VirtualRobot(gm)
    goal = tuple(gm.destinations["library"]["cell"])
    assert robot.navigate_to_cell(goal, "Central Library", "ಗ್ರಂಥಾಲಯ") is True

    # Advance slightly, then block a future cell on the path
    for _ in range(10):
        robot.update(1.0 / 60.0)

    if len(robot.path) > robot.waypoint_index + 1:
        block_cell = robot.path[robot.waypoint_index + 1]
        gm.toggle_dynamic_obstacle(*block_cell)

    for _ in range(30 * 60):
        robot.update(1.0 / 60.0)
        if robot.state == config.STATE_REACHED:
            break

    assert robot.state == config.STATE_REACHED
    assert robot.grid_cell == goal
