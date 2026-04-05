from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from campussync_desktop.models import Task
from campussync_desktop.services.ocr_service import OcrService
from campussync_desktop.services.parser_service import ParserService
from campussync_desktop.services.reminder_service import ReminderService


def test_parser_extract_course() -> None:
    parser = ParserService()
    text = "高数 周一 1-2 教一101 张老师 1-16周"
    result = parser.parse_courses(text, "2026-02-24")
    assert len(result) == 1
    assert result[0].name == "高数"
    assert result[0].weekday == 1


def test_parser_extract_course_from_json() -> None:
    parser = ParserService()
    text = """
    {
      "courses": [
        {
          "name": "大学英语",
          "weekday": "周三",
          "start_period": 3,
          "end_period": 4,
          "location": "外语楼203",
          "teacher": "李老师",
          "weeks": "1-16",
          "odd_even": "all"
        }
      ]
    }
    """
    result = parser.parse_courses(text, "2026-02-24")
    assert len(result) == 1
    assert result[0].name == "大学英语"
    assert result[0].weekday == 3
    assert result[0].start_period == 3
    assert result[0].end_period == 4


def test_parser_extract_course_from_pipe_text() -> None:
    parser = ParserService()
    text = "高数|周二|1-2|教一101|张老师|1-16|odd"
    result = parser.parse_courses(text, "2026-02-24")
    assert len(result) == 1
    assert result[0].weekday == 2
    assert result[0].odd_even == "odd"


def test_cloud_ocr_normalizes_json_payload() -> None:
    service = OcrService(engine="cloud_vision")
    parsed = {
        "choices": [
            {
                "message": {
                    "content": """{
                        "courses": [
                            {
                                "name": "高数",
                                "weekday": "周一",
                                "start_period": 1,
                                "end_period": 2,
                                "location": "教一101",
                                "teacher": "张老师",
                                "weeks": "1-16",
                                "odd_even": "all"
                            }
                        ]
                    }"""
                }
            }
        ]
    }
    text = service._extract_cloud_text(parsed, "")
    assert "高数 周一 1-2 教一101 张老师 1-16" in text


def test_local_ocr_preprocess_builds_variants(tmp_path: Path) -> None:
    image_path = tmp_path / "ocr.png"
    Image.new("RGB", (120, 40), color="white").save(image_path)
    service = OcrService(engine="local")
    variants = service.preprocess(image_path)
    assert len(variants) >= 1
    assert all(image.size[0] >= 240 for image in variants)


def test_local_ocr_text_score_prefers_meaningful_text() -> None:
    service = OcrService(engine="local")
    assert service._score_text("高数 周一 1-2\n教一101") > service._score_text(" \n ")


def test_reminder_due_tasks() -> None:
    now = datetime.now()
    tasks = [
        Task(None, "作业1", "homework", "高数", (now + timedelta(minutes=10)).isoformat()),
        Task(None, "作业2", "homework", "英语", (now + timedelta(days=1)).isoformat()),
    ]
    sent: list[str] = []
    service = ReminderService(lambda title, message: sent.append(f"{title}:{message}"))
    service.trigger_deadline_notifications(tasks, 30)
    assert len(sent) == 1
