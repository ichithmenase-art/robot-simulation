"""SQLite database persistence for command history and indoor navigation logs."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from typing import Dict, List


class DatabaseManager:
    """Thread-safe SQLite storage for ROBO-KANNADALLI."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS command_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    source TEXT NOT NULL,
                    command TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS navigation_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    building_id TEXT NOT NULL,
                    start_id TEXT NOT NULL,
                    dest_id TEXT NOT NULL,
                    distance_m REAL DEFAULT 0.0,
                    status TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def log_command(self, source: str, command: str) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO command_logs (source, command) VALUES (?, ?)",
                (source, command),
            )
            conn.commit()

    def log_navigation(
        self,
        building_id: str,
        start_id: str,
        dest_id: str,
        distance_m: float,
        status: str,
    ) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO navigation_sessions
                (building_id, start_id, dest_id, distance_m, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (building_id, start_id, dest_id, distance_m, status),
            )
            conn.commit()

    def get_recent_commands(self, limit: int = 15) -> List[Dict[str, str]]:
        with self._lock, closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT created_at, source, command FROM command_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_recent_navigations(self, limit: int = 15) -> List[Dict[str, object]]:
        with self._lock, closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT created_at, building_id, start_id, dest_id, distance_m, status
                FROM navigation_sessions ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
