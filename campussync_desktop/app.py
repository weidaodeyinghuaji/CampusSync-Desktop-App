from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from campussync_desktop.constants import APP_NAME
from campussync_desktop.repositories.course_repository import CourseRepository
from campussync_desktop.repositories.db import Database
from campussync_desktop.repositories.settings_repository import SettingsRepository
from campussync_desktop.repositories.task_repository import TaskRepository
from campussync_desktop.ui.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    db = Database()
    course_repository = CourseRepository(db)
    task_repository = TaskRepository(db)
    settings_repository = SettingsRepository(db)
    window = MainWindow(course_repository, task_repository, settings_repository, db)
    window.show()
    app.exec()
