from __future__ import annotations

from campussync_desktop.models import Task
from campussync_desktop.repositories.db import Database


class TaskRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list_all(self) -> list[Task]:
        rows = self.db.fetchall("SELECT * FROM tasks ORDER BY deadline ASC")
        return [Task(**dict(row)) for row in rows]

    def create(self, task: Task) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO tasks (
                title, category, course_name, deadline, remind_at, priority, note, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.title,
                task.category,
                task.course_name,
                task.deadline,
                task.remind_at,
                task.priority,
                task.note,
                task.status,
                task.created_at,
            ),
        )
        return int(cursor.lastrowid)

    def update(self, task: Task) -> None:
        if task.id is None:
            return
        self.db.execute(
            """
            UPDATE tasks SET
                title = ?, category = ?, course_name = ?, deadline = ?, remind_at = ?,
                priority = ?, note = ?, status = ?
            WHERE id = ?
            """,
            (
                task.title,
                task.category,
                task.course_name,
                task.deadline,
                task.remind_at,
                task.priority,
                task.note,
                task.status,
                task.id,
            ),
        )

    def delete(self, task_id: int) -> None:
        self.db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
