from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from campussync_desktop.models import Course, Settings, Task
from campussync_desktop.services.llm_service import LLMService


@dataclass
class TaskDraftResult:
    task: Task
    source: str
    warnings: list[str] = field(default_factory=list)


class TaskAIService:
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

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.llm_service = llm_service

    def draft_task(
        self,
        text: str,
        courses: list[Course],
        settings: Settings,
        now: datetime | None = None,
    ) -> TaskDraftResult:
        normalized = text.strip()
        if not normalized:
            raise RuntimeError("请输入任务描述。")
        current = now or datetime.now()
        warnings: list[str] = []
        payload: dict[str, str] | None = None
        if settings.cloud_api_url.strip() and settings.cloud_api_key.strip():
            try:
                payload = self._draft_with_llm(normalized, courses, settings, current)
            except RuntimeError as error:
                warnings.append(str(error))
        else:
            warnings.append("未检测到云端 AI 配置，已自动使用本地规则生成草稿。")
        if payload is None:
            payload = self._draft_with_rules(normalized, courses, current)
            source = "rules"
        else:
            source = "llm"
        task = self._build_task(payload, normalized, courses, current)
        if source == "llm" and not task.title.strip():
            fallback_task = self._build_task(self._draft_with_rules(normalized, courses, current), normalized, courses, current)
            task.title = fallback_task.title
        return TaskDraftResult(task=task, source=source, warnings=warnings)

    def _draft_with_llm(
        self,
        text: str,
        courses: list[Course],
        settings: Settings,
        now: datetime,
    ) -> dict[str, str] | None:
        llm_service = self.llm_service or LLMService(settings=settings)
        course_names = [course.name for course in courses]
        course_context = "、".join(course_names) if course_names else "无已知课程"
        messages = [
            {
                "role": "system",
                "content": (
                    "你是桌面课表软件的任务录入助手。"
                    "请把用户的自然语言任务严格转换成 JSON，不要输出 Markdown。"
                    'JSON 格式为 {"title":"","course_name":"","category":"homework","deadline":"",'
                    '"remind_at":"","priority":"medium","note":"","status":"pending"}。'
                    "category 只能是 homework/exam/activity，priority 只能是 low/medium/high，"
                    "status 固定为 pending。deadline 与 remind_at 必须使用 ISO 8601 格式，"
                    "无法确定 remind_at 时可留空，无法确定 course_name 时留空。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"当前时间：{now.isoformat(timespec='seconds')}\n"
                    f"已有课程：{course_context}\n"
                    f"用户输入：{text}"
                ),
            },
        ]
        response = llm_service.complete(messages, temperature=0)
        candidate = self._extract_json_candidate(response)
        if not candidate:
            return None
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None
        return {key: str(value).strip() for key, value in parsed.items() if value is not None}

    def _draft_with_rules(self, text: str, courses: list[Course], now: datetime) -> dict[str, str]:
        deadline = self._extract_deadline(text, now)
        remind_at = self._build_remind_at(deadline, now)
        return {
            "title": self._infer_title(text, courses),
            "course_name": self._infer_course_name(text, courses),
            "category": self._infer_category(text),
            "deadline": deadline.isoformat(timespec="seconds"),
            "remind_at": remind_at.isoformat(timespec="seconds"),
            "priority": self._infer_priority(text, deadline, now),
            "note": text,
            "status": "pending",
        }

    def _build_task(
        self,
        payload: dict[str, str],
        original_text: str,
        courses: list[Course],
        now: datetime,
    ) -> Task:
        course_name = self._normalize_course_name(payload.get("course_name", ""), courses)
        fallback = self._draft_with_rules(original_text, courses, now)
        deadline = self._normalize_datetime(payload.get("deadline", ""), now) or datetime.fromisoformat(fallback["deadline"])
        remind_at = self._normalize_datetime(payload.get("remind_at", ""), now)
        if remind_at is None or remind_at >= deadline:
            remind_at = self._build_remind_at(deadline, now)
        return Task(
            id=None,
            title=(payload.get("title", "") or fallback["title"]).strip(),
            category=self._normalize_choice(payload.get("category", ""), {"homework", "exam", "activity"}, fallback["category"]),
            course_name=course_name,
            deadline=deadline.isoformat(timespec="seconds"),
            remind_at=remind_at.isoformat(timespec="seconds"),
            priority=self._normalize_choice(payload.get("priority", ""), {"low", "medium", "high"}, fallback["priority"]),
            note=(payload.get("note", "") or original_text).strip(),
            status="pending",
            created_at=now.isoformat(timespec="seconds"),
        )

    def _normalize_choice(self, value: str, allowed: set[str], fallback: str) -> str:
        normalized = value.strip().lower()
        return normalized if normalized in allowed else fallback

    def _normalize_course_name(self, value: str, courses: list[Course]) -> str:
        text = value.strip()
        if not text:
            return ""
        candidates = [course.name for course in courses]
        if text in candidates:
            return text
        for course_name in sorted(candidates, key=len, reverse=True):
            if text in course_name or course_name in text:
                return course_name
        return text

    def _normalize_datetime(self, raw: str, now: datetime) -> datetime | None:
        text = raw.strip()
        if not text:
            return None
        for parser in (self._parse_iso_datetime, self._parse_chinese_datetime):
            parsed = parser(text, now)
            if parsed is not None:
                return parsed
        return None

    def _parse_iso_datetime(self, text: str, now: datetime) -> datetime | None:
        candidate = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            return None
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone().replace(tzinfo=None)
        if parsed.year < 2000:
            return None
        if parsed.hour == 0 and parsed.minute == 0 and "T" not in text and " " not in text:
            return parsed.replace(hour=23, minute=59)
        return parsed

    def _parse_chinese_datetime(self, text: str, now: datetime) -> datetime | None:
        base_date = self._extract_base_date(text, now)
        if base_date is None:
            return None
        parsed_time, has_explicit_time = self._extract_time(text)
        if not has_explicit_time:
            parsed_time = time(23, 59)
        return datetime.combine(base_date, parsed_time)

    def _extract_base_date(self, text: str, now: datetime) -> date | None:
        explicit = re.search(r"(?:(?P<year>\d{4})[-/年])?(?P<month>\d{1,2})[-/月](?P<day>\d{1,2})日?", text)
        if explicit:
            year = int(explicit.group("year") or now.year)
            month = int(explicit.group("month"))
            day = int(explicit.group("day"))
            try:
                parsed = date(year, month, day)
            except ValueError:
                return None
            if not explicit.group("year") and parsed < now.date():
                parsed = date(year + 1, month, day)
            return parsed
        if "今天" in text:
            return now.date()
        if "明天" in text:
            return now.date() + timedelta(days=1)
        if "后天" in text:
            return now.date() + timedelta(days=2)
        relative_weekday = re.search(r"(下周|本周|这周)?(周[一二三四五六日天]|星期[一二三四五六日天])", text)
        if relative_weekday:
            prefix = relative_weekday.group(1) or ""
            weekday = self.WEEKDAY_MAP.get(relative_weekday.group(2), now.isoweekday())
            return self._resolve_weekday(now.date(), weekday, prefix)
        return None

    def _resolve_weekday(self, current: date, weekday: int, prefix: str) -> date:
        delta = weekday - current.isoweekday()
        if prefix == "下周":
            delta += 7 if delta <= 0 else 7
        elif prefix in {"本周", "这周"}:
            if delta < 0:
                delta += 7
        elif delta <= 0:
            delta += 7
        return current + timedelta(days=delta)

    def _extract_time(self, text: str) -> tuple[time, bool]:
        colon = re.search(r"(?P<hour>\d{1,2})[:：](?P<minute>\d{2})", text)
        if colon:
            return time(int(colon.group("hour")), int(colon.group("minute"))), True
        half = re.search(r"(?P<hour>\d{1,2})点半", text)
        if half:
            return self._apply_period_hint(int(half.group("hour")), 30, text), True
        dotted = re.search(r"(?P<hour>\d{1,2})点(?P<minute>\d{1,2})分?", text)
        if dotted:
            return self._apply_period_hint(int(dotted.group("hour")), int(dotted.group("minute")), text), True
        simple = re.search(r"(?P<hour>\d{1,2})点", text)
        if simple:
            return self._apply_period_hint(int(simple.group("hour")), 0, text), True
        return time(23, 59), False

    def _apply_period_hint(self, hour: int, minute: int, text: str) -> time:
        normalized_hour = hour
        if "下午" in text or "晚上" in text or "晚间" in text:
            if hour < 12:
                normalized_hour += 12
        elif "中午" in text and hour < 11:
            normalized_hour += 12
        return time(normalized_hour % 24, minute)

    def _extract_deadline(self, text: str, now: datetime) -> datetime:
        parsed = self._normalize_datetime(text, now)
        if parsed is not None:
            return parsed
        if "今晚" in text:
            return datetime.combine(now.date(), time(23, 0))
        return datetime.combine(now.date() + timedelta(days=1), time(23, 59))

    def _build_remind_at(self, deadline: datetime, now: datetime) -> datetime:
        candidate = deadline - timedelta(hours=2)
        if candidate <= now:
            candidate = max(now + timedelta(minutes=30), deadline - timedelta(minutes=30))
        if candidate >= deadline:
            candidate = deadline - timedelta(minutes=10)
        return candidate

    def _infer_title(self, text: str, courses: list[Course]) -> str:
        title = text.strip()
        title = re.sub(r"^(提醒我|帮我|记得|需要|请)\s*", "", title)
        title = re.sub(
            r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?|\d{1,2}月\d{1,2}日|今天|明天|后天|今晚|下周[一二三四五六日天]?|本周[一二三四五六日天]?|这周[一二三四五六日天]?|周[一二三四五六日天]|星期[一二三四五六日天])",
            "",
            title,
        )
        title = re.sub(r"(上午|下午|晚上|晚间|中午)?\d{1,2}[:：点]\d{0,2}(分|半)?(前|后|之前|以后)?", "", title)
        title = re.sub(r"(截止|提交|交|完成|参加|处理)", "", title)
        title = re.sub(r"\s+", " ", title).strip(" ，,。；;：:")
        if title:
            return title
        course_name = self._infer_course_name(text, courses)
        if course_name:
            return f"{course_name}任务"
        return text.strip()[:24]

    def _infer_course_name(self, text: str, courses: list[Course]) -> str:
        for course_name in sorted({course.name for course in courses}, key=len, reverse=True):
            if course_name and course_name in text:
                return course_name
        return ""

    def _infer_category(self, text: str) -> str:
        if re.search(r"(考试|测验|quiz|期中|期末)", text, re.IGNORECASE):
            return "exam"
        if re.search(r"(活动|比赛|讲座|会议|面试|值班)", text, re.IGNORECASE):
            return "activity"
        return "homework"

    def _infer_priority(self, text: str, deadline: datetime, now: datetime) -> str:
        if re.search(r"(马上|尽快|urgent|立刻|今天|今晚|明天|前交|前提交|截止前)", text, re.IGNORECASE):
            return "high"
        if deadline - now <= timedelta(days=2):
            return "high"
        if deadline - now <= timedelta(days=5):
            return "medium"
        return "low"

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
