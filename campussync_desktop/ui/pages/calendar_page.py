from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from campussync_desktop.models import Course, Settings, Task
from campussync_desktop.constants import ICON_DIR
from campussync_desktop.services.calendar_service import CalendarService
from campussync_desktop.services.import_export_service import ImportExportService


class CourseDialog(QDialog):
    WEEKDAY_CHOICES = [("周一", 1), ("周二", 2), ("周三", 3), ("周四", 4), ("周五", 5), ("周六", 6), ("周日", 7)]
    ODD_EVEN_CHOICES = [("全部周", "all"), ("单周", "odd"), ("双周", "even")]

    def __init__(self, course: Course, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.course = course
        self.setWindowTitle("编辑课程" if course.id is not None else "新增课程")
        self.name_input = QLineEdit(course.name)
        self.weekday_input = QComboBox()
        self.start_input = QSpinBox()
        self.end_input = QSpinBox()
        self.location_input = QLineEdit(course.location)
        self.teacher_input = QLineEdit(course.teacher)
        self.weeks_input = QLineEdit(course.weeks or "1-16")
        self.odd_even_input = QComboBox()
        self.semester_start_input = QLineEdit(course.semester_start)
        self._build_ui()
        self._load_course()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.start_input.setRange(1, 20)
        self.end_input.setRange(1, 20)
        for label, value in self.WEEKDAY_CHOICES:
            self.weekday_input.addItem(label, value)
        for label, value in self.ODD_EVEN_CHOICES:
            self.odd_even_input.addItem(label, value)
        form.addRow("课程名", self.name_input)
        form.addRow("星期", self.weekday_input)
        form.addRow("开始节次", self.start_input)
        form.addRow("结束节次", self.end_input)
        form.addRow("地点", self.location_input)
        form.addRow("教师", self.teacher_input)
        form.addRow("周次", self.weeks_input)
        form.addRow("单双周", self.odd_even_input)
        form.addRow("学期开始", self.semester_start_input)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _load_course(self) -> None:
        self.start_input.setValue(self.course.start_period)
        self.end_input.setValue(self.course.end_period)
        weekday_index = max(0, self.weekday_input.findData(self.course.weekday))
        self.weekday_input.setCurrentIndex(weekday_index)
        odd_even_index = max(0, self.odd_even_input.findData(self.course.odd_even))
        self.odd_even_input.setCurrentIndex(odd_even_index)

    def to_course(self) -> Course:
        name = self.name_input.text().strip()
        if not name:
            raise ValueError("课程名不能为空")
        start_period = self.start_input.value()
        end_period = self.end_input.value()
        if start_period > end_period:
            raise ValueError("开始节次不能大于结束节次")
        weeks = self.weeks_input.text().strip() or "1-16"
        return Course(
            id=self.course.id,
            name=name,
            weekday=int(self.weekday_input.currentData()),
            start_period=start_period,
            end_period=end_period,
            location=self.location_input.text().strip(),
            teacher=self.teacher_input.text().strip(),
            weeks=weeks,
            odd_even=str(self.odd_even_input.currentData()),
            semester_start=self.semester_start_input.text().strip(),
        )


class CalendarPage(QWidget):
    WEEKDAY_TEXT = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日"}

    def __init__(
        self,
        fetch_courses: Callable[[], list[Course]],
        fetch_tasks: Callable[[], list[Task]],
        fetch_settings: Callable[[], Settings],
        import_courses: Callable[[list[Course]], None],
        create_course: Callable[[Course], int],
        update_course: Callable[[Course], None],
        delete_course: Callable[[int], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.fetch_courses = fetch_courses
        self.fetch_tasks = fetch_tasks
        self.fetch_settings = fetch_settings
        self.import_courses = import_courses
        self.create_course = create_course
        self.update_course = update_course
        self.delete_course = delete_course
        self.on_status = on_status
        self.week_table = QTableWidget()
        self.week_courses_table = QTableWidget()
        self.week_selector = QSpinBox()
        self.week_hint = QLabel("")
        self.month_table = QTableWidget()
        self.list_table = QTableWidget()
        self.status = QLabel("")
        self.current_courses: list[Course] = []
        self._selected_week_initialized = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(12)
        toolbar = QHBoxLayout()
        add_course = QPushButton("新增课程")
        add_course.clicked.connect(self.add_course)
        edit_course = QPushButton("编辑课程")
        edit_course.clicked.connect(self.edit_selected_course)
        delete_course = QPushButton("删除课程")
        delete_course.clicked.connect(self.delete_selected_course)
        export_ics = QPushButton("导出ICS")
        export_ics.setProperty("primary", "true")
        export_ics.clicked.connect(self.export_ics)
        export_csv = QPushButton("导出CSV")
        export_csv.clicked.connect(self.export_csv)
        import_ics = QPushButton("导入iCal")
        import_ics.clicked.connect(self.import_ics)
        conflict = QPushButton("冲突检测")
        conflict_icon_path = ICON_DIR / "conflict.png"
        if conflict_icon_path.exists():
            conflict.setIcon(QIcon(str(conflict_icon_path)))
        conflict.clicked.connect(self.detect_conflict)
        toolbar.addWidget(add_course)
        toolbar.addWidget(edit_course)
        toolbar.addWidget(delete_course)
        toolbar.addWidget(export_ics)
        toolbar.addWidget(export_csv)
        toolbar.addWidget(import_ics)
        toolbar.addWidget(conflict)
        toolbar.addStretch()
        root.addLayout(toolbar)

        tabs = QTabWidget()
        tabs.addTab(self._build_week_view(), "周视图")
        tabs.addTab(self._build_month_view(), "月视图")
        tabs.addTab(self._build_list_view(), "列表视图")
        root.addWidget(tabs)

        bar = QFrame()
        bar.setObjectName("statusBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.addWidget(self.status)
        bar_layout.addStretch()
        root.addWidget(bar)
        self.refresh()

    def _build_week_view(self) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        filter_bar = QHBoxLayout()
        self.week_selector.setRange(1, 40)
        self.week_selector.valueChanged.connect(lambda _: self.refresh())
        jump_current = QPushButton("定位本周")
        jump_current.clicked.connect(self._jump_to_current_week)
        filter_bar.addWidget(QLabel("查看周次"))
        filter_bar.addWidget(self.week_selector)
        filter_bar.addWidget(jump_current)
        filter_bar.addStretch()
        layout.addLayout(filter_bar)
        self.week_hint.setWordWrap(True)
        layout.addWidget(self.week_hint)
        self.week_table.setColumnCount(8)
        self.week_table.setHorizontalHeaderLabels(
            ["节次", "周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        )
        layout.addWidget(self.week_table)
        self.week_courses_table.setColumnCount(5)
        self.week_courses_table.setHorizontalHeaderLabels(["课程", "星期", "节次", "地点", "教师"])
        self.week_courses_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.week_courses_table)
        return wrapper

    def _build_month_view(self) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        self.month_table.setColumnCount(7)
        self.month_table.setHorizontalHeaderLabels(["一", "二", "三", "四", "五", "六", "日"])
        layout.addWidget(self.month_table)
        return wrapper

    def _build_list_view(self) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        self.list_table.setColumnCount(6)
        self.list_table.setHorizontalHeaderLabels(["课程", "星期", "节次", "地点", "教师", "周次"])
        self.list_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.list_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.list_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.list_table.itemDoubleClicked.connect(lambda _: self.edit_selected_course())
        layout.addWidget(self.list_table)
        return wrapper

    def refresh(self) -> None:
        courses = self.fetch_courses()
        self.current_courses = courses
        tasks = self.fetch_tasks()
        settings = self.fetch_settings()
        max_week = max(1, getattr(settings, "total_weeks", 20))
        current_week = CalendarService.resolve_week(settings)
        self.week_selector.blockSignals(True)
        self.week_selector.setRange(1, max_week)
        if not self._selected_week_initialized:
            self.week_selector.setValue(current_week)
            self._selected_week_initialized = True
        else:
            self.week_selector.setValue(CalendarService.resolve_week(settings, self.week_selector.value()))
        self.week_selector.blockSignals(False)
        selected_week = self.week_selector.value()
        weekly_courses = CalendarService.courses_for_week(courses, selected_week)
        self.week_hint.setText(f"第 {selected_week} 周共有 {len(weekly_courses)} 门课程，当前自然周为第 {current_week} 周。")
        period_map = CalendarService.period_map(settings)
        self.week_table.setRowCount(len(period_map))
        for idx, period in enumerate(sorted(period_map)):
            start, _ = period_map[period]
            self.week_table.setItem(idx, 0, QTableWidgetItem(f"第{period}节\n{start}"))
            for day in range(1, 8):
                item = [
                    f"{course.name}\n{course.location}".strip()
                    for course in weekly_courses
                    if course.weekday == day and course.start_period <= period <= course.end_period
                ]
                self.week_table.setItem(idx, day, QTableWidgetItem("\n".join(item)))
        self.week_courses_table.setRowCount(0)
        for course in weekly_courses:
            row = self.week_courses_table.rowCount()
            self.week_courses_table.insertRow(row)
            self.week_courses_table.setItem(row, 0, QTableWidgetItem(course.name))
            self.week_courses_table.setItem(row, 1, QTableWidgetItem(self.WEEKDAY_TEXT.get(course.weekday, str(course.weekday))))
            self.week_courses_table.setItem(row, 2, QTableWidgetItem(f"{course.start_period}-{course.end_period}"))
            self.week_courses_table.setItem(row, 3, QTableWidgetItem(course.location))
            self.week_courses_table.setItem(row, 4, QTableWidgetItem(course.teacher))
        self.list_table.setRowCount(0)
        for course in courses:
            row = self.list_table.rowCount()
            self.list_table.insertRow(row)
            name_item = QTableWidgetItem(course.name)
            if course.id is not None:
                name_item.setData(0, course.id)
            self.list_table.setItem(row, 0, name_item)
            self.list_table.setItem(row, 1, QTableWidgetItem(self.WEEKDAY_TEXT.get(course.weekday, str(course.weekday))))
            self.list_table.setItem(row, 2, QTableWidgetItem(f"{course.start_period}-{course.end_period}"))
            self.list_table.setItem(row, 3, QTableWidgetItem(course.location))
            self.list_table.setItem(row, 4, QTableWidgetItem(course.teacher))
            weeks_text = f"{course.weeks}（{'全部周' if course.odd_even == 'all' else '单周' if course.odd_even == 'odd' else '双周'}）"
            self.list_table.setItem(row, 5, QTableWidgetItem(weeks_text))
        self.month_table.setRowCount(6)
        today = datetime.now()
        pending_tasks = len([task for task in tasks if task.status != "completed"])
        self.status.setText(
            f"学期开始：{settings.semester_start} | 当前自然周：第{current_week}周 | 查看周次：第{selected_week}周 | 课程总数：{len(courses)} | 未完成DDL：{pending_tasks} | 更新：{today:%H:%M:%S}"
        )

    def _jump_to_current_week(self) -> None:
        settings = self.fetch_settings()
        self.week_selector.setValue(CalendarService.resolve_week(settings))

    def add_course(self) -> None:
        settings = self.fetch_settings()
        course = Course(None, "", 1, 1, 2, "", "", "1-16", "all", settings.semester_start)
        dialog = CourseDialog(course, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            new_course = dialog.to_course()
        except ValueError as error:
            QMessageBox.warning(self, "提示", str(error))
            return
        self.create_course(new_course)
        self.on_status(f"课程已新增：{new_course.name}")
        self.refresh()

    def edit_selected_course(self) -> None:
        course = self._selected_course()
        if course is None:
            QMessageBox.information(self, "提示", "请先在列表视图中选择一门课程")
            return
        dialog = CourseDialog(course, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            updated = dialog.to_course()
        except ValueError as error:
            QMessageBox.warning(self, "提示", str(error))
            return
        self.update_course(updated)
        self.on_status(f"课程已更新：{updated.name}")
        self.refresh()

    def delete_selected_course(self) -> None:
        course = self._selected_course()
        if course is None or course.id is None:
            QMessageBox.information(self, "提示", "请先在列表视图中选择一门课程")
            return
        reply = QMessageBox.question(self, "删除课程", f"确认删除课程《{course.name}》吗？")
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.delete_course(course.id)
        self.on_status(f"课程已删除：{course.name}")
        self.refresh()

    def _selected_course(self) -> Course | None:
        row = self.list_table.currentRow()
        if row < 0 or row >= len(self.current_courses):
            return None
        return self.current_courses[row]

    def export_ics(self) -> None:
        default_name = "campussync_schedule.ics"
        default_path = str(Path(self.fetch_settings().export_path) / default_name) if self.fetch_settings().export_path else ""
        path, _ = QFileDialog.getSaveFileName(self, "导出ICS", default_path, "ICS (*.ics)")
        if not path:
            return
        ImportExportService.export_courses_ical(self.fetch_courses(), self.fetch_settings(), Path(path))
        QMessageBox.information(self, "提示", "导出成功")

    def export_csv(self) -> None:
        default_name = "campussync_schedule.csv"
        default_path = str(Path(self.fetch_settings().export_path) / default_name) if self.fetch_settings().export_path else ""
        path, _ = QFileDialog.getSaveFileName(self, "导出CSV", default_path, "CSV (*.csv)")
        if not path:
            return
        ImportExportService.export_courses_csv(self.fetch_courses(), Path(path))
        QMessageBox.information(self, "提示", "导出成功")

    def import_ics(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入iCal", "", "ICS (*.ics)")
        if not path:
            return
        imported = ImportExportService.import_courses_ical(Path(path))
        if not imported:
            QMessageBox.warning(self, "提示", "未读取到可导入课程")
            return
        self.import_courses(imported)
        payload = "\n".join(course.name for course in imported[:5])
        QMessageBox.information(self, "提示", f"已导入 {len(imported)} 条课程\n{payload}")
        self.on_status(f"iCal 导入完成：{len(imported)} 条")
        self.refresh()

    def detect_conflict(self) -> None:
        conflicts = CalendarService.detect_conflicts(self.fetch_courses())
        if not conflicts:
            QMessageBox.information(self, "冲突检测", "未发现冲突")
            return
        lines = []
        for left, right in conflicts:
            lines.append(f"{left.name} 与 {right.name} 冲突（周{left.weekday} 第{left.start_period}-{left.end_period}节）")
        QMessageBox.warning(self, "冲突检测", "\n".join(lines[:10]))
