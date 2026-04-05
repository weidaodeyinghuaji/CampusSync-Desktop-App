import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from campussync_desktop.models import Course, Settings
from campussync_desktop.repositories.course_repository import CourseRepository
from campussync_desktop.repositories.db import Database
from campussync_desktop.repositories.settings_repository import SettingsRepository
from campussync_desktop.services.calendar_service import CalendarService
from campussync_desktop.services.import_export_service import ImportExportService
from campussync_desktop.services.parser_service import ParserService
from campussync_desktop.ui.pages.calendar_page import CalendarPage
from campussync_desktop.ui.pages.settings_page import SettingsPage


def test_settings_save_and_load(tmp_path: Path) -> None:
    db = Database(tmp_path / "settings.db")
    repository = SettingsRepository(db)
    settings = repository.get()
    settings.theme = "dark"
    settings.language = "en"
    repository.save(settings)
    loaded = repository.get()
    assert loaded.theme == "dark"
    assert loaded.language == "en"
    db.close()


def test_db_dump_and_import(tmp_path: Path) -> None:
    db = Database(tmp_path / "dump.db")
    course_repo = CourseRepository(db)
    course_repo.create(Course(None, "线代", 3, 1, 2, "A201", "王老师", "1-8"))
    payload = db.dump_json()
    db.import_json(payload)
    assert len(course_repo.list_all()) == 1
    db.close()


def test_import_ical_and_parser_autocorrect(tmp_path: Path) -> None:
    parser = ParserService()
    corrected = parser.autocorrect("周= 1-16同")
    assert "周三" in corrected
    assert "周" in corrected
    ics_path = tmp_path / "input.ics"
    ics_path.write_text(
        "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nSUMMARY:高数\nDTSTART:20260302T080000Z\n"
        "DTEND:20260302T094000Z\nLOCATION:教一101\nDESCRIPTION:教师：张老师 | 周次：1-16\nEND:VEVENT\nEND:VCALENDAR\n",
        encoding="utf-8",
    )
    courses = ImportExportService.import_courses_ical(ics_path)
    assert len(courses) == 1


def test_period_map_supports_legacy_three_value_rows() -> None:
    period_map = CalendarService.period_map(
        type(
            "LegacySettings",
            (),
            {"period_config_json": '{"1":["第1节","08:00","08:45"],"2":["第2节","08:55","09:40"]}'},
        )()
    )
    assert period_map[1] == ("08:00", "08:45")
    assert period_map[2] == ("08:55", "09:40")


def test_settings_page_load_supports_legacy_period_config() -> None:
    app = QApplication.instance() or QApplication([])
    settings = type(
        "LegacySettings",
        (),
        {
            "semester_start": "2026-02-24",
            "total_weeks": 20,
            "current_week": 1,
            "auto_calculate_week": True,
            "ocr_engine": "auto",
            "ocr_language": "mixed",
            "cloud_provider": "openai",
            "cloud_api_url": "",
            "cloud_api_key": "",
            "cloud_model": "",
            "remind_enabled": True,
            "remind_daily_schedule": True,
            "remind_ddl": True,
            "remind_minutes": 30,
            "export_path": "",
            "theme": "light",
            "language": "zh",
            "period_config_json": '{"1":["第1节","08:00","08:45"],"2":["第2节","08:55","09:40"]}',
        },
    )()
    page = SettingsPage(lambda: settings, lambda value: None, lambda theme: None, lambda language: None)
    assert page.period_table.item(0, 1).text() == "08:00"
    assert page.period_table.item(0, 2).text() == "08:45"
    assert not hasattr(page, "current_week")
    assert app is not None


def test_resolve_week_limits_to_total_weeks(monkeypatch) -> None:
    class FakeDate:
        @staticmethod
        def today():
            return CalendarService.calculate_current_week.__globals__["datetime"].fromisoformat("2026-08-01").date()

    monkeypatch.setitem(CalendarService.calculate_current_week.__globals__, "date", FakeDate)
    settings = Settings(semester_start="2026-02-24", total_weeks=20)
    assert CalendarService.resolve_week(settings) == 20


def test_calendar_page_filters_courses_by_selected_week() -> None:
    app = QApplication.instance() or QApplication([])
    settings = Settings(semester_start="2026-02-24", total_weeks=20)
    courses = [
        Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-4"),
        Course(None, "英语", 2, 3, 4, "B201", "李老师", "2-6"),
    ]
    page = CalendarPage(
        lambda: courses,
        lambda: [],
        lambda: settings,
        lambda imported: None,
        lambda course: 1,
        lambda course: None,
        lambda course_id: None,
        lambda message: None,
    )
    page.week_selector.setValue(1)
    page.refresh()
    assert page.week_courses_table.rowCount() == 1
    assert page.week_courses_table.item(0, 0).text() == "高数"
    page.week_selector.setValue(2)
    page.refresh()
    assert page.week_courses_table.rowCount() == 2
    assert app is not None
