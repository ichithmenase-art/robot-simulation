"""Modern futuristic Pygame dashboard UI for ROBO-KANNADALLI."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame

from backend import config
from backend.navigation import GridCell, GridMap
from backend.robot import VirtualRobot

UIEvent = Tuple[str, Optional[str]]


def _load_kannada_font(size: int, bold: bool = False) -> pygame.font.Font:
    for candidate in config.KANNADA_FONT_CANDIDATES:
        if Path(candidate).exists():
            try:
                font = pygame.font.Font(candidate, size)
                font.set_bold(bold)
                return font
            except Exception:
                pass
    return pygame.font.SysFont(config.UI_FONT_NAME, size, bold=bold)


def _state_color(state: str) -> Tuple[int, int, int]:
    return {
        config.STATE_IDLE: config.COLORS["accent_cyan"],
        config.STATE_LISTENING: config.COLORS["accent_violet"],
        config.STATE_MOVING: config.COLORS["accent_teal"],
        config.STATE_STOPPED: config.COLORS["accent_amber"],
        config.STATE_REACHED: config.COLORS["accent_emerald"],
        config.STATE_BLOCKED: config.COLORS["accent_rose"],
    }.get(state, config.COLORS["accent_cyan"])


class DashboardUI:
    """Responsive futuristic dashboard rendering all panels and controls."""

    def __init__(self) -> None:
        self.fonts: Dict[str, pygame.font.Font] = {
            "title": pygame.font.SysFont(config.UI_FONT_NAME, 22, bold=True),
            "subtitle": pygame.font.SysFont(config.UI_FONT_NAME, 12),
            "heading": pygame.font.SysFont(config.UI_FONT_NAME, 14, bold=True),
            "body": pygame.font.SysFont(config.UI_FONT_NAME, 13),
            "small": pygame.font.SysFont(config.UI_FONT_NAME, 11),
            "mono": pygame.font.SysFont(config.MONO_FONT_NAME, 12),
            "kn_lg": _load_kannada_font(16, bold=True),
            "kn_md": _load_kannada_font(14, bold=False),
            "kn_sm": _load_kannada_font(12, bold=False),
        }

        self._bg_cache: Optional[pygame.Surface] = None
        self._bg_size: Tuple[int, int] = (0, 0)

        self._buttons: List[Tuple[pygame.Rect, str, Optional[str]]] = []
        self._map_rect: pygame.Rect = pygame.Rect(0, 0, 1, 1)
        self._map_scale: float = 1.0
        self._map_origin: Tuple[int, int] = (0, 0)

    def _get_background(self, width: int, height: int) -> pygame.Surface:
        if self._bg_cache is not None and self._bg_size == (width, height):
            return self._bg_cache

        surf = pygame.Surface((width, height))
        top = config.COLORS["bg_top"]
        bot = config.COLORS["bg_bottom"]
        for y in range(height):
            t = y / max(1, height - 1)
            r = int(top[0] + (bot[0] - top[0]) * t)
            g = int(top[1] + (bot[1] - top[1]) * t)
            b = int(top[2] + (bot[2] - top[2]) * t)
            pygame.draw.line(surf, (r, g, b), (0, y), (width, y))

        self._bg_cache = surf
        self._bg_size = (width, height)
        return surf

    def _draw_card(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        title: str,
        accent: Tuple[int, int, int] = config.COLORS["accent_cyan"],
    ) -> pygame.Rect:
        pygame.draw.rect(surface, config.COLORS["panel_bg"], rect, border_radius=12)
        pygame.draw.rect(surface, config.COLORS["panel_border"], rect, width=1, border_radius=12)
        # Top accent strip
        strip = pygame.Rect(rect.x + 12, rect.y + 1, rect.w - 24, 2)
        pygame.draw.rect(surface, accent, strip, border_radius=1)

        title_surf = self.fonts["heading"].render(title.upper(), True, config.COLORS["text_secondary"])
        surface.blit(title_surf, (rect.x + 14, rect.y + 10))
        return pygame.Rect(rect.x + 12, rect.y + 34, rect.w - 24, rect.h - 44)

    def _draw_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        action_id: str,
        payload: Optional[str] = None,
        accent: Tuple[int, int, int] = config.COLORS["accent_cyan"],
        active: bool = False,
        sub_label_kn: str = "",
    ) -> None:
        mouse_pos = pygame.mouse.get_pos() if pygame.display.get_init() else (-1, -1)
        hovered = rect.collidepoint(mouse_pos)

        if active:
            fill = (
                min(255, accent[0] // 3 + 22),
                min(255, accent[1] // 3 + 28),
                min(255, accent[2] // 3 + 38),
            )
            border = accent
        elif hovered:
            fill = (35, 52, 84)
            border = accent
        else:
            fill = config.COLORS["panel_bg_alt"]
            border = config.COLORS["panel_border"]

        pygame.draw.rect(surface, fill, rect, border_radius=8)
        pygame.draw.rect(surface, border, rect, width=1 if not active else 2, border_radius=8)

        if sub_label_kn:
            en_surf = self.fonts["body"].render(label, True, config.COLORS["text_primary"])
            kn_surf = self.fonts["kn_sm"].render(sub_label_kn, True, accent)
            surface.blit(en_surf, (rect.x + 10, rect.y + 5))
            surface.blit(kn_surf, (rect.x + 10, rect.y + 22))
        else:
            txt_surf = self.fonts["body"].render(label, True, config.COLORS["text_primary"])
            surface.blit(
                txt_surf,
                (rect.centerx - txt_surf.get_width() // 2, rect.centery - txt_surf.get_height() // 2),
            )

        self._buttons.append((rect, action_id, payload))

    def _render_wrapped_text(
        self,
        surface: pygame.Surface,
        text: str,
        font: pygame.font.Font,
        color: Tuple[int, int, int],
        rect: pygame.Rect,
        max_lines: int = 3,
    ) -> None:
        words = text.split(" ")
        lines: List[str] = []
        current = ""
        for word in words:
            test = f"{current} {word}".strip()
            if font.size(test)[0] <= rect.w:
                current = test
            else:
                if current:
                    lines.append(current)
                current = word
                if len(lines) >= max_lines - 1:
                    break
        if current and len(lines) < max_lines:
            lines.append(current)

        y = rect.y
        line_h = font.get_linesize() + 2
        for line in lines:
            surf = font.render(line, True, color)
            surface.blit(surf, (rect.x, y))
            y += line_h

    def render(
        self,
        surface: pygame.Surface,
        grid_map: GridMap,
        robot: VirtualRobot,
        voice_status: str,
        voice_transcript: str,
        voice_continuous: bool,
        speech_text: str,
        gesture_frame: Optional[np.ndarray],
        gesture_label: str,
        gesture_status: str,
        gesture_enabled: bool,
        history: List[str],
    ) -> None:
        """Render the complete futuristic dashboard."""
        self._buttons.clear()
        w, h = surface.get_size()
        surface.blit(self._get_background(w, h), (0, 0))

        margin = 14
        header_h = 54
        self._render_header(surface, w, margin, header_h, grid_map, robot)

        body_y = margin + header_h + 10
        body_h = h - body_y - margin

        left_w = max(270, min(320, int(w * 0.22)))
        right_w = max(280, min(340, int(w * 0.23)))
        center_w = max(360, w - left_w - right_w - margin * 4)

        left_x = margin
        center_x = left_x + left_w + margin
        right_x = center_x + center_w + margin

        # Left Column: Robot Face, Voice Panel, Gesture Webcam Panel
        face_h = int(body_h * 0.34)
        voice_h = int(body_h * 0.26)
        gesture_h = body_h - face_h - voice_h - 20

        self._render_robot_face_panel(
            surface,
            pygame.Rect(left_x, body_y, left_w, face_h),
            robot,
            speech_text,
        )
        self._render_voice_panel(
            surface,
            pygame.Rect(left_x, body_y + face_h + 10, left_w, voice_h),
            voice_status,
            voice_transcript,
            voice_continuous,
        )
        self._render_gesture_panel(
            surface,
            pygame.Rect(left_x, body_y + face_h + voice_h + 20, left_w, gesture_h),
            gesture_frame,
            gesture_label,
            gesture_status,
            gesture_enabled,
        )

        # Center Column: Live Virtual Navigation Map
        self._render_map_panel(
            surface,
            pygame.Rect(center_x, body_y, center_w, body_h),
            grid_map,
            robot,
        )

        # Right Column: Environment, Destinations, Manual Controls, History
        env_h = 88
        dest_h = 224
        ctrl_h = 200
        hist_h = max(120, body_h - env_h - dest_h - ctrl_h - 30)

        self._render_env_panel(
            surface,
            pygame.Rect(right_x, body_y, right_w, env_h),
            grid_map,
        )
        self._render_destinations_panel(
            surface,
            pygame.Rect(right_x, body_y + env_h + 10, right_w, dest_h),
            grid_map,
            robot,
        )
        self._render_controls_panel(
            surface,
            pygame.Rect(right_x, body_y + env_h + dest_h + 20, right_w, ctrl_h),
        )
        self._render_history_panel(
            surface,
            pygame.Rect(right_x, body_y + env_h + dest_h + ctrl_h + 30, right_w, hist_h),
            history,
        )

    def _render_header(
        self,
        surface: pygame.Surface,
        w: int,
        margin: int,
        header_h: int,
        grid_map: GridMap,
        robot: VirtualRobot,
    ) -> None:
        header_rect = pygame.Rect(margin, margin, w - margin * 2, header_h)
        pygame.draw.rect(surface, config.COLORS["panel_bg"], header_rect, border_radius=12)
        pygame.draw.rect(surface, config.COLORS["panel_border"], header_rect, width=1, border_radius=12)

        title = self.fonts["title"].render("ROBO-KANNADALLI", True, config.COLORS["accent_cyan"])
        sub = self.fonts["subtitle"].render(
            "JNNCE | AI Kannada Voice & Vision Guided Virtual Robot",
            True,
            config.COLORS["text_secondary"],
        )
        surface.blit(title, (header_rect.x + 18, header_rect.y + 6))
        surface.blit(sub, (header_rect.x + 18, header_rect.y + 32))

        # Environment Pill
        env_kn = self.fonts["kn_md"].render(
            f"{grid_map.name_en} | {grid_map.name_kn}",
            True,
            config.COLORS["text_primary"],
        )
        env_pill = pygame.Rect(header_rect.centerx - env_kn.get_width() // 2 - 14, header_rect.y + 11, env_kn.get_width() + 28, 32)
        pygame.draw.rect(surface, config.COLORS["panel_bg_alt"], env_pill, border_radius=16)
        pygame.draw.rect(surface, config.COLORS["panel_border"], env_pill, width=1, border_radius=16)
        surface.blit(env_kn, (env_pill.x + 14, env_pill.y + 6))

        # Status Indicator Pill
        state_col = _state_color(robot.state)
        status_text = f"STATUS: {robot.state}"
        if robot.active_mode == "AUTO" and robot.destination_name_en:
            status_text = f"{robot.state} -> {robot.destination_name_en}"
        st_surf = self.fonts["heading"].render(status_text, True, state_col)
        st_pill = pygame.Rect(header_rect.right - st_surf.get_width() - 40, header_rect.y + 11, st_surf.get_width() + 28, 32)
        pygame.draw.rect(surface, config.COLORS["panel_bg_alt"], st_pill, border_radius=16)
        pygame.draw.rect(surface, state_col, st_pill, width=1, border_radius=16)
        pygame.draw.circle(surface, state_col, (st_pill.x + 12, st_pill.centery), 5)
        surface.blit(st_surf, (st_pill.x + 22, st_pill.y + 7))

    def _render_robot_face_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        robot: VirtualRobot,
        speech_text: str,
    ) -> None:
        accent = _state_color(robot.state)
        inner = self._draw_card(surface, rect, "Robot Face & Speech", accent)

        cx = inner.centerx
        cy = inner.y + max(58, int(inner.h * 0.36))
        head_r = min(52, max(38, int(inner.h * 0.27)))

        # Outer pulse ring
        pulse = 4 + int(3 * math.sin(robot.anim_time * 4.0))
        pygame.draw.circle(surface, (accent[0] // 4, accent[1] // 4, accent[2] // 4), (cx, cy), head_r + pulse, width=2)
        pygame.draw.circle(surface, (28, 42, 70), (cx, cy), head_r)
        pygame.draw.circle(surface, accent, (cx, cy), head_r, width=2)

        # Visor
        visor = pygame.Rect(cx - head_r + 10, cy - 18, (head_r - 10) * 2, 26)
        pygame.draw.rect(surface, (10, 16, 30), visor, border_radius=10)

        # Blinking eyes
        blink = (robot.anim_time % 4.2) > 4.05
        eye_y = visor.centery
        eye_dx = 16
        if blink:
            pygame.draw.line(surface, accent, (cx - eye_dx - 7, eye_y), (cx - eye_dx + 7, eye_y), 2)
            pygame.draw.line(surface, accent, (cx + eye_dx - 7, eye_y), (cx + eye_dx + 7, eye_y), 2)
        elif robot.state == config.STATE_REACHED:
            pygame.draw.arc(surface, accent, (cx - eye_dx - 8, eye_y - 6, 16, 12), 0, math.pi, 3)
            pygame.draw.arc(surface, accent, (cx + eye_dx - 8, eye_y - 6, 16, 12), 0, math.pi, 3)
        else:
            eye_r = 7 if robot.state == config.STATE_LISTENING else 6
            pygame.draw.circle(surface, accent, (cx - eye_dx, eye_y), eye_r)
            pygame.draw.circle(surface, accent, (cx + eye_dx, eye_y), eye_r)
            pygame.draw.circle(surface, (240, 255, 255), (cx - eye_dx - 2, eye_y - 2), 2)
            pygame.draw.circle(surface, (240, 255, 255), (cx + eye_dx - 2, eye_y - 2), 2)

        # Animated mouth / voice waveform
        mouth_y = cy + 20
        if robot.is_speaking:
            for i in range(-3, 4):
                bar_h = int(4 + 8 * abs(math.sin(robot.anim_time * 16.0 + i * 0.9)))
                bx = cx + i * 6
                pygame.draw.line(surface, accent, (bx, mouth_y - bar_h // 2), (bx, mouth_y + bar_h // 2), 3)
        else:
            pygame.draw.arc(surface, accent, (cx - 14, mouth_y - 6, 28, 12), math.pi, 2 * math.pi, 2)

        # Kannada Speech Bubble
        speech_box = pygame.Rect(inner.x, cy + head_r + 10, inner.w, max(44, inner.bottom - (cy + head_r + 10)))
        pygame.draw.rect(surface, config.COLORS["panel_bg_alt"], speech_box, border_radius=8)
        pygame.draw.rect(surface, config.COLORS["panel_border"], speech_box, width=1, border_radius=8)
        display_kn = speech_text or config.KANNADA_RESPONSES["welcome"]
        self._render_wrapped_text(
            surface,
            display_kn,
            self.fonts["kn_sm"],
            config.COLORS["text_primary"],
            pygame.Rect(speech_box.x + 8, speech_box.y + 6, speech_box.w - 16, speech_box.h - 10),
            max_lines=3,
        )

    def _render_voice_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        voice_status: str,
        voice_transcript: str,
        voice_continuous: bool,
    ) -> None:
        accent = (
            config.COLORS["accent_violet"]
            if voice_status in ("LISTENING", "RECOGNIZING")
            else config.COLORS["accent_cyan"]
        )
        inner = self._draw_card(surface, rect, "Kannada Voice (kn-IN)", accent)

        status_col = {
            "READY": config.COLORS["accent_emerald"],
            "LISTENING": config.COLORS["accent_violet"],
            "RECOGNIZING": config.COLORS["accent_amber"],
            "OFFLINE": config.COLORS["accent_rose"],
            "MIC_UNAVAILABLE": config.COLORS["accent_rose"],
        }.get(voice_status, config.COLORS["text_secondary"])

        st_surf = self.fonts["small"].render(f"MIC: {voice_status}", True, status_col)
        surface.blit(st_surf, (inner.x, inner.y))

        btn_y = inner.y + 20
        btn_w = (inner.w - 8) // 2
        self._draw_button(
            surface,
            pygame.Rect(inner.x, btn_y, btn_w, 32),
            "Listen (V)",
            "VOICE_ONCE",
            accent=config.COLORS["accent_violet"],
            active=(voice_status == "LISTENING"),
        )
        self._draw_button(
            surface,
            pygame.Rect(inner.x + btn_w + 8, btn_y, btn_w, 32),
            "Auto: ON" if voice_continuous else "Auto: OFF",
            "VOICE_TOGGLE",
            accent=config.COLORS["accent_teal"],
            active=voice_continuous,
        )

        rec_box = pygame.Rect(inner.x, btn_y + 40, inner.w, max(44, inner.bottom - (btn_y + 40)))
        pygame.draw.rect(surface, config.COLORS["panel_bg_alt"], rec_box, border_radius=8)
        lbl = self.fonts["small"].render("Recognized Kannada Command:", True, config.COLORS["text_muted"])
        surface.blit(lbl, (rec_box.x + 8, rec_box.y + 4))
        shown = voice_transcript if voice_transcript else "ಹೇಳಿ: ಮುಂದೆ ಹೋಗು / ಆಸ್ಪತ್ರೆ / ನಿಲ್ಲು"
        self._render_wrapped_text(
            surface,
            shown,
            self.fonts["kn_md"],
            config.COLORS["accent_cyan"] if voice_transcript else config.COLORS["text_secondary"],
            pygame.Rect(rec_box.x + 8, rec_box.y + 20, rec_box.w - 16, rec_box.h - 24),
            max_lines=2,
        )

    def _render_gesture_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        gesture_frame: Optional[np.ndarray],
        gesture_label: str,
        gesture_status: str,
        gesture_enabled: bool,
    ) -> None:
        inner = self._draw_card(surface, rect, "Vision & Hand Gestures", config.COLORS["accent_teal"])

        top_bar_h = 28
        btn_w = 100
        badge = self.fonts["body"].render(f"Gesture: {gesture_label}", True, config.COLORS["accent_teal"])
        surface.blit(badge, (inner.x, inner.y + 4))
        self._draw_button(
            surface,
            pygame.Rect(inner.right - btn_w, inner.y, btn_w, 24),
            "Cam: ON" if gesture_enabled else "Cam: OFF",
            "GESTURE_TOGGLE",
            accent=config.COLORS["accent_teal"],
            active=gesture_enabled,
        )

        cam_rect = pygame.Rect(inner.x, inner.y + top_bar_h + 4, inner.w, max(60, inner.h - top_bar_h - 6))
        pygame.draw.rect(surface, (10, 15, 26), cam_rect, border_radius=8)

        if gesture_frame is not None and gesture_enabled:
            fh, fw, _ = gesture_frame.shape
            scale = min(cam_rect.w / fw, cam_rect.h / fh)
            nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))
            cam_surf = pygame.surfarray.make_surface(np.transpose(gesture_frame, (1, 0, 2)))
            cam_surf = pygame.transform.smoothscale(cam_surf, (nw, nh))
            surface.blit(cam_surf, (cam_rect.centerx - nw // 2, cam_rect.centery - nh // 2))
        else:
            msg = "Webcam Paused (Press G)" if not gesture_enabled else f"Camera: {gesture_status}"
            hint = "1:Fwd  2:Left  3:Right  4+:Stop"
            m_surf = self.fonts["body"].render(msg, True, config.COLORS["text_secondary"])
            h_surf = self.fonts["small"].render(hint, True, config.COLORS["text_muted"])
            surface.blit(m_surf, (cam_rect.centerx - m_surf.get_width() // 2, cam_rect.centery - 14))
            surface.blit(h_surf, (cam_rect.centerx - h_surf.get_width() // 2, cam_rect.centery + 8))

        pygame.draw.rect(surface, config.COLORS["panel_border"], cam_rect, width=1, border_radius=8)

    def _render_map_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        grid_map: GridMap,
        robot: VirtualRobot,
    ) -> None:
        inner = self._draw_card(
            surface,
            rect,
            f"Live A* Navigation Map — {grid_map.name_en}",
            config.COLORS["accent_cyan"],
        )

        footer_h = 24
        avail_w = inner.w
        avail_h = max(100, inner.h - footer_h)

        scale = min(avail_w / grid_map.world_width, avail_h / grid_map.world_height)
        map_w = int(grid_map.world_width * scale)
        map_h = int(grid_map.world_height * scale)
        ox = inner.x + (avail_w - map_w) // 2
        oy = inner.y + (avail_h - map_h) // 2

        self._map_rect = pygame.Rect(ox, oy, map_w, map_h)
        self._map_scale = scale
        self._map_origin = (ox, oy)

        floor_col = (
            config.COLORS["floor_hospital"]
            if grid_map.env_key == "hospital"
            else config.COLORS["floor_college"]
        )
        pygame.draw.rect(surface, floor_col, self._map_rect, border_radius=6)

        tile_px = grid_map.tile_size * scale

        # Grid lines
        for c in range(grid_map.cols + 1):
            gx = int(ox + c * tile_px)
            pygame.draw.line(surface, config.COLORS["grid_line"], (gx, oy), (gx, oy + map_h))
        for r in range(grid_map.rows + 1):
            gy = int(oy + r * tile_px)
            pygame.draw.line(surface, config.COLORS["grid_line"], (ox, gy), (ox + map_w, gy))

        # Static obstacles
        for c, r in grid_map.obstacles:
            cell_rect = pygame.Rect(
                int(ox + c * tile_px + 1),
                int(oy + r * tile_px + 1),
                max(2, int(tile_px - 2)),
                max(2, int(tile_px - 2)),
            )
            pygame.draw.rect(surface, config.COLORS["obstacle_fill"], cell_rect, border_radius=4)
            pygame.draw.rect(surface, config.COLORS["obstacle_border"], cell_rect, width=1, border_radius=4)

        # Dynamic user-toggled obstacles
        for c, r in grid_map.dynamic_obstacles:
            cell_rect = pygame.Rect(
                int(ox + c * tile_px + 2),
                int(oy + r * tile_px + 2),
                max(2, int(tile_px - 4)),
                max(2, int(tile_px - 4)),
            )
            pygame.draw.rect(surface, (140, 80, 20), cell_rect, border_radius=4)
            pygame.draw.rect(surface, config.COLORS["accent_amber"], cell_rect, width=2, border_radius=4)

        # Destinations
        for dest in grid_map.destinations.values():
            dc, dr = dest["cell"]
            col = dest["color"]
            wx, wy = grid_map.grid_to_world(dc, dr)
            px = int(ox + wx * scale)
            py = int(oy + wy * scale)
            pulse_r = int(tile_px * 0.44 + 2 * math.sin(robot.anim_time * 3.5))
            pygame.draw.circle(surface, col, (px, py), max(6, pulse_r), width=2)
            pygame.draw.circle(surface, col, (px, py), max(3, int(tile_px * 0.2)))

            lbl = self.fonts["small"].render(dest["name_en"], True, col)
            surface.blit(lbl, (px - lbl.get_width() // 2, py - int(tile_px * 0.72)))

        # A* Calculated Path
        if len(robot.path) >= 2:
            pts = [
                (
                    int(ox + grid_map.grid_to_world(c, r)[0] * scale),
                    int(oy + grid_map.grid_to_world(c, r)[1] * scale),
                )
                for c, r in robot.path
            ]
            pygame.draw.lines(surface, config.COLORS["path_line"], False, pts, 3)
            for idx, pt in enumerate(pts):
                if idx >= robot.waypoint_index:
                    pygame.draw.circle(surface, config.COLORS["accent_emerald"], pt, 4)

        # Animated Virtual Robot
        rx = int(ox + robot.x * scale)
        ry = int(oy + robot.y * scale)
        rr = max(7, int(robot.radius * scale))

        # Sensor / LiDAR cone
        rad = math.radians(robot.angle)
        cone_len = rr * 2.5
        p1 = (rx, ry)
        p2 = (
            int(rx + math.cos(rad - 0.35) * cone_len),
            int(ry + math.sin(rad - 0.35) * cone_len),
        )
        p3 = (
            int(rx + math.cos(rad + 0.35) * cone_len),
            int(ry + math.sin(rad + 0.35) * cone_len),
        )
        pygame.draw.polygon(surface, (20, 90, 120), [p1, p2, p3])

        # Robot body
        body_col = _state_color(robot.state)
        pygame.draw.circle(surface, (15, 25, 45), (rx, ry), rr + 2)
        pygame.draw.circle(surface, body_col, (rx, ry), rr)
        pygame.draw.circle(surface, config.COLORS["robot_core"], (rx, ry), max(3, rr // 2))

        # Heading pointer
        hx = int(rx + math.cos(rad) * (rr + 4))
        hy = int(ry + math.sin(rad) * (rr + 4))
        pygame.draw.line(surface, (255, 255, 255), (rx, ry), (hx, hy), 3)

        pygame.draw.rect(surface, config.COLORS["panel_border"], self._map_rect, width=1, border_radius=6)

        hint = self.fonts["small"].render(
            "Left-Click Map: Navigate with A*   |   Right-Click Cell: Add/Remove Obstacle",
            True,
            config.COLORS["text_muted"],
        )
        surface.blit(hint, (inner.centerx - hint.get_width() // 2, inner.bottom - 18))

    def _render_env_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        grid_map: GridMap,
    ) -> None:
        inner = self._draw_card(surface, rect, "Environment", config.COLORS["accent_cyan"])
        btn_w = (inner.w - 16) // 3
        self._draw_button(
            surface,
            pygame.Rect(inner.x, inner.y + 4, btn_w, 34),
            "Hospital",
            "ENV",
            "hospital",
            active=(grid_map.env_key == "hospital"),
        )
        self._draw_button(
            surface,
            pygame.Rect(inner.x + btn_w + 8, inner.y + 4, btn_w, 34),
            "College",
            "ENV",
            "college",
            active=(grid_map.env_key == "college"),
        )
        self._draw_button(
            surface,
            pygame.Rect(inner.x + (btn_w + 8) * 2, inner.y + 4, btn_w, 34),
            "Reset",
            "RESET",
            accent=config.COLORS["accent_amber"],
        )

    def _render_destinations_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        grid_map: GridMap,
        robot: VirtualRobot,
    ) -> None:
        inner = self._draw_card(surface, rect, "Destinations (A* Auto)", config.COLORS["accent_emerald"])
        y = inner.y + 2
        btn_h = 40
        gap = 6
        for dest_key, dest in grid_map.destinations.items():
            is_active = (
                robot.active_mode == "AUTO"
                and robot.goal_cell == tuple(dest["cell"])
            )
            self._draw_button(
                surface,
                pygame.Rect(inner.x, y, inner.w, btn_h),
                dest["name_en"],
                "DEST",
                dest_key,
                accent=dest["color"],
                active=is_active,
                sub_label_kn=dest["name_kn"],
            )
            y += btn_h + gap

    def _render_controls_panel(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        inner = self._draw_card(surface, rect, "Manual & Keyboard Controls", config.COLORS["accent_amber"])
        bw = (inner.w - 12) // 3
        bh = 34
        y0 = inner.y + 4

        self._draw_button(surface, pygame.Rect(inner.x + bw + 6, y0, bw, bh), "Forward (W)", "MOVE", "FORWARD")
        self._draw_button(surface, pygame.Rect(inner.x, y0 + bh + 6, bw, bh), "Left (A)", "MOVE", "LEFT")
        self._draw_button(
            surface,
            pygame.Rect(inner.x + bw + 6, y0 + bh + 6, bw, bh),
            "STOP",
            "MOVE",
            "STOP",
            accent=config.COLORS["accent_rose"],
        )
        self._draw_button(surface, pygame.Rect(inner.x + (bw + 6) * 2, y0 + bh + 6, bw, bh), "Right (D)", "MOVE", "RIGHT")
        self._draw_button(surface, pygame.Rect(inner.x + bw + 6, y0 + (bh + 6) * 2, bw, bh), "Back (S)", "MOVE", "BACKWARD")

        keys_txt = self.fonts["small"].render(
            "Keys: WASD/Arrows Move | Space Stop | V Voice | G Cam | E Env",
            True,
            config.COLORS["text_muted"],
        )
        surface.blit(keys_txt, (inner.x, inner.bottom - 18))

    def _render_history_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        history: List[str],
    ) -> None:
        inner = self._draw_card(surface, rect, "Command History", config.COLORS["accent_violet"])
        y = inner.y + 2
        line_h = 20
        max_items = max(1, inner.h // line_h)
        for item in history[-max_items:][::-1]:
            surf = self.fonts["kn_sm"].render(item, True, config.COLORS["text_secondary"])
            surface.blit(surf, (inner.x, y))
            y += line_h

    def handle_click(self, pos: Tuple[int, int], button: int) -> Optional[Tuple[str, Optional[str]]]:
        """Map a mouse click to a UI button action or a map cell interaction."""
        if button == 1:
            for rect, action_id, payload in self._buttons:
                if rect.collidepoint(pos):
                    return (action_id, payload)

        if self._map_rect.collidepoint(pos):
            ox, oy = self._map_origin
            tile_px = config.TILE_SIZE * self._map_scale
            col = int((pos[0] - ox) // tile_px)
            row = int((pos[1] - oy) // tile_px)
            cell_str = f"{col},{row}"
            if button == 1:
                return ("MAP_NAV", cell_str)
            if button == 3:
                return ("MAP_OBSTACLE", cell_str)

        return None
