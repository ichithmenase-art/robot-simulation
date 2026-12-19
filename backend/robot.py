"""Virtual Robot kinematics, collision avoidance, and animation state."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from backend import config
from backend.navigation import AStarPlanner, GridCell, GridMap, WorldPos


def _normalize_angle(deg: float) -> float:
    """Wrap angle to (-180, 180]."""
    while deg > 180.0:
        deg -= 360.0
    while deg <= -180.0:
        deg += 360.0
    return deg


class VirtualRobot:
    """Animated 2D virtual robot with A* path following and obstacle collision checks."""

    def __init__(self, grid_map: GridMap) -> None:
        self.grid_map = grid_map
        self.radius: float = config.ROBOT_RADIUS
        self.speed: float = config.ROBOT_SPEED
        self.turn_speed: float = config.ROBOT_TURN_SPEED

        self.x: float = 0.0
        self.y: float = 0.0
        self.angle: float = -90.0  # Facing Up
        self.target_angle: Optional[float] = None

        self.state: str = config.STATE_IDLE
        self.active_mode: str = "MANUAL"  # "AUTO" or "MANUAL"

        # Autonomous A* navigation
        self.path: List[GridCell] = []
        self.waypoint_index: int = 0
        self.goal_cell: Optional[GridCell] = None
        self.destination_name_en: str = ""
        self.destination_name_kn: str = ""

        # Timed manual pulse (from voice or gesture)
        self._pulse_timer: float = 0.0
        self._pulse_dir: int = 0  # +1 forward, -1 backward

        # Continuous keyboard input
        self._key_linear: float = 0.0
        self._key_angular: float = 0.0

        # Animation timers
        self.anim_time: float = 0.0
        self.scanner_angle: float = 0.0
        self.wheel_phase: float = 0.0
        self.is_speaking: bool = False
        self.is_listening: bool = False

        # Event flags consumed by main loop for Kannada voice feedback
        self.just_reached_destination: bool = False
        self.just_rerouted: bool = False
        self.just_blocked: bool = False

        self.reset_to_start()

    def reset_to_start(self) -> None:
        """Place the robot at the current map's start cell."""
        sx, sy = self.grid_map.grid_to_world(*self.grid_map.start_cell)
        self.x = sx
        self.y = sy
        self.angle = -90.0
        self.target_angle = None
        self.path.clear()
        self.waypoint_index = 0
        self.goal_cell = None
        self.destination_name_en = ""
        self.destination_name_kn = ""
        self._pulse_timer = 0.0
        self._pulse_dir = 0
        self.state = config.STATE_IDLE
        self.active_mode = "MANUAL"

    def set_path(
        self,
        path: List[GridCell],
        dest_en: str = "Target",
        dest_kn: str = "ಗುರಿ",
    ) -> bool:
        """Assign an A* path for autonomous navigation."""
        if not path:
            self.path.clear()
            self.goal_cell = None
            self.state = config.STATE_BLOCKED
            self.just_blocked = True
            return False

        self.path = list(path)
        self.goal_cell = path[-1]
        self.waypoint_index = 1 if len(path) > 1 else 0
        self.destination_name_en = dest_en
        self.destination_name_kn = dest_kn
        self.active_mode = "AUTO"
        self._pulse_timer = 0.0
        self._pulse_dir = 0
        self.target_angle = None
        self.state = config.STATE_MOVING
        return True

    def navigate_to_cell(
        self,
        goal_cell: GridCell,
        dest_en: str = "Target",
        dest_kn: str = "ಗುರಿ",
    ) -> bool:
        """Plan an A* path from the robot's current cell to goal_cell."""
        start_cell = self.grid_map.world_to_grid(self.x, self.y)
        path = AStarPlanner.find_path(self.grid_map, start_cell, goal_cell)
        return self.set_path(path, dest_en, dest_kn)

    def command_forward(self, duration: float = config.MANUAL_STEP_DURATION) -> None:
        self._cancel_auto()
        self._pulse_dir = 1
        self._pulse_timer = duration
        self.state = config.STATE_MOVING

    def command_backward(self, duration: float = config.MANUAL_STEP_DURATION) -> None:
        self._cancel_auto()
        self._pulse_dir = -1
        self._pulse_timer = duration
        self.state = config.STATE_MOVING

    def command_turn_left(self, degrees: float = 45.0) -> None:
        self._cancel_auto()
        self._pulse_timer = 0.0
        self.target_angle = _normalize_angle(self.angle - degrees)
        self.state = config.STATE_MOVING

    def command_turn_right(self, degrees: float = 45.0) -> None:
        self._cancel_auto()
        self._pulse_timer = 0.0
        self.target_angle = _normalize_angle(self.angle + degrees)
        self.state = config.STATE_MOVING

    def stop(self) -> None:
        self._cancel_auto()
        self._pulse_timer = 0.0
        self._pulse_dir = 0
        self.target_angle = None
        self.state = config.STATE_STOPPED

    def set_keyboard_input(self, linear: float, angular: float) -> None:
        """Set continuous manual control (-1..1 for linear and angular)."""
        if linear != 0.0 or angular != 0.0:
            self._cancel_auto()
            self._pulse_timer = 0.0
            self.target_angle = None
        self._key_linear = linear
        self._key_angular = angular

    def _cancel_auto(self) -> None:
        self.active_mode = "MANUAL"
        self.path.clear()
        self.goal_cell = None

    def update(self, dt: float) -> None:
        """Advance robot simulation by dt seconds."""
        dt = min(dt, 0.05)  # Clamp delta time for stability
        self.anim_time += dt
        self.scanner_angle = (self.scanner_angle + 140.0 * dt) % 360.0

        if self.active_mode == "AUTO" and self.path:
            self._update_autonomous(dt)
        else:
            self._update_manual(dt)

        if self.state == config.STATE_MOVING:
            self.wheel_phase = (self.wheel_phase + 10.0 * dt) % (2 * math.pi)

    def _update_autonomous(self, dt: float) -> None:
        # Check if an obstacle was placed on the remaining path -> reroute!
        remaining = self.path[self.waypoint_index :]
        if remaining and not AStarPlanner.is_path_clear(self.grid_map, remaining):
            if self.goal_cell is not None:
                current_cell = self.grid_map.world_to_grid(self.x, self.y)
                new_path = AStarPlanner.find_path(self.grid_map, current_cell, self.goal_cell)
                if new_path:
                    self.path = new_path
                    self.waypoint_index = 1 if len(new_path) > 1 else 0
                    self.just_rerouted = True
                else:
                    self._cancel_auto()
                    self.state = config.STATE_BLOCKED
                    self.just_blocked = True
                    return

        if self.waypoint_index >= len(self.path):
            self._arrive_at_goal()
            return

        tx, ty = self.grid_map.grid_to_world(*self.path[self.waypoint_index])
        dx = tx - self.x
        dy = ty - self.y
        dist = math.hypot(dx, dy)

        if dist < 4.0:
            self.waypoint_index += 1
            if self.waypoint_index >= len(self.path):
                self._arrive_at_goal()
            return

        desired_angle = math.degrees(math.atan2(dy, dx))
        angle_diff = _normalize_angle(desired_angle - self.angle)
        max_turn = self.turn_speed * dt
        if abs(angle_diff) <= max_turn:
            self.angle = desired_angle
        else:
            self.angle = _normalize_angle(self.angle + math.copysign(max_turn, angle_diff))

        # Move forward smoothly once roughly aligned
        if abs(angle_diff) < 55.0:
            step = min(dist, self.speed * dt)
            rad = math.radians(self.angle)
            moved = self._try_move(math.cos(rad) * step, math.sin(rad) * step)
            if not moved:
                self.state = config.STATE_BLOCKED
                self.just_blocked = True
                return

        self.state = config.STATE_MOVING

    def _arrive_at_goal(self) -> None:
        self.path.clear()
        self.active_mode = "MANUAL"
        self.state = config.STATE_REACHED
        self.just_reached_destination = True

    def _update_manual(self, dt: float) -> None:
        moving = False

        # Smooth target angle turn
        if self.target_angle is not None:
            diff = _normalize_angle(self.target_angle - self.angle)
            max_turn = self.turn_speed * dt
            if abs(diff) <= max_turn:
                self.angle = self.target_angle
                self.target_angle = None
            else:
                self.angle = _normalize_angle(self.angle + math.copysign(max_turn, diff))
                moving = True

        # Continuous keyboard rotation
        if self._key_angular != 0.0:
            self.angle = _normalize_angle(self.angle + self._key_angular * self.turn_speed * dt)
            moving = True

        # Linear movement (timed pulse or keyboard)
        linear_dir = 0.0
        if self._key_linear != 0.0:
            linear_dir = self._key_linear
        elif self._pulse_timer > 0.0:
            self._pulse_timer = max(0.0, self._pulse_timer - dt)
            linear_dir = float(self._pulse_dir)
            if self._pulse_timer == 0.0:
                self._pulse_dir = 0

        if linear_dir != 0.0:
            rad = math.radians(self.angle)
            step = self.speed * dt * linear_dir
            moved = self._try_move(math.cos(rad) * step, math.sin(rad) * step)
            if moved:
                moving = True
            else:
                self._pulse_timer = 0.0
                self._pulse_dir = 0
                self.state = config.STATE_BLOCKED
                self.just_blocked = True
                return

        if moving:
            self.state = config.STATE_MOVING
        elif self.is_listening:
            self.state = config.STATE_LISTENING
        elif self.state == config.STATE_MOVING:
            self.state = config.STATE_IDLE

    def _try_move(self, dx: float, dy: float) -> bool:
        """Move by (dx, dy) with obstacle collision prevention and wall sliding."""
        if not self.grid_map.collides_circle(self.x + dx, self.y + dy, self.radius):
            self.x += dx
            self.y += dy
            return True

        # Try sliding along X or Y independently
        moved = False
        if dx != 0.0 and not self.grid_map.collides_circle(self.x + dx, self.y, self.radius):
            self.x += dx
            moved = True
        if dy != 0.0 and not self.grid_map.collides_circle(self.x, self.y + dy, self.radius):
            self.y += dy
            moved = True
        return moved

    @property
    def grid_cell(self) -> GridCell:
        return self.grid_map.world_to_grid(self.x, self.y)

    @property
    def position(self) -> WorldPos:
        return (self.x, self.y)
