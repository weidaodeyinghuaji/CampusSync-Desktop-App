from __future__ import annotations

from pathlib import Path
import re
from typing import Callable

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QProgressBar,
)

from campussync_desktop.models import Course, Settings
from campussync_desktop.constants import ICON_DIR
from campussync_desktop.services.ocr_service import OcrService
from campussync_desktop.services.parser_service import ParserService

class OcrWorker(QThread):
    progress = Signal(int)
    finished = Signal(str)
    error = Signal(str)

    def __init__(self, ocr_service: OcrService, image_path: Path) -> None:
        super().__init__()
        self.ocr_service = ocr_service
        self.image_path = image_path

    def run(self) -> None:
        try:
            text = self.ocr_service.recognize_text(
                self.image_path, 
                progress_callback=self.progress.emit
            )
            self.finished.emit(text)
        except Exception as e:
            self.error.emit(str(e))


class ImportPage(QWidget):
    def __init__(
        self,
        on_confirm_import: Callable[[list[Course]], None],
        on_status: Callable[[str], None],
        fetch_settings: Callable[[], Settings],
    ) -> None:
        super().__init__()
        self.on_confirm_import = on_confirm_import
        self.on_status = on_status
        self.fetch_settings = fetch_settings
        self.image_path: Path | None = None
        self.preview = QLabel("点击上传课表图片")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(240)
        self.preview.setMaximumHeight(360)
        self.preview.setStyleSheet("border: 1px dashed #9CA3AF; border-radius: 8px;")
        self.preview.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview.mousePressEvent = self._on_preview_clicked
        
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["课程名", "星期", "开始节次", "结束节次", "地点", "教师", "周次", "单双周"]
        )
        # 让表格列自适应内容并撑满宽度，防止出现水平滚动条
        from PySide6.QtWidgets import QHeaderView
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        for i in range(8):
            if i in [0, 4, 5, 6]: # 课程名、地点、教师、周次 可以稍微拉伸
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
            else:
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.parser = ParserService()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(16)

        left = QFrame()
        left.setProperty("card", "true")
        left_layout = QVBoxLayout(left)
        upload = QPushButton("上传图片")
        upload.clicked.connect(self.upload_image)
        self.recognize_btn = QPushButton("开始识别")
        ocr_icon_path = ICON_DIR / "ocr.png"
        if ocr_icon_path.exists():
            self.recognize_btn.setIcon(QIcon(str(ocr_icon_path)))
        self.recognize_btn.clicked.connect(self.start_recognition)
        self.recognize_btn.setProperty("primary", "true")
        
        self.delete_img_btn = QPushButton("删除图片")
        self.delete_img_btn.clicked.connect(self.delete_image)
        self.delete_img_btn.setVisible(False)
        
        left_layout.addWidget(upload)
        left_layout.addWidget(self.delete_img_btn)
        left_layout.addWidget(self.recognize_btn)
        left_layout.addWidget(self.progress_bar)
        left_layout.addWidget(self.preview)
        left_layout.addStretch()
        
        root.addWidget(left, 3)

        right = QFrame()
        right.setProperty("card", "true")
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(self.table)
        buttons = QHBoxLayout()
        add_row = QPushButton("新增一行")
        add_row.clicked.connect(self.add_row)
        remove_row = QPushButton("删除所选")
        remove_row.clicked.connect(self.remove_selected_row)
        duplicate_row = QPushButton("复制所选")
        duplicate_row.clicked.connect(self.duplicate_selected_row)
        auto_fix = QPushButton("自动校正")
        auto_fix.clicked.connect(self.auto_correct)
        parse_text = QPushButton("粘贴文本解析")
        parse_text.clicked.connect(self.parse_pasted_text)
        confirm = QPushButton("确认导入")
        confirm.setProperty("primary", "true")
        confirm.clicked.connect(self.confirm_import)
        buttons.addWidget(add_row)
        buttons.addWidget(remove_row)
        buttons.addWidget(duplicate_row)
        buttons.addWidget(auto_fix)
        buttons.addWidget(parse_text)
        buttons.addStretch()
        buttons.addWidget(confirm)
        right_layout.addLayout(buttons)
        root.addWidget(right, 7)

        # Restore last image if exists
        self._load_last_image()

    def _on_preview_clicked(self, event) -> None:
        self.upload_image()

    def _load_last_image(self) -> None:
        from campussync_desktop.constants import DATA_DIR
        last_image_path = DATA_DIR / "last_imported_schedule.png"
        if last_image_path.exists():
            self.image_path = last_image_path
            self._show_image(str(last_image_path))

    def _save_last_image(self, file_path: str) -> None:
        import shutil
        from campussync_desktop.constants import DATA_DIR
        last_image_path = DATA_DIR / "last_imported_schedule.png"
        try:
            shutil.copy(file_path, last_image_path)
            self.image_path = last_image_path
        except Exception:
            pass

    def delete_image(self) -> None:
        from campussync_desktop.constants import DATA_DIR
        last_image_path = DATA_DIR / "last_imported_schedule.png"
        if last_image_path.exists():
            last_image_path.unlink()
        self.image_path = None
        self.preview.clear()
        self.preview.setText("点击上传课表图片")
        self.delete_img_btn.setVisible(False)

    def upload_image(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "选择课表",
            "",
            "Image or PDF (*.png *.jpg *.jpeg *.bmp *.pdf)",
        )
        if not file_name:
            return
        self._show_image(file_name)
        self._save_last_image(file_name)

    def _show_image(self, file_name: str) -> None:
        pixmap = QPixmap(file_name)
        self.preview.setPixmap(
            pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.preview.setStyleSheet("border: 1px solid #E5E7EB; border-radius: 8px;")
        self.preview.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_img_btn.setVisible(True)

    def start_recognition(self) -> None:
        if self.image_path is None:
            QMessageBox.warning(self, "提示", "请先上传课表图片")
            return
        if not self.image_path.exists():
            QMessageBox.warning(self, "提示", f"图片不存在：{self.image_path}")
            return
            
        self.on_status("OCR 状态：识别中")
        self.recognize_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        
        settings = self.fetch_settings()
        ocr = OcrService(
            settings.ocr_engine,
            settings.ocr_language,
            settings.cloud_api_url,
            settings.cloud_api_key,
            settings.cloud_provider,
            settings.cloud_model,
        )
        
        self.worker = OcrWorker(ocr, self.image_path)
        self.worker.progress.connect(self._on_ocr_progress)
        self.worker.finished.connect(self._on_ocr_finished)
        self.worker.error.connect(self._on_ocr_error)
        self.worker.start()

    def _on_ocr_progress(self, value: int) -> None:
        self.progress_bar.setValue(value)

    def _on_ocr_finished(self, text: str) -> None:
        self.recognize_btn.setEnabled(True)
        self.progress_bar.setValue(100)
        try:
            text = self.parser.autocorrect(text)
            courses = self.parser.parse_courses(text, self.fetch_settings().semester_start)
        except Exception as error:
            self._on_ocr_error(str(error))
            return
            
        self._populate_table(courses)
        self.on_status(f"OCR 状态：完成，识别课程 {len(courses)} 条")
        self.progress_bar.setVisible(False)
        if not courses:
            QMessageBox.information(self, "提示", "未自动解析出课程，请使用“新增一行”或“粘贴文本解析”补录。")

    def _on_ocr_error(self, error_message: str) -> None:
        self.recognize_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.on_status("OCR 状态：失败")
        QMessageBox.critical(self, "OCR失败", error_message)

    def auto_correct(self) -> None:
        for row in range(self.table.rowCount()):
            weeks_item = self.table.item(row, 6)
            if weeks_item is not None:
                weeks_item.setText(weeks_item.text().replace("同", "周").replace(" ", ""))
            odd_even_item = self.table.item(row, 7)
            if odd_even_item is not None:
                value = odd_even_item.text().strip().lower()
                if value in {"", "全部", "all"}:
                    odd_even_item.setText("all")
                elif "单" in value or value == "odd":
                    odd_even_item.setText("odd")
                elif "双" in value or value == "even":
                    odd_even_item.setText("even")
        QMessageBox.information(self, "提示", "自动校正完成")

    def confirm_import(self) -> None:
        courses: list[Course] = []
        settings = self.fetch_settings()
        for row in range(self.table.rowCount()):
            try:
                name = self._required_text(row, 0, "课程名")
                weekday = self._normalize_weekday_value(self._required_text(row, 1, "星期"))
                start_period, end_period = self._normalize_period_range(
                    self._required_text(row, 2, "开始节次"),
                    self._required_text(row, 3, "结束节次"),
                )
                if not 1 <= weekday <= 7:
                    raise ValueError("星期需在 1-7 范围内")
                if start_period > end_period:
                    raise ValueError("开始节次不能大于结束节次")
                odd_even = self._normalize_odd_even_value(
                    (self.table.item(row, 7).text() if self.table.item(row, 7) else "all").strip()
                )
                courses.append(
                    Course(
                        id=None,
                        name=name,
                        weekday=weekday,
                        start_period=start_period,
                        end_period=end_period,
                        location=(self.table.item(row, 4).text() if self.table.item(row, 4) else "").strip(),
                        teacher=(self.table.item(row, 5).text() if self.table.item(row, 5) else "").strip(),
                        weeks=(self.table.item(row, 6).text() if self.table.item(row, 6) else "1-16").strip() or "1-16",
                        odd_even=odd_even,
                        semester_start=settings.semester_start,
                    )
                )
            except ValueError as error:
                QMessageBox.warning(self, "导入校验失败", f"第 {row + 1} 行数据有误：{error}")
                return
            except Exception as error:
                QMessageBox.warning(self, "导入异常", f"第 {row + 1} 行发生错误：{error}")
                return
        if not courses:
            QMessageBox.warning(self, "提示", "没有可导入的课程")
            return
        try:
            self.on_confirm_import(courses)
        except Exception as error:
            QMessageBox.warning(self, "导入失败", f"写入课程时发生错误：{error}")
            return
        QMessageBox.information(self, "提示", "导入成功")
        self.on_status(f"导入状态：成功写入 {len(courses)} 条课程")

    def _populate_table(self, courses: list[Course]) -> None:
        self.table.setRowCount(0)
        for course in courses:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(course.name))
            self.table.setItem(row, 1, QTableWidgetItem(str(course.weekday)))
            self.table.setItem(row, 2, QTableWidgetItem(str(course.start_period)))
            self.table.setItem(row, 3, QTableWidgetItem(str(course.end_period)))
            self.table.setItem(row, 4, QTableWidgetItem(course.location))
            self.table.setItem(row, 5, QTableWidgetItem(course.teacher))
            self.table.setItem(row, 6, QTableWidgetItem(course.weeks))
            self.table.setItem(row, 7, QTableWidgetItem(course.odd_even))

    def add_row(self) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        defaults = ["", "1", "1", "2", "", "", "1-16", "all"]
        for column, value in enumerate(defaults):
            self.table.setItem(row, column, QTableWidgetItem(value))

    def remove_selected_row(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选择一行")
            return
        self.table.removeRow(row)

    def duplicate_selected_row(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选择一行")
            return
        target = self.table.rowCount()
        self.table.insertRow(target)
        for column in range(self.table.columnCount()):
            value = self.table.item(row, column).text() if self.table.item(row, column) else ""
            self.table.setItem(target, column, QTableWidgetItem(value))

    def parse_pasted_text(self) -> None:
        text = self.preview.text().strip()
        clipboard = QApplication.clipboard()
        text = clipboard.text().strip() or text
        if not text:
            QMessageBox.information(self, "提示", "请先复制课表文本到剪贴板")
            return
        settings = self.fetch_settings()
        courses = self.parser.parse_courses(self.parser.autocorrect(text), settings.semester_start)
        if not courses:
            QMessageBox.warning(self, "提示", "未解析出课程，请检查文本格式")
            return
        self._populate_table(courses)
        self.on_status(f"文本解析完成：{len(courses)} 条课程")

    def _required_text(self, row: int, column: int, field_name: str) -> str:
        item = self.table.item(row, column)
        value = item.text().strip() if item else ""
        if not value:
            raise ValueError(f"{field_name}不能为空")
        return value

    def _normalize_weekday_value(self, value: str) -> int:
        weekday = self.parser._normalize_weekday(value)
        if weekday is not None:
            return weekday
        matched = re.search(r"[1-7]", value)
        if matched:
            return int(matched.group())
        raise ValueError("星期需为 1-7 或 周一到周日")

    def _normalize_period_range(self, start_value: str, end_value: str) -> tuple[int, int]:
        start_period, end_period = self.parser._normalize_periods(start_value)
        if start_period is not None and end_period is not None:
            return start_period, end_period
        start_period, end_period = self.parser._normalize_periods(end_value)
        if start_period is not None and end_period is not None:
            return start_period, end_period
        return (
            self._normalize_period_value(start_value, "开始节次"),
            self._normalize_period_value(end_value, "结束节次"),
        )

    @staticmethod
    def _normalize_period_value(value: str, field_name: str) -> int:
        matched = re.search(r"\d+", value)
        if not matched:
            raise ValueError(f"{field_name}需为有效节次")
        return int(matched.group())

    @staticmethod
    def _normalize_odd_even_value(value: str) -> str:
        normalized = value.strip().lower()
        if normalized in {"", "全部", "all"}:
            return "all"
        if "单" in normalized or normalized == "odd":
            return "odd"
        if "双" in normalized or normalized == "even":
            return "even"
        return "all"
