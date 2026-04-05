from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from icalendar import Calendar, Event

from campussync_desktop.models import Course, Settings
from campussync_desktop.services.calendar_service import CalendarService


class ImportExportService:
    @staticmethod
    def export_courses_csv(courses: list[Course], file_path: Path) -> None:
        with file_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(
                [
                    "id",
                    "name",
                    "weekday",
                    "start_period",
                    "end_period",
                    "location",
                    "teacher",
                    "weeks",
                    "odd_even",
                    "semester_start",
                ]
            )
            for course in courses:
                writer.writerow(
                    [
                        course.id,
                        course.name,
                        course.weekday,
                        course.start_period,
                        course.end_period,
                        course.location,
                        course.teacher,
                        course.weeks,
                        course.odd_even,
                        course.semester_start,
                    ]
                )

    @staticmethod
    def import_courses_csv(file_path: Path) -> list[Course]:
        items: list[Course] = []
        with file_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            for row in reader:
                items.append(
                    Course(
                        id=int(row["id"]) if row.get("id") else None,
                        name=row["name"],
                        weekday=int(row["weekday"]),
                        start_period=int(row["start_period"]),
                        end_period=int(row["end_period"]),
                        location=row.get("location", ""),
                        teacher=row.get("teacher", ""),
                        weeks=row.get("weeks", "1-16"),
                        odd_even=row.get("odd_even", "all"),
                        semester_start=row.get("semester_start", ""),
                    )
                )
        return items

    @staticmethod
    def export_courses_ical(courses: list[Course], settings: Settings, file_path: Path) -> None:
        calendar = Calendar()
        calendar.add("prodid", "-//CampusSync//Schedule Manager//CN")
        calendar.add("version", "2.0")
        for course in courses:
            for start_dt, end_dt in CalendarService.course_occurrences(course, settings):
                event = Event()
                event.add("summary", course.name)
                event.add("dtstart", start_dt)
                event.add("dtend", end_dt)
                event.add("location", course.location)
                event.add("description", f"教师：{course.teacher} | 周次：{course.weeks}")
                calendar.add_component(event)
        file_path.write_bytes(calendar.to_ical())

    @staticmethod
    def import_courses_ical(file_path: Path) -> list[Course]:
        payload = file_path.read_bytes()
        calendar = Calendar.from_ical(payload)
        items: list[Course] = []
        for component in calendar.walk():
            if component.name != "VEVENT":
                continue
            dtstart = component.decoded("dtstart")
            dtend = component.decoded("dtend")
            summary = str(component.get("summary", "未命名课程"))
            location = str(component.get("location", ""))
            description = str(component.get("description", ""))
            teacher = ""
            if "教师：" in description:
                teacher = description.split("教师：", maxsplit=1)[1].split("|", maxsplit=1)[0].strip()
            weekday = dtstart.weekday() + 1
            start_period = 1
            end_period = max(1, (dtend.hour - dtstart.hour) + 1)
            items.append(
                Course(
                    id=None,
                    name=summary,
                    weekday=weekday,
                    start_period=start_period,
                    end_period=end_period,
                    location=location,
                    teacher=teacher,
                    weeks="1-16",
                    odd_even="all",
                    semester_start=datetime.now().date().isoformat(),
                )
            )
        return items
