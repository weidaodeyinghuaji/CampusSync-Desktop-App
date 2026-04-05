from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from campussync_desktop.constants import DATA_DIR, DB_FILE
from campussync_desktop.models import Settings


class Database:
    def __init__(self, db_path: Path | None = None, encryption_key: str | None = None) -> None:
        self.db_path = db_path or DB_FILE
        self.encryption_key = encryption_key or ""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        if self.encryption_key:
            try:
                self.conn.execute(f"PRAGMA key='{self.encryption_key}'")
            except sqlite3.DatabaseError:
                pass
        self._initialize()

    def _initialize(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                weekday INTEGER NOT NULL,
                start_period INTEGER NOT NULL,
                end_period INTEGER NOT NULL,
                location TEXT NOT NULL,
                teacher TEXT NOT NULL,
                weeks TEXT NOT NULL,
                odd_even TEXT NOT NULL DEFAULT 'all',
                semester_start TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                course_name TEXT NOT NULL,
                deadline TEXT NOT NULL,
                remind_at TEXT DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'medium',
                note TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                semester_start TEXT NOT NULL,
                total_weeks INTEGER NOT NULL DEFAULT 20,
                current_week INTEGER NOT NULL,
                auto_calculate_week INTEGER NOT NULL,
                ocr_engine TEXT NOT NULL,
                ocr_language TEXT NOT NULL,
                cloud_api_url TEXT NOT NULL DEFAULT '',
                cloud_api_key TEXT NOT NULL DEFAULT '',
                cloud_provider TEXT NOT NULL DEFAULT 'openai',
                cloud_model TEXT NOT NULL DEFAULT '',
                remind_enabled INTEGER NOT NULL,
                remind_minutes INTEGER NOT NULL,
                remind_daily_schedule INTEGER NOT NULL,
                remind_ddl INTEGER NOT NULL,
                export_path TEXT NOT NULL,
                theme TEXT NOT NULL,
                language TEXT NOT NULL,
                period_config_json TEXT NOT NULL
            )
            """
        )
        self._ensure_settings_columns()
        default_settings = Settings()
        self.conn.execute(
            """
            INSERT OR IGNORE INTO settings (
                id, semester_start, total_weeks, current_week, auto_calculate_week,
                ocr_engine, ocr_language, cloud_api_url, cloud_api_key, cloud_provider, cloud_model, remind_enabled, remind_minutes,
                remind_daily_schedule, remind_ddl, export_path, theme, language, period_config_json
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                default_settings.semester_start,
                default_settings.total_weeks,
                default_settings.current_week,
                int(default_settings.auto_calculate_week),
                default_settings.ocr_engine,
                default_settings.ocr_language,
                default_settings.cloud_api_url,
                default_settings.cloud_api_key,
                default_settings.cloud_provider,
                default_settings.cloud_model,
                int(default_settings.remind_enabled),
                default_settings.remind_minutes,
                int(default_settings.remind_daily_schedule),
                int(default_settings.remind_ddl),
                default_settings.export_path,
                default_settings.theme,
                default_settings.language,
                default_settings.period_config_json,
            ),
        )
        self.conn.commit()

    def _ensure_settings_columns(self) -> None:
        columns = {row["name"] for row in self.fetchall("PRAGMA table_info(settings)")}
        if "cloud_api_url" not in columns:
            self.conn.execute("ALTER TABLE settings ADD COLUMN cloud_api_url TEXT NOT NULL DEFAULT ''")
        if "cloud_api_key" not in columns:
            self.conn.execute("ALTER TABLE settings ADD COLUMN cloud_api_key TEXT NOT NULL DEFAULT ''")
        if "cloud_provider" not in columns:
            self.conn.execute("ALTER TABLE settings ADD COLUMN cloud_provider TEXT NOT NULL DEFAULT 'openai'")
        if "cloud_model" not in columns:
            self.conn.execute("ALTER TABLE settings ADD COLUMN cloud_model TEXT NOT NULL DEFAULT ''")
        if "total_weeks" not in columns:
            self.conn.execute("ALTER TABLE settings ADD COLUMN total_weeks INTEGER NOT NULL DEFAULT 20")

    def fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        cursor = self.conn.execute(query, params)
        return cursor.fetchall()

    def fetchone(self, query: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        cursor = self.conn.execute(query, params)
        return cursor.fetchone()

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        cursor = self.conn.execute(query, params)
        self.conn.commit()
        return cursor

    def dump_json(self) -> dict[str, Any]:
        return {
            "courses": [dict(row) for row in self.fetchall("SELECT * FROM courses ORDER BY id ASC")],
            "tasks": [dict(row) for row in self.fetchall("SELECT * FROM tasks ORDER BY id ASC")],
            "settings": dict(self.fetchone("SELECT * FROM settings WHERE id = 1") or {}),
        }

    def import_json(self, payload: dict[str, Any]) -> None:
        self.execute("DELETE FROM courses")
        self.execute("DELETE FROM tasks")
        if "courses" in payload:
            for course in payload["courses"]:
                self.execute(
                    """
                    INSERT INTO courses (
                        name, weekday, start_period, end_period, location, teacher, weeks, odd_even, semester_start
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        course["name"],
                        int(course["weekday"]),
                        int(course["start_period"]),
                        int(course["end_period"]),
                        course["location"],
                        course["teacher"],
                        course["weeks"],
                        course.get("odd_even", "all"),
                        course.get("semester_start", ""),
                    ),
                )
        if "tasks" in payload:
            for task in payload["tasks"]:
                self.execute(
                    """
                    INSERT INTO tasks (
                        title, category, course_name, deadline, remind_at, priority, note, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task["title"],
                        task["category"],
                        task["course_name"],
                        task["deadline"],
                        task.get("remind_at", ""),
                        task.get("priority", "medium"),
                        task.get("note", ""),
                        task.get("status", "pending"),
                        task.get("created_at", ""),
                    ),
                )
        settings = payload.get("settings")
        if settings:
            self.execute(
                """
                UPDATE settings SET
                    semester_start = ?,
                    total_weeks = ?,
                    current_week = ?,
                    auto_calculate_week = ?,
                    ocr_engine = ?,
                    ocr_language = ?,
                    cloud_api_url = ?,
                    cloud_api_key = ?,
                    cloud_provider = ?,
                    cloud_model = ?,
                    remind_enabled = ?,
                    remind_minutes = ?,
                    remind_daily_schedule = ?,
                    remind_ddl = ?,
                    export_path = ?,
                    theme = ?,
                    language = ?,
                    period_config_json = ?
                WHERE id = 1
                """,
                (
                    settings["semester_start"],
                    int(settings.get("total_weeks", 20)),
                    int(settings["current_week"]),
                    int(settings["auto_calculate_week"]),
                    settings["ocr_engine"],
                    settings["ocr_language"],
                    settings.get("cloud_api_url", ""),
                    settings.get("cloud_api_key", ""),
                    settings.get("cloud_provider", "openai"),
                    settings.get("cloud_model", ""),
                    int(settings["remind_enabled"]),
                    int(settings["remind_minutes"]),
                    int(settings["remind_daily_schedule"]),
                    int(settings["remind_ddl"]),
                    settings.get("export_path", ""),
                    settings.get("theme", "light"),
                    settings.get("language", "zh"),
                    settings["period_config_json"],
                ),
            )

    def close(self) -> None:
        self.conn.close()
