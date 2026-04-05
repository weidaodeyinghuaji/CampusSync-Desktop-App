from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFrame,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from campussync_desktop.i18n import I18N
from campussync_desktop.constants import ICON_DIR
from campussync_desktop.models import Course, Settings, Task
from campussync_desktop.services.task_ai_service import TaskAIService


class TaskEditor(QDialog):
    def __init__(self, i18n: I18N, task: Task | None = None) -> None:
        super().__init__()
        self.i18n = i18n
        self.setWindowTitle("任务编辑")
        self.title = QLineEdit(task.title if task else "")
        self.title.setPlaceholderText("例如：高数作业、英语演讲准备")
        self.category = QComboBox()
        for key in ["homework", "exam", "activity"]:
            self.category.addItem(self.i18n.t(f"task_{key}"), key)
        if task:
            index = self.category.findData(task.category)
            if index >= 0: self.category.setCurrentIndex(index)
        self.course_name = QLineEdit(task.course_name if task else "")
        self.course_name.setPlaceholderText("可选，支持留空")
        self.deadline = QDateTimeEdit()
        self.deadline.setCalendarPopup(True)
        self.deadline.setDateTime(
            datetime.fromisoformat(task.deadline) if task else datetime.now().replace(hour=23, minute=59)
        )
        self.remind_at = QDateTimeEdit()
        self.remind_at.setCalendarPopup(True)
        self.remind_at.setDateTime(
            datetime.fromisoformat(task.remind_at) if task and task.remind_at else datetime.now()
        )
        self.priority = QComboBox()
        for key in ["low", "medium", "high"]:
            self.priority.addItem(self.i18n.t(f"task_{key}"), key)
        if task:
            index = self.priority.findData(task.priority)
            if index >= 0: self.priority.setCurrentIndex(index)
        self.note = QTextEdit(task.note if task else "")
        self.status = QComboBox()
        for key in ["pending", "completed", "expired"]:
            self.status.addItem(self.i18n.t(f"task_{key}"), key)
        if task:
            index = self.status.findData(task.status)
            if index >= 0: self.status.setCurrentIndex(index)
        form = QFormLayout(self)
        form.addRow("标题", self.title)
        form.addRow("类型", self.category)
        form.addRow("课程", self.course_name)
        form.addRow("截止时间", self.deadline)
        form.addRow("提醒时间", self.remind_at)
        form.addRow("优先级", self.priority)
        form.addRow("备注", self.note)
        form.addRow("状态", self.status)
        buttons = QHBoxLayout()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("保存")
        ok.setProperty("primary", "true")
        ok.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        form.addRow(buttons)

    def payload(self, task_id: int | None = None, created_at: str = "") -> Task:
        return Task(
            id=task_id,
            title=self.title.text().strip(),
            category=self.category.currentData() or "homework",
            course_name=self.course_name.text().strip(),
            deadline=self.deadline.dateTime().toPython().isoformat(timespec="seconds"),
            remind_at=self.remind_at.dateTime().toPython().isoformat(timespec="seconds"),
            priority=self.priority.currentData() or "medium",
            note=self.note.toPlainText(),
            status=self.status.currentData() or "pending",
            created_at=created_at or datetime.now().isoformat(timespec="seconds"),
        )


