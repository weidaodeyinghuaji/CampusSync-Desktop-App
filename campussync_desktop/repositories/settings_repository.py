from __future__ import annotations

from campussync_desktop.models import Settings
from campussync_desktop.repositories.db import Database


class SettingsRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self) -> Settings:
        row = self.db.fetchone("SELECT * FROM settings WHERE id = 1")
        if row is None:
            return Settings()
        payload = dict(row)
        return Settings(
            semester_start=payload["semester_start"],
            total_weeks=int(payload.get("total_weeks", 20)),
            current_week=int(payload["current_week"]),
            auto_calculate_week=bool(payload["auto_calculate_week"]),
            ocr_engine=payload["ocr_engine"],
            ocr_language=payload["ocr_language"],
            cloud_api_url=payload.get("cloud_api_url", ""),
            cloud_api_key=payload.get("cloud_api_key", ""),
            cloud_provider=payload.get("cloud_provider", "openai"),
            cloud_model=payload.get("cloud_model", ""),
            remind_enabled=bool(payload["remind_enabled"]),
            remind_minutes=int(payload["remind_minutes"]),
            remind_daily_schedule=bool(payload["remind_daily_schedule"]),
            remind_ddl=bool(payload["remind_ddl"]),
            export_path=payload["export_path"],
            theme=payload["theme"],
            language=payload["language"],
            period_config_json=payload["period_config_json"],
        )

    def save(self, settings: Settings) -> None:
        self.db.execute(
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
                settings.semester_start,
                settings.total_weeks,
                settings.current_week,
                int(settings.auto_calculate_week),
                settings.ocr_engine,
                settings.ocr_language,
                settings.cloud_api_url,
                settings.cloud_api_key,
                settings.cloud_provider,
                settings.cloud_model,
                int(settings.remind_enabled),
                settings.remind_minutes,
                int(settings.remind_daily_schedule),
                int(settings.remind_ddl),
                settings.export_path,
                settings.theme,
                settings.language,
                settings.period_config_json,
            ),
        )
