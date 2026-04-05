from __future__ import annotations

from campussync_desktop.models import Course
from campussync_desktop.repositories.db import Database


class CourseRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list_all(self) -> list[Course]:
        rows = self.db.fetchall("SELECT * FROM courses ORDER BY weekday, start_period, id")
        return [
            Course(
                id=int(row["id"]),
                name=row["name"],
                weekday=int(row["weekday"]),
                start_period=int(row["start_period"]),
                end_period=int(row["end_period"]),
                location=row["location"],
                teacher=row["teacher"],
                weeks=row["weeks"],
                odd_even=row["odd_even"],
                semester_start=row["semester_start"],
            )
            for row in rows
        ]

    def create(self, course: Course) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO courses (
                name, weekday, start_period, end_period, location, teacher, weeks, odd_even, semester_start
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course.name,
                course.weekday,
                course.start_period,
                course.end_period,
                course.location,
                course.teacher,
                course.weeks,
                course.odd_even,
                course.semester_start,
            ),
        )
        return int(cursor.lastrowid)

    def update(self, course: Course) -> None:
        if course.id is None:
            return
        self.db.execute(
            """
            UPDATE courses SET
                name = ?, weekday = ?, start_period = ?, end_period = ?, location = ?,
                teacher = ?, weeks = ?, odd_even = ?, semester_start = ?
            WHERE id = ?
            """,
            (
                course.name,
                course.weekday,
                course.start_period,
                course.end_period,
                course.location,
                course.teacher,
                course.weeks,
                course.odd_even,
                course.semester_start,
                course.id,
            ),
        )

    def delete(self, course_id: int) -> None:
        self.db.execute("DELETE FROM courses WHERE id = ?", (course_id,))

    def replace_all(self, courses: list[Course]) -> None:
        self.db.execute("DELETE FROM courses")
        for course in courses:
            self.create(course)
