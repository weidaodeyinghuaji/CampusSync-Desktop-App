from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from campussync_desktop.models import Task


class ReminderService:
    def __init__(self, notify: Callable[[str, str], None]) -> None:
        self.notify = notify

    def due_tasks(self, tasks: list[Task], minutes: int) -> list[Task]:
        now = datetime.now()
        upper = now + timedelta(minutes=minutes)
        matched: list[Task] = []
        for task in tasks:
            if task.status == "completed":
                continue
            deadline = datetime.fromisoformat(task.deadline)
            if now <= deadline <= upper:
                matched.append(task)
        return matched

    def trigger_deadline_notifications(self, tasks: list[Task], minutes: int) -> None:
        for task in self.due_tasks(tasks, minutes):
            self.notify("DDL提醒", f"{task.title} 即将截止：{task.deadline}")
