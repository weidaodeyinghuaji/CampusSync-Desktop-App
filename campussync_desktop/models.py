from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


WeekType = Literal["all", "odd", "even"]
TaskCategory = Literal["homework", "exam", "activity"]
TaskPriority = Literal["low", "medium", "high"]
TaskStatus = Literal["pending", "completed", "expired"]


@dataclass
class Course:
    id: int | None
    name: str
    weekday: int
    start_period: int
    end_period: int
    location: str
    teacher: str
    weeks: str
    odd_even: WeekType = "all"
    semester_start: str = ""


@dataclass
class Task:
    id: int | None
    title: str
    category: TaskCategory
    course_name: str
    deadline: str
    remind_at: str = ""
    priority: TaskPriority = "medium"
    note: str = ""
    status: TaskStatus = "pending"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


@dataclass
class Settings:
    semester_start: str = "2026-02-24"
    semester_end: str = ""
    total_weeks: int = 20
    current_week: int = 1
    auto_calculate_week: bool = True
    ocr_engine: str = "local"
    ocr_language: str = "mixed"
    cloud_api_url: str = ""
    cloud_api_key: str = ""
    cloud_provider: str = "openai"
    cloud_model: str = ""
    remind_enabled: bool = True
    remind_minutes: int = 30
    remind_daily_schedule: bool = True
    remind_ddl: bool = True
    export_path: str = ""
    theme: str = "light"
    language: str = "zh"
    period_config_json: str = (
        '{"1":["08:00","08:45"],"2":["08:55","09:40"],"3":["10:00","10:45"],'
        '"4":["10:55","11:40"],"5":["14:00","14:45"],"6":["14:55","15:40"],'
        '"7":["16:00","16:45"],"8":["16:55","17:40"],"9":["19:00","19:45"],'
        '"10":["19:55","20:40"]}'
    )
