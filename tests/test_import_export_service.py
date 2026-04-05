from pathlib import Path

from campussync_desktop.models import Course, Settings
from campussync_desktop.services.import_export_service import ImportExportService


def test_csv_round_trip(tmp_path: Path) -> None:
    csv_path = tmp_path / "courses.csv"
    courses = [
        Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-16"),
        Course(None, "英语", 2, 3, 4, "B201", "李老师", "1-8"),
    ]
    ImportExportService.export_courses_csv(courses, csv_path)
    loaded = ImportExportService.import_courses_csv(csv_path)
    assert len(loaded) == 2
    assert loaded[0].name == "高数"


def test_ical_export(tmp_path: Path) -> None:
    ics_path = tmp_path / "schedule.ics"
    settings = Settings(semester_start="2026-02-23", semester_end="2026-07-01")
    courses = [Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-2")]
    ImportExportService.export_courses_ical(courses, settings, ics_path)
    assert ics_path.exists()
    payload = ics_path.read_text(encoding="utf-8")
    assert "VEVENT" in payload
