from pathlib import Path

from campussync_desktop.models import Course, Task
from campussync_desktop.repositories.course_repository import CourseRepository
from campussync_desktop.repositories.db import Database
from campussync_desktop.repositories.task_repository import TaskRepository


def test_course_task_crud(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.db")
    course_repo = CourseRepository(db)
    task_repo = TaskRepository(db)
    course_id = course_repo.create(Course(None, "高数", 1, 1, 2, "A101", "张老师", "1-16"))
    task_id = task_repo.create(Task(None, "作业", "homework", "高数", "2026-03-01T23:59:00"))
    assert course_id > 0
    assert task_id > 0
    all_courses = course_repo.list_all()
    all_tasks = task_repo.list_all()
    assert len(all_courses) == 1
    assert len(all_tasks) == 1
    task = all_tasks[0]
    task.status = "completed"
    task_repo.update(task)
    assert task_repo.list_all()[0].status == "completed"
    task_repo.delete(task_id)
    course_repo.delete(course_id)
    assert task_repo.list_all() == []
    assert course_repo.list_all() == []
    db.close()
