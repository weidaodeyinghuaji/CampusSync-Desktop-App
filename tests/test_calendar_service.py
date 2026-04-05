from campussync_desktop.models import Course, Settings
from campussync_desktop.services.calendar_service import CalendarService


def test_parse_weeks_range_and_list() -> None:
    weeks = CalendarService.parse_weeks("1-4,6,8-9", "all")
    assert weeks == [1, 2, 3, 4, 6, 8, 9]


def test_parse_weeks_odd_filter() -> None:
    weeks = CalendarService.parse_weeks("1-8", "odd")
    assert weeks == [1, 3, 5, 7]


def test_detect_conflict() -> None:
    c1 = Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-16")
    c2 = Course(None, "英语", 1, 2, 3, "B201", "李老师", "1-16")
    c3 = Course(None, "历史", 2, 2, 3, "C301", "王老师", "1-16")
    conflicts = CalendarService.detect_conflicts([c1, c2, c3])
    assert len(conflicts) == 1


def test_course_occurrences_count() -> None:
    course = Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-4")
    settings = Settings(semester_start="2026-02-23", semester_end="2026-06-30")
    items = CalendarService.course_occurrences(course, settings)
    assert len(items) == 4


def test_parse_weeks_tolerates_malformed_ocr_ranges() -> None:
    weeks = CalendarService.parse_weeks("3-46-17", "all")
    assert weeks == list(range(3, 5)) + list(range(6, 18))