class TaskCard(QFrame):
    def __init__(
        self,
        i18n: I18N,
        on_edit: Callable[[int], None],
        on_complete: Callable[[int], None],
        on_delete: Callable[[int], None],
    ) -> None:
        super().__init__()
        self.i18n = i18n
        self.on_edit = on_edit
        self.on_complete = on_complete
        self.on_delete = on_delete
        self.task_id: int | None = None
        self.setProperty("card", "true")
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        top = QHBoxLayout()
        self.title_label = QLabel("")
        self.title_label.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setMinimumWidth(86)
        top.addWidget(self.title_label, 1)
        top.addWidget(self.status_label)
        root.addLayout(top)
        self.meta_label = QLabel("")
        self.meta_label.setWordWrap(True)
        self.meta_label.setStyleSheet("color: #6B7280;")
        root.addWidget(self.meta_label)
        self.note_label = QLabel("")
        self.note_label.setWordWrap(True)
        root.addWidget(self.note_label)
        actions = QHBoxLayout()
        self.edit_button = QPushButton("编辑")
        self.complete_button = QPushButton("完成")
        self.delete_button = QPushButton("删除")
        self.edit_button.clicked.connect(self._edit)
        self.complete_button.clicked.connect(self._complete)
        self.delete_button.clicked.connect(self._delete)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.complete_button)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        root.addLayout(actions)

    def bind(self, task: Task, i18n: I18N, now: datetime) -> None:
        self.task_id = task.id
        self.i18n = i18n
        self.title_label.setText(task.title or "未命名任务")
        self.status_label.setText(i18n.t(f"task_{task.status}"))
        self.status_label.setStyleSheet(self._status_style(task.status))
        deadline = datetime.fromisoformat(task.deadline)
        remaining = deadline - now
        if remaining.total_seconds() <= 0:
            remaining_text = "已到期"
        elif remaining.days >= 1:
            remaining_text = f"剩余 {remaining.days} 天"
        else:
            hours = max(1, int(remaining.total_seconds() // 3600))
            remaining_text = f"剩余 {hours} 小时"
        course_text = task.course_name or "未关联课程"
        self.meta_label.setText(
            " · ".join(
                [
                    i18n.t(f"task_{task.category}"),
                    course_text,
                    deadline.strftime("%Y-%m-%d %H:%M"),
                    i18n.t(f"task_{task.priority}"),
                    remaining_text,
                ]
            )
        )
        note = task.note.strip()
        self.note_label.setVisible(bool(note))
        self.note_label.setText(note if note else "")
        self.complete_button.setVisible(task.status != "completed")

    def _status_style(self, status: str) -> str:
        palette = {
            "pending": ("#1D4ED8", "#DBEAFE"),
            "completed": ("#047857", "#D1FAE5"),
            "expired": ("#B91C1C", "#FEE2E2"),
        }
        text_color, background = palette.get(status, ("#374151", "#E5E7EB"))
        return (
            f"color: {text_color}; background: {background}; border-radius: 999px; "
            "padding: 4px 10px; font-weight: 600;"
        )

    def _edit(self) -> None:
        if self.task_id is not None:
            self.on_edit(self.task_id)

    def _complete(self) -> None:
        if self.task_id is not None:
            self.on_complete(self.task_id)

    def _delete(self) -> None:
        if self.task_id is not None:
            self.on_delete(self.task_id)


class TaskPage(QWidget):
    def __init__(
        self,
        fetch_tasks: Callable[[], list[Task]],
        create_task: Callable[[Task], int | None],
        update_task: Callable[[Task], None],
        delete_task: Callable[[int], None],
        fetch_courses: Callable[[], list[Course]] | None = None,
        fetch_settings: Callable[[], Settings] | None = None,
    ) -> None:
        super().__init__()
        self.fetch_tasks = fetch_tasks
        self.create_task = create_task
        self.update_task = update_task
        self.delete_task = delete_task
        self.fetch_courses = fetch_courses
        self.fetch_settings = fetch_settings
        self.i18n = I18N("zh")
        self.ai_service = TaskAIService()
        self.search = QLineEdit()
        self.type_filter = QComboBox()
        self.status_filter = QComboBox()
        self.sort = QComboBox()
        self.summary_label = QLabel("")
        self.empty_label = QLabel("当前没有匹配任务")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet("color: #6B7280; font-size: 15px; padding: 24px;")
        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(12)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setWidget(self.cards_container)
        self.task_cards: dict[int, TaskCard] = {}
        self._build_ui()

    def _update_i18n(self) -> None:
        if self.fetch_settings:
            self.i18n.language = self.fetch_settings().language
            
        def update_combo(combo: QComboBox, items: list[str]) -> None:
            combo.blockSignals(True)
            current_data = combo.currentData() or items[0]
            combo.clear()
            for key in items:
                combo.addItem(self.i18n.t(f"task_{key}"), key)
            index = combo.findData(current_data)
            if index >= 0:
                combo.setCurrentIndex(index)
            combo.blockSignals(False)

        update_combo(self.type_filter, ["all", "homework", "exam", "activity"])
        update_combo(self.status_filter, ["all", "pending", "completed", "expired"])
        update_combo(self.sort, ["deadline", "created_at", "priority"])
        self.search.setPlaceholderText("搜索任务、课程或备注")

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(12)
        top = QHBoxLayout()
        self.search.textChanged.connect(self.refresh)
        self._update_i18n()
        self.type_filter.currentIndexChanged.connect(self.refresh)
        self.status_filter.currentIndexChanged.connect(self.refresh)
        self.sort.currentIndexChanged.connect(self.refresh)
        add = QPushButton("+ 新增DDL")
        add.setProperty("primary", "true")
        add.clicked.connect(self.add_task)
        smart_add = QPushButton("AI 智能录入")
        ai_icon_path = ICON_DIR / "ai.png"
        if ai_icon_path.exists():
            smart_add.setIcon(QIcon(str(ai_icon_path)))
        smart_add.clicked.connect(self.add_task_with_ai)
        top.addWidget(self.search, 2)
        top.addWidget(self.type_filter)
        top.addWidget(self.status_filter)
        top.addWidget(self.sort)
        top.addWidget(smart_add)
        top.addWidget(add)
        root.addLayout(top)
        root.addWidget(self.summary_label)
        root.addWidget(self.empty_label)
        root.addWidget(self.scroll_area, 1)
        self.refresh()

    def refresh(self) -> None:
        self._update_i18n()
        tasks = self._visible_tasks()
        self._sync_cards(tasks)
        self.summary_label.setText(f"当前展示 {len(tasks)} 条任务")
        has_tasks = bool(tasks)
        self.empty_label.setVisible(not has_tasks)
        self.scroll_area.setVisible(has_tasks)

    def _visible_tasks(self) -> list[Task]:
        tasks = self.fetch_tasks()
        query = self.search.text().strip().lower()
        if query:
            tasks = [
                task
                for task in tasks
                if query in task.title.lower()
                or query in task.course_name.lower()
                or query in task.note.lower()
            ]
        current_type = self.type_filter.currentData() or "all"
        if current_type != "all":
            tasks = [task for task in tasks if task.category == current_type]
        current_status = self.status_filter.currentData() or "all"
        if current_status != "all":
            tasks = [task for task in tasks if task.status == current_status]
        key = self.sort.currentData() or "deadline"
        if key == "priority":
            priority_rank = {"high": 0, "medium": 1, "low": 2}
            return sorted(tasks, key=lambda task: (priority_rank.get(task.priority, 9), task.deadline))
        return sorted(tasks, key=lambda task: getattr(task, key))

    def _sync_cards(self, tasks: list[Task]) -> None:
        visible_ids = {task.id for task in tasks if task.id is not None}
        for task_id in list(self.task_cards):
            if task_id not in visible_ids:
                widget = self.task_cards.pop(task_id)
                widget.setParent(None)
                widget.deleteLater()
        for task in tasks:
            if task.id is None:
                continue
            card = self.task_cards.get(task.id)
            if card is None:
                card = TaskCard(self.i18n, self.edit_task, self.complete_task, self.delete_task_by_id)
                self.task_cards[task.id] = card
            card.bind(task, self.i18n, datetime.now())
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        for task in tasks:
            if task.id is not None:
                self.cards_layout.addWidget(self.task_cards[task.id])
        self.cards_layout.addStretch()

    def add_task(self) -> None:
        dialog = TaskEditor(self.i18n)
        if dialog.exec():
            task = dialog.payload()
            if not task.title:
                QMessageBox.warning(self, "提示", "请至少填写任务标题")
                return
            self.create_task(task)
            self.refresh()

    def add_task_with_ai(self) -> None:
        text, accepted = QInputDialog.getMultiLineText(
            self,
            "AI 智能录入",
            "请输入任务描述，例如：下周三下午3点前交高数作业",
        )
        if not accepted or not text.strip():
            return
        settings = self.fetch_settings() if self.fetch_settings else Settings()
        courses = self.fetch_courses() if self.fetch_courses else []
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            result = self.ai_service.draft_task(text, courses, settings)
        except RuntimeError as error:
            QMessageBox.warning(self, "智能录入失败", str(error))
            return
        finally:
            QApplication.restoreOverrideCursor()
        message = "已生成任务草稿，请确认后保存。"
        if result.source == "rules":
            message = "已根据本地规则生成任务草稿，请确认后保存。"
        if result.warnings:
            message = f"{message}\n\n" + "\n".join(result.warnings)
        QMessageBox.information(self, "智能录入完成", message)
        dialog = TaskEditor(self.i18n, result.task)
        if dialog.exec():
            task = dialog.payload()
            if not task.title:
                QMessageBox.warning(self, "提示", "请至少填写任务标题")
                return
            self.create_task(task)
            self.refresh()

    def edit_task(self, task_id: int) -> None:
        task = next((item for item in self.fetch_tasks() if item.id == task_id), None)
        if task is None:
            return
        dialog = TaskEditor(self.i18n, task)
        if dialog.exec():
            payload = dialog.payload(task.id, task.created_at)
            self.update_task(payload)
            self.refresh()

    def delete_task_by_id(self, task_id: int) -> None:
        if (
            QMessageBox.question(self, "确认删除", "确定删除这条任务吗？")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.delete_task(task_id)
        self.refresh()

    def complete_task(self, task_id: int) -> None:
        task = next((item for item in self.fetch_tasks() if item.id == task_id), None)
        if task is None:
            return
        task.status = "completed"
        self.update_task(task)
        self.refresh()
