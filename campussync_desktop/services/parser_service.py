from __future__ import annotations

import json
import re
from typing import Any

from campussync_desktop.models import Course


class ParserService:
    COURSE_PATTERN = re.compile(
        r"(?P<name>[\u4e00-\u9fa5A-Za-z0-9]+)\s+周(?P<weekday>[一二三四五六日天])\s+"
        r"(?P<start>\d+)-(?P<end>\d+)\s+(?P<location>[\u4e00-\u9fa5A-Za-z0-9#-]+)\s+"
        r"(?P<teacher>[\u4e00-\u9fa5A-Za-z]+)\s+(?P<weeks>[\d,\-单双周全]+)"
    )
    FLEXIBLE_PATTERN = re.compile(
        r"(?P<name>[^|,，；;]+?)\s*[|,，；;]\s*"
        r"(?P<weekday>周?[一二三四五六日天]|星期[一二三四五六日天]|\d)\s*[|,，；;]\s*"
        r"(?P<period>\d+\s*[-~至]\s*\d+)\s*[|,，；;]\s*"
        r"(?P<location>[^|,，；;]*)\s*[|,，；;]\s*"
        r"(?P<teacher>[^|,，；;]*)\s*[|,，；;]\s*"
        r"(?P<weeks>[^|,，；;]+)"
        r"(?:\s*[|,，；;]\s*(?P<odd_even>all|odd|even|单双周|单周|双周|全部))?"
    )
    LABELED_PATTERN = re.compile(
        r"(?:课程名|课程)[:：]\s*(?P<name>.+?)\s+"
        r"(?:星期|周几)[:：]\s*(?P<weekday>周?[一二三四五六日天]|星期[一二三四五六日天]|\d)\s+"
        r"(?:节次|时间)[:：]\s*(?P<period>\d+\s*[-~至]\s*\d+)\s+"
        r"(?:地点)[:：]\s*(?P<location>.*?)\s+"
        r"(?:教师|老师)[:：]\s*(?P<teacher>.*?)\s+"
        r"(?:周次)[:：]\s*(?P<weeks>.+?)"
        r"(?:\s+(?:单双周)[:：]\s*(?P<odd_even>all|odd|even|单双周|单周|双周|全部))?$"
    )
    WEEKDAY_MAP = {
        "一": 1,
        "二": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "日": 7,
        "天": 7,
        "周一": 1,
        "周二": 2,
        "周三": 3,
        "周四": 4,
        "周五": 5,
        "周六": 6,
        "周日": 7,
        "周天": 7,
        "星期一": 1,
        "星期二": 2,
        "星期三": 3,
        "星期四": 4,
        "星期五": 5,
        "星期六": 6,
        "星期日": 7,
        "星期天": 7,
    }
    PERIOD_PATTERN = re.compile(r"(?P<start>\d+)\s*[-~至]\s*(?P<end>\d+)")

    def parse_courses(self, text: str, semester_start: str) -> list[Course]:
        normalized = text.strip()
        if not normalized:
            return []
        items = self._parse_json_courses(normalized, semester_start)
        if items:
            return items
        courses: list[Course] = []
        for line in normalized.splitlines():
            parsed = self._parse_line(line.strip(), semester_start)
            if parsed is not None:
                courses.append(parsed)
        return courses

    def _parse_json_courses(self, text: str, semester_start: str) -> list[Course]:
        candidate = self._extract_json_candidate(text)
        if not candidate:
            return []
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            return []
        if isinstance(payload, dict):
            raw_items = payload.get("courses") or payload.get("items") or payload.get("data") or []
        elif isinstance(payload, list):
            raw_items = payload
        else:
            raw_items = []
        courses: list[Course] = []
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            parsed = self._parse_json_course(entry, semester_start)
            if parsed is not None:
                courses.append(parsed)
        return courses

    def _extract_json_candidate(self, text: str) -> str:
        fenced = re.search(r"```(?:json)?\s*(?P<body>[\s\S]+?)```", text, re.IGNORECASE)
        if fenced:
            return fenced.group("body").strip()
        start_positions = [index for index in (text.find("{"), text.find("[")) if index >= 0]
        if not start_positions:
            return ""
        start = min(start_positions)
        stack: list[str] = []
        closing_map = {"{": "}", "[": "]"}
        for index in range(start, len(text)):
            char = text[index]
            if char in closing_map:
                stack.append(closing_map[char])
            elif stack and char == stack[-1]:
                stack.pop()
                if not stack:
                    return text[start : index + 1]
        return text[start:].strip()

    def _parse_json_course(self, data: dict[str, Any], semester_start: str) -> Course | None:
        name = str(
            data.get("name")
            or data.get("course_name")
            or data.get("课程名")
            or data.get("课程")
            or ""
        ).strip()
        weekday = self._normalize_weekday(
            data.get("weekday") or data.get("day") or data.get("星期") or data.get("周几")
        )
        start_period, end_period = self._normalize_periods(
            data.get("period")
            or data.get("节次")
            or data.get("time")
            or data.get("开始结束节次")
            or (
                f"{data.get('start_period')}-{data.get('end_period')}"
                if data.get("start_period") and data.get("end_period")
                else ""
            )
        )
        if not name or weekday is None or start_period is None or end_period is None:
            return None
        odd_even, weeks = self._normalize_weeks_and_odd_even(
            data.get("weeks") or data.get("周次") or "",
            data.get("odd_even") or data.get("单双周") or "",
        )
        # 如果周次被识别为空（或者只有 "周" 字等），赋予默认值 "1-16"
        weeks = weeks.strip().strip(")）")
        if not weeks or weeks == "周":
            weeks = "1-16"
        return Course(
            id=None,
            name=name,
            weekday=weekday,
            start_period=start_period,
            end_period=end_period,
            location=str(data.get("location") or data.get("地点") or "").strip(),
            teacher=str(data.get("teacher") or data.get("教师") or "").strip(),
            weeks=weeks,
            odd_even=odd_even,
            semester_start=semester_start,
        )

    def _parse_line(self, line: str, semester_start: str) -> Course | None:
        if not line:
            return None
        matched = self.COURSE_PATTERN.search(line)
        if matched:
            odd_even, weeks = self._normalize_weeks_and_odd_even(matched.group("weeks"), "")
            return Course(
                id=None,
                name=matched.group("name"),
                weekday=self.WEEKDAY_MAP[matched.group("weekday")],
                start_period=int(matched.group("start")),
                end_period=int(matched.group("end")),
                location=matched.group("location"),
                teacher=matched.group("teacher"),
                weeks=weeks,
                odd_even=odd_even,
                semester_start=semester_start,
            )
        flexible = self.FLEXIBLE_PATTERN.search(line)
        if flexible:
            return self._build_course_from_groups(
                flexible.groupdict(),
                semester_start,
                period_key="period",
            )
        labeled = self.LABELED_PATTERN.search(line)
        if labeled:
            return self._build_course_from_groups(
                labeled.groupdict(),
                semester_start,
                period_key="period",
            )
        return None

    def _build_course_from_groups(
        self,
        groups: dict[str, str | None],
        semester_start: str,
        period_key: str,
    ) -> Course | None:
        name = (groups.get("name") or "").strip()
        weekday = self._normalize_weekday(groups.get("weekday"))
        start_period, end_period = self._normalize_periods(groups.get(period_key))
        if not name or weekday is None or start_period is None or end_period is None:
            return None
        odd_even, weeks = self._normalize_weeks_and_odd_even(
            groups.get("weeks") or "",
            groups.get("odd_even") or "",
        )
        return Course(
            id=None,
            name=name,
            weekday=weekday,
            start_period=start_period,
            end_period=end_period,
            location=(groups.get("location") or "").strip(),
            teacher=(groups.get("teacher") or "").strip(),
            weeks=weeks,
            odd_even=odd_even,
            semester_start=semester_start,
        )

    def _normalize_weekday(self, value: Any) -> int | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        if text.isdigit():
            weekday = int(text)
            return weekday if 1 <= weekday <= 7 else None
        return self.WEEKDAY_MAP.get(text)

    def _normalize_periods(self, value: Any) -> tuple[int | None, int | None]:
        if value is None:
            return None, None
        text = str(value).strip()
        if not text:
            return None, None
        matched = self.PERIOD_PATTERN.search(text)
        if not matched:
            return None, None
        start_period = int(matched.group("start"))
        end_period = int(matched.group("end"))
        if start_period > end_period:
            return None, None
        return start_period, end_period

    def _normalize_weeks_and_odd_even(self, weeks_value: Any, odd_even_value: Any) -> tuple[str, str]:
        weeks = str(weeks_value or "").strip().replace(" ", "")
        odd_even = str(odd_even_value or "").strip().lower()
        if odd_even in {"单周", "odd"}:
            odd_even = "odd"
        elif odd_even in {"双周", "even"}:
            odd_even = "even"
        else:
            odd_even = "all"
        if "单" in weeks:
            odd_even = "odd"
            weeks = weeks.replace("单", "")
        if "双" in weeks:
            odd_even = "even"
            weeks = weeks.replace("双", "")
        weeks = weeks.replace("全周", "1-16").replace("周", "")
        weeks = weeks or "1-16"
        return odd_even, weeks

    @staticmethod
    def autocorrect(text: str) -> str:
        return (
            text.replace("周=", "周三")
            .replace("同", "周")
            .replace("O", "0")
            .replace("l-", "1-")
            .replace("I-", "1-")
        )
