from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from campussync_desktop.models import Course, Settings, Task
from campussync_desktop.services.calendar_service import CalendarService


class HomePage(QWidget):
    def __init__(self, quick_actions: dict[str, Callable[[], None]]) -> None:
        super().__init__()
        self.quick_actions = quick_actions
        self.header = QLabel("")
        self.today_courses = QLabel("")
        self.upcoming_tasks = QLabel("")
        self.stats = QLabel("")
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(16)
        self.header.setStyleSheet("font-size: 28px; font-weight: 700;")
        root.addWidget(self.header)

        quick_grid = QGridLayout()
        quick_grid.setSpacing(12)
        actions = [
            ("导入课表图片", "import"),
            ("导出ICS文件", "export_ics"),
            ("新增DDL", "new_task"),
            ("查看本周日历", "view_week"),
        ]
        for idx, (text, key) in enumerate(actions):
            button = QPushButton(text)
            button.setProperty("primary", "true")
            button.setMinimumHeight(96)
            button.clicked.connect(self.quick_actions[key])
            quick_grid.addWidget(button, 0, idx)
        root.addLayout(quick_grid)

        cards = QHBoxLayout()
        cards.setSpacing(16)
        cards.addWidget(self._build_card("今日课程", self.today_courses))
        cards.addWidget(self._build_card("即将到期DDL", self.upcoming_tasks))
        root.addLayout(cards)
        stats_row = QHBoxLayout()
        stats_row.addWidget(self._build_card("本周统计", self.stats))
        root.addLayout(stats_row)
        root.addStretch()

    def _build_card(self, title: str, body: QLabel) -> QFrame:
        frame = QFrame()
        frame.setProperty("card", "true")
        layout = QVBoxLayout(frame)
        caption = QLabel(title)
        caption.setStyleSheet("font-size: 18px; font-weight: 700;")
        body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.setWordWrap(True)
        body.setMinimumHeight(180)
        layout.addWidget(caption)
        layout.addWidget(body)
        return frame

    def refresh(self, courses: list[Course], tasks: list[Task], settings: Settings) -> None:
        week = CalendarService.resolve_week(settings)
        now = datetime.now()
        self.header.setText(f"欢迎回来！{now.strftime('%Y-%m-%d')} 第 {week} 周")
        weekday = now.weekday() + 1
        today = []
        for course in courses:
            in_week = week in CalendarService.parse_weeks(course.weeks, course.odd_even)
            if course.weekday == weekday and in_week:
                today.append(f"{course.name} 第{course.start_period}-{course.end_period}节 {course.location}")
        self.today_courses.setText("\n".join(today) if today else "今天没有课程安排")
        future = []
        limit = now + timedelta(days=3)
        for task in tasks:
            if task.status == "completed":
                continue
            deadline = datetime.fromisoformat(task.deadline)
            if now <= deadline <= limit:
                days = max(0, (deadline - now).days)
                future.append(f"{task.title}（剩余{days}天）")
        self.upcoming_tasks.setText("\n".join(future) if future else "暂无即将到期任务")
        completed = len([task for task in tasks if task.status == "completed"])
        pending = len(tasks) - completed
        self.stats.setText(
            f"课程总数：{len(courses)}\n任务总数：{len(tasks)}\n已完成：{completed}\n未完成：{pending}"
        )
