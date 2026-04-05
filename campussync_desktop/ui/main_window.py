from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QKeySequence, QShortcut, QCloseEvent, QIcon, QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QSystemTrayIcon,
    QMenu,
    QStyle,
)

from campussync_desktop.constants import APP_NAME, ICON_DIR
from campussync_desktop.i18n import I18N
from campussync_desktop.models import Course, Settings, Task
from campussync_desktop.repositories.course_repository import CourseRepository
from campussync_desktop.repositories.db import Database
from campussync_desktop.repositories.settings_repository import SettingsRepository
from campussync_desktop.repositories.task_repository import TaskRepository
from campussync_desktop.services.reminder_service import ReminderService
from campussync_desktop.ui.pages.calendar_page import CalendarPage
from campussync_desktop.ui.pages.home_page import HomePage
from campussync_desktop.ui.pages.import_page import ImportPage
from campussync_desktop.ui.pages.settings_page import SettingsPage
from campussync_desktop.ui.pages.task_page import TaskPage
from campussync_desktop.ui.desktop_widget import DesktopWidget
from campussync_desktop.ui.styles import build_stylesheet


class MainWindow(QMainWindow):
    def __init__(
        self,
        course_repository: CourseRepository,
        task_repository: TaskRepository,
        settings_repository: SettingsRepository,
        db: Database,
    ) -> None:
        super().__init__()
        self.course_repository = course_repository
        self.task_repository = task_repository
        self.settings_repository = settings_repository
        self.db = db
        self.settings = self.settings_repository.get()
        self.i18n = I18N(self.settings.language)
        self.status_label = QLabel("")
        self.time_label = QLabel("")
        self.stack = QStackedWidget()
        self.reminder_service = ReminderService(self._notify)
        self.notified_task_keys: set[str] = set()
        self.desktop_widget: DesktopWidget | None = None
        self._build_ui()
        self._init_shortcuts()
        self._init_tray()
        self._start_timers()
        self.apply_theme(self.settings.theme)
        self.refresh_all()

    def _build_ui(self) -> None:
        self.setWindowTitle(APP_NAME)
        app_icon_path = ICON_DIR / "app_icon.png"
        if app_icon_path.exists():
            self.setWindowIcon(QIcon(str(app_icon_path)))
        self.resize(1600, 960)
        self.setMinimumSize(800, 600)
        root = QWidget()
        root.setObjectName("root")
        frame = QVBoxLayout(root)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        title = QLabel(APP_NAME)
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        header_layout.addWidget(title)
        header_layout.addStretch()
        help_button = QPushButton("帮助")
        help_button.setMenu(self._build_help_menu())
        about_button = QPushButton("关于")
        about_button.clicked.connect(self._show_about)
        header_layout.addWidget(help_button)
        header_layout.addWidget(about_button)
        frame.addWidget(header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        sidebar = self._build_sidebar()
        body.addWidget(sidebar)
        body.addWidget(self.stack, 1)
        body_wrap = QWidget()
        body_wrap.setLayout(body)
        frame.addWidget(body_wrap, 1)

        status = QFrame()
        status.setObjectName("statusBar")
        status_layout = QHBoxLayout(status)
        status_layout.addWidget(self.status_label)
        status_layout.addStretch()
        status_layout.addWidget(self.time_label)
        frame.addWidget(status)
        self.setCentralWidget(root)
        self._init_pages()

    def _build_help_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.addAction("用户手册", lambda: self._open_doc(self._doc_candidates("docs", "用户手册.md")))
        menu.addAction("开发者文档", lambda: self._open_doc(self._doc_candidates("docs", "开发者文档.md")))
        menu.addAction("README", lambda: self._open_doc(self._doc_candidates("README.md")))
        menu.addAction(
            "项目交接文档",
            lambda: self._open_doc(
                self._doc_candidates("..", "文档", "项目交接与下次协作说明_2026-04-05.md")
            ),
        )
        return menu

    def _doc_candidates(self, *parts: str) -> list[Path]:
        app_root = self._app_root()
        base_candidates = [app_root, app_root.parent]
        candidates: list[Path] = []
        for base in base_candidates:
            candidates.append((base / Path(*parts)).resolve())
        return candidates

    def _app_root(self) -> Path:
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent.parent
        return Path(__file__).resolve().parents[2]

    def _open_doc(self, candidates: list[Path]) -> None:
        for candidate in candidates:
            if candidate.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(candidate)))
                self._set_status(f"已打开文档：{candidate.name}")
                return
        QMessageBox.warning(self, "文档未找到", "未找到对应文档，请确认文档文件仍在项目目录中。")

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            "关于",
            "CampusSync 校园日程大师\n支持课表导入、按周查看课程、DDL 管理与导出。",
        )

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 24, 12, 12)
        brand = QLabel("CampusSync\n校园日程大师")
        brand.setStyleSheet("color: #FFFFFF; font-size: 24px; font-weight: 700;")
        layout.addWidget(brand)
        layout.addSpacing(12)
        nav_group = QButtonGroup(self)
        nav_group.setExclusive(True)
        pages = [
            (self.i18n.t("home"), 0, "home.png"),
            (self.i18n.t("import"), 1, "ocr.png"),
            (self.i18n.t("calendar"), 2, "calendar.png"),
            (self.i18n.t("ddl"), 3, "ai.png"),
            (self.i18n.t("settings"), 4, ""),
        ]
        for text, index, icon_name in pages:
            button = QPushButton(text)
            if icon_name:
                icon_path = ICON_DIR / icon_name
                if icon_path.exists():
                    button.setIcon(QIcon(str(icon_path)))
            button.setCheckable(True)
            button.setProperty("nav", "true")
            button.clicked.connect(lambda _, idx=index: self.switch_page(idx))
            nav_group.addButton(button)
            layout.addWidget(button)
            if index == 0:
                button.setChecked(True)
        layout.addStretch()
        copyright_label = QLabel("© 2026 CampusSync")
        copyright_label.setStyleSheet("color: #BFDBFE; font-size: 12px;")
        layout.addWidget(copyright_label)
        return sidebar

    def _init_pages(self) -> None:
        self.home_page = HomePage(
            {
                "import": lambda: self.switch_page(1),
                "export_ics": lambda: self.switch_page(2),
                "new_task": lambda: self.switch_page(3),
                "view_week": lambda: self.switch_page(2),
            }
        )
        self.import_page = ImportPage(self._import_courses, self._set_status, self.settings_repository.get)
        self.calendar_page = CalendarPage(
            self.course_repository.list_all,
            self.task_repository.list_all,
            self.settings_repository.get,
            self._import_courses,
            lambda course: self.course_repository.create(course),
            self.course_repository.update,
            self.course_repository.delete,
            self._set_status,
        )
        self.task_page = TaskPage(
            self.task_repository.list_all,
            lambda task: self.task_repository.create(task),
            self.task_repository.update,
            self.task_repository.delete,
            self.course_repository.list_all,
            self.settings_repository.get,
        )
        self.settings_page = SettingsPage(
            self.settings_repository.get,
            self._save_settings,
            self.apply_theme,
            self.change_language,
        )
        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self.import_page)
        self.stack.addWidget(self.calendar_page)
        self.stack.addWidget(self.task_page)
        self.stack.addWidget(self.settings_page)

    def _init_shortcuts(self) -> None:
        for key, index in [("Ctrl+1", 0), ("Ctrl+2", 1), ("Ctrl+3", 2), ("Ctrl+4", 3), ("Ctrl+5", 4)]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda idx=index: self.switch_page(idx))
        refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        refresh_shortcut.activated.connect(self.refresh_all)

    def _init_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(self)
        app_icon_path = ICON_DIR / "app_icon.png"
        if app_icon_path.exists():
            icon = QIcon(str(app_icon_path))
        else:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray_icon.setIcon(icon)
        self.tray_icon.setToolTip(APP_NAME)
        
        tray_menu = QMenu()
        
        show_action = tray_menu.addAction("显示主界面")
        show_action.triggered.connect(self.show_normal_and_activate)
        
        show_widget_action = tray_menu.addAction("显示桌面微件")
        show_widget_action.triggered.connect(self.toggle_desktop_widget)
        
        quit_action = tray_menu.addAction("退出程序")
        quit_action.triggered.connect(self.quit_app)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_normal_and_activate()

    def show_normal_and_activate(self) -> None:
        self.show()
        self.activateWindow()

    def toggle_desktop_widget(self) -> None:
        if self.desktop_widget is None:
            self.desktop_widget = DesktopWidget(
                self.course_repository.list_all,
                self.settings_repository.get
            )
        if self.desktop_widget.isVisible():
            self.desktop_widget.hide()
        else:
            self.desktop_widget.show()

    def quit_app(self) -> None:
        import sys
        from PySide6.QtWidgets import QApplication
        if self.desktop_widget is not None:
            self.desktop_widget.close()
        self.tray_icon.hide()
        QApplication.instance().quit()
        sys.exit(0)

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()
        self.tray_icon.showMessage(
            APP_NAME,
            "程序已最小化到系统托盘，继续在后台运行以提供提醒服务。",
            QSystemTrayIcon.MessageIcon.Information,
            2000
        )

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.refresh_all()

    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def _import_courses(self, courses: list[Course]) -> None:
        settings = self.settings_repository.get()
        for course in courses:
            if not course.semester_start:
                course.semester_start = settings.semester_start
            self.course_repository.create(course)
        self.refresh_all()

    def _save_settings(self, settings: Settings) -> None:
        self.settings_repository.save(settings)
        self.settings = settings
        self.refresh_all()

    def apply_theme(self, theme: str) -> None:
        self.setStyleSheet(build_stylesheet(theme))

    def change_language(self, language: str) -> None:
        self.i18n.language = language

    def _start_timers(self) -> None:
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick_clock)
        self.clock.start(1000)
        self.reminder_timer = QTimer(self)
        self.reminder_timer.timeout.connect(self._run_reminders)
        self.reminder_timer.start(60 * 1000)

    def _tick_clock(self) -> None:
        self.time_label.setText(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def _run_reminders(self) -> None:
        settings = self.settings_repository.get()
        if not settings.remind_enabled or not settings.remind_ddl:
            return
        due_tasks = self.reminder_service.due_tasks(self.task_repository.list_all(), settings.remind_minutes)
        for task in due_tasks:
            task_key = f"{task.id}-{task.deadline}"
            if task_key in self.notified_task_keys:
                continue
            self.notified_task_keys.add(task_key)
            self._notify("DDL提醒", f"{task.title} 即将截止：{task.deadline}")

    def _notify(self, title: str, message: str) -> None:
        QMessageBox.information(self, title, message)

    def refresh_all(self) -> None:
        self.settings = self.settings_repository.get()
        self.home_page.refresh(
            self.course_repository.list_all(),
            self.task_repository.list_all(),
            self.settings,
        )
        self.calendar_page.refresh()
        self.task_page.refresh()
        self.settings_page.load()
        if self.desktop_widget is not None and self.desktop_widget.isVisible():
            self.desktop_widget.refresh()
        self._set_status("数据状态：已保存")
