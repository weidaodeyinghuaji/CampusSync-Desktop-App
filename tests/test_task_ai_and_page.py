import os
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from campussync_desktop.models import Course, Settings, Task
from campussync_desktop.services.llm_service import LLMService
from campussync_desktop.services.task_ai_service import TaskAIService
from campussync_desktop.ui.pages.task_page import TaskPage


def test_task_ai_service_rule_based_parse() -> None:
    service = TaskAIService()
    courses = [Course(None, "高数", 3, 1, 2, "A101", "张老师", "1-16")]
    result = service.draft_task(
        "下周三下午3点前交高数作业",
        courses,
        Settings(),
        now=datetime(2026, 4, 5, 10, 0, 0),
    )
    assert result.source == "rules"
    assert result.task.title == "高数作业"
    assert result.task.course_name == "高数"
    assert result.task.category == "homework"
    assert result.task.priority == "high"
    assert result.task.deadline == "2026-04-08T15:00:00"


def test_task_ai_service_llm_parse() -> None:
    class FakeLLMService(LLMService):
        def complete(self, messages, temperature=0) -> str:
            return (
                '{"title":"离散数学实验","course_name":"离散数学","category":"homework",'
                '"deadline":"2026-04-09T21:00:00","remind_at":"2026-04-09T19:00:00",'
                '"priority":"medium","note":"实验报告","status":"pending"}'
            )

    settings = Settings(
        cloud_api_url="https://api.example.com/v1/chat/completions",
        cloud_api_key="token",
        cloud_model="gpt-4o-mini",
    )
    result = TaskAIService(FakeLLMService()).draft_task(
        "周四晚上9点前提交离散数学实验报告",
        [Course(None, "离散数学", 4, 5, 6, "B201", "李老师", "1-16")],
        settings,
        now=datetime(2026, 4, 5, 10, 0, 0),
    )
    assert result.source == "llm"
    assert result.task.title == "离散数学实验"
    assert result.task.course_name == "离散数学"
    assert result.task.deadline == "2026-04-09T21:00:00"
    assert result.task.remind_at == "2026-04-09T19:00:00"


def test_task_page_renders_card_list_and_filters() -> None:
    app = QApplication.instance() or QApplication([])
    tasks = [
        Task(1, "高数作业", "homework", "高数", "2026-04-10T23:59:00"),
        Task(2, "英语口语考试", "exam", "英语", "2026-04-08T09:00:00", status="completed"),
    ]
    page = TaskPage(
        lambda: tasks,
        lambda task: 3,
        lambda task: None,
        lambda task_id: None,
        lambda: [Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-16")],
        lambda: Settings(),
    )
    assert app is not None
    assert len(page.task_cards) == 2
    assert page.summary_label.text() == "当前展示 2 条任务"
    page.status_filter.setCurrentIndex(page.status_filter.findData("completed"))
    page.refresh()
    assert len(page.task_cards) == 1
    assert 2 in page.task_cards
    assert page.summary_label.text() == "当前展示 1 条任务"
