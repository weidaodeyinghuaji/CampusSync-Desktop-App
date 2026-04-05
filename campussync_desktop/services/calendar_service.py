from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime, timedelta
import json
import re
from typing import Iterable

from campussync_desktop.models import Course, Settings


class CalendarService:
    @staticmethod
    def calculate_current_week(semester_start: str, total_weeks: int | None = None) -> int:
        start = datetime.fromisoformat(semester_start).date()
        delta_days = (date.today() - start).days
        current_week = max(1, delta_days // 7 + 1)
        if total_weeks is not None:
            return min(current_week, max(1, total_weeks))
        return current_week

    @staticmethod
    def resolve_week(settings: Settings, target_week: int | None = None) -> int:
        max_week = max(1, getattr(settings, "total_weeks", 20))
        if target_week is not None:
            return min(max(1, target_week), max_week)
        return CalendarService.calculate_current_week(settings.semester_start, max_week)

    @staticmethod
    def parse_weeks(weeks: str, odd_even: str = "all") -> list[int]:
        normalized = weeks.replace("周", "").replace(" ", "").replace("，", ",").replace("、", ",")
        result: set[int] = set()
        for chunk in normalized.split(","):
            if not chunk:
                continue
            if "-" in chunk:
                numbers = CalendarService._expand_week_chunk(chunk)
                if not numbers:
                    continue
                pair_count = len(numbers) // 2
                for index in range(pair_count):
                    start = numbers[index * 2]
                    end = numbers[index * 2 + 1]
                    if start > end:
                        start, end = end, start
                    result.update(range(start, end + 1))
                if len(numbers) % 2 == 1:
                    result.add(numbers[-1])
                continue
            numbers = CalendarService._split_merged_week_token(chunk)
            if not numbers:
                continue
            for value in numbers:
                result.add(value)
        ordered = sorted(result)
        if odd_even == "odd":
            return [week for week in ordered if week % 2 == 1]
        if odd_even == "even":
            return [week for week in ordered if week % 2 == 0]
        return ordered

    @staticmethod
    def _expand_week_chunk(chunk: str) -> list[int]:
        values: list[int] = []
        for token in chunk.split("-"):
            values.extend(CalendarService._split_merged_week_token(token))
        return values

    @staticmethod
    def _split_merged_week_token(token: str) -> list[int]:
        digits = "".join(re.findall(r"\d", token))
        if not digits:
            return []
        value = int(digits)
        if value <= 40:
            return [value]
        candidates = CalendarService._split_week_digits(digits)
        if not candidates:
            return [value]
        candidates.sort(key=lambda items: (not CalendarService._is_non_decreasing(items), len(items), items))
        return candidates[0]

    @staticmethod
    def _split_week_digits(digits: str) -> list[list[int]]:
        results: list[list[int]] = []

        def dfs(index: int, path: list[int]) -> None:
            if index >= len(digits):
                if path:
                    results.append(path.copy())
                return
            for width in (1, 2):
                end = index + width
                if end > len(digits):
                    continue
                piece = digits[index:end]
                if piece.startswith("0"):
                    continue
                value = int(piece)
                if not 1 <= value <= 40:
                    continue
                path.append(value)
                dfs(end, path)
                path.pop()

        dfs(0, [])
        return results

    @staticmethod
    def _is_non_decreasing(values: list[int]) -> bool:
        return all(left <= right for left, right in zip(values, values[1:]))

    @staticmethod
    def detect_conflicts(courses: Iterable[Course]) -> list[tuple[Course, Course]]:
        ordered = sorted(courses, key=lambda item: (item.weekday, item.start_period))
        conflicts: list[tuple[Course, Course]] = []
        for index, course in enumerate(ordered):
            left_weeks = set(CalendarService.parse_weeks(course.weeks, course.odd_even))
            for peer in ordered[index + 1 :]:
                if peer.weekday != course.weekday:
                    continue
                if peer.start_period > course.end_period:
                    break
                overlap_period = not (
                    course.end_period < peer.start_period or peer.end_period < course.start_period
                )
                if not overlap_period:
                    continue
                right_weeks = set(CalendarService.parse_weeks(peer.weeks, peer.odd_even))
                if left_weeks & right_weeks:
                    conflicts.append((course, peer))
        return conflicts

    @staticmethod
    def course_occurrences(course: Course, settings: Settings) -> list[tuple[datetime, datetime]]:
        start_date = datetime.fromisoformat(settings.semester_start).date()
        periods = CalendarService.period_map(settings)
        start_clock = periods[course.start_period][0]
        end_clock = periods[course.end_period][1]
        week_numbers = CalendarService.parse_weeks(course.weeks, course.odd_even)
        items: list[tuple[datetime, datetime]] = []
        for week in week_numbers:
            day_date = start_date + timedelta(days=(week - 1) * 7 + (course.weekday - 1))
            start_dt = datetime.combine(day_date, datetime.strptime(start_clock, "%H:%M").time())
            end_dt = datetime.combine(day_date, datetime.strptime(end_clock, "%H:%M").time())
            items.append((start_dt, end_dt))
        return items

    @staticmethod
    def period_map(settings: Settings) -> dict[int, tuple[str, str]]:
        raw = json.loads(settings.period_config_json)
        normalized: dict[int, tuple[str, str]] = {}
        for period, times in raw.items():
            start, end = CalendarService._normalize_period_times(times)
            normalized[int(period)] = (start, end)
        return normalized

    @staticmethod
    def _normalize_period_times(times: object) -> tuple[str, str]:
        if isinstance(times, (list, tuple)):
            values = [str(value).strip() for value in times if str(value).strip()]
            if len(values) >= 2:
                return values[-2], values[-1]
        return "00:00", "00:00"

    @staticmethod
    def weekly_courses(courses: Iterable[Course], week: int) -> list[dict[str, object]]:
        data: list[dict[str, object]] = []
        for course in courses:
            weeks = CalendarService.parse_weeks(course.weeks, course.odd_even)
            if week in weeks:
                data.append(asdict(course))
        return data

    @staticmethod
    def courses_for_week(courses: Iterable[Course], week: int) -> list[Course]:
        return sorted(
            (
                course
                for course in courses
                if week in CalendarService.parse_weeks(course.weeks, course.odd_even)
            ),
            key=lambda item: (item.weekday, item.start_period, item.end_period, item.name),
        )
