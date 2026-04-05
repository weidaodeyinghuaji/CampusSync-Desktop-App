from __future__ import annotations

import json
from datetime import datetime

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from campussync_desktop.models import Course, Settings
from campussync_desktop.services.calendar_service import CalendarService


class DesktopWidget(QWidget):
    def __init__(
        self,
        get_courses: callable[[], list[Course]],
        get_settings: callable[[], Settings]
    ) -> None:
        super().__init__()
        self.get_courses = get_courses
        self.get_settings = get_settings
        self.drag_position = QPoint()
        self._build_ui()
        self.refresh()
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(60 * 1000)  # Refresh every minute

    def _build_ui(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnBottomHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(280, 400)
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
        self.container = QFrame(self)
        self.container.setStyleSheet(
            """
            QFrame {
                background-color: rgba(0, 0, 0, 160);
                border-radius: 12px;
            }
            QLabel {
                color: white;
            }
            """
        )
        container_layout = QVBoxLayout(self.container)
        
        self.title_label = QLabel("今日课表")
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold; background: transparent;")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        container_layout.addWidget(self.title_label)
        
        self.course_list = QVBoxLayout()
        container_layout.addLayout(self.course_list)
        container_layout.addStretch()
        
        self.layout.addWidget(self.container)

    def refresh(self) -> None:
        # Clear course list
        while self.course_list.count():
            item = self.course_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        now = datetime.now()
        weekday = now.isoweekday()
        courses = self.get_courses()
        settings = self.get_settings()
        current_week = CalendarService.resolve_week(settings)
        self.title_label.setText(f"第{current_week}周·今日课表")
        
        today_courses = [
            course
            for course in courses
            if course.weekday == weekday and current_week in CalendarService.parse_weeks(course.weeks, course.odd_even)
        ]
        today_courses.sort(key=lambda c: c.start_period)
        
        if not today_courses:
            empty_label = QLabel("今天没有课哦~")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_label.setStyleSheet("color: #AAAAAA; font-size: 14px; margin-top: 20px; background: transparent;")
            self.course_list.addWidget(empty_label)
            return
            
        period_config = json.loads(settings.period_config_json)
        
        for course in today_courses:
            frame = QFrame()
            frame.setStyleSheet(
                """
                QFrame {
                    background-color: rgba(255, 255, 255, 30);
                    border-radius: 6px;
                    margin-bottom: 4px;
                }
                """
            )
            flayout = QVBoxLayout(frame)
            flayout.setContentsMargins(8, 8, 8, 8)
            
            name_label = QLabel(course.name)
            name_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #FFFFFF; background: transparent;")
            
            start_time = period_config.get(str(course.start_period), ["00:00"])[0]
            end_time = period_config.get(str(course.end_period), ["00:00", "00:00"])[1]
            time_label = QLabel(f"第{course.start_period}-{course.end_period}节 ({start_time}-{end_time})")
            time_label.setStyleSheet("font-size: 12px; color: #BBBBBB; background: transparent;")
            
            loc_label = QLabel(f"{course.location} | {course.teacher}")
            loc_label.setStyleSheet("font-size: 12px; color: #BBBBBB; background: transparent;")
            
            flayout.addWidget(name_label)
            flayout.addWidget(time_label)
            flayout.addWidget(loc_label)
            
            self.course_list.addWidget(frame)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()
