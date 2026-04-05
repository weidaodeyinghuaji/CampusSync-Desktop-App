from __future__ import annotations

import json
from typing import Callable

from PySide6.QtCore import QDate, QUrl, Qt, QSettings
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QLineEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QScrollArea,
)

from campussync_desktop.models import Settings
from campussync_desktop.constants import DATA_ROOT, ORGANIZATION_NAME, APP_NAME
from campussync_desktop.services.calendar_service import CalendarService
from campussync_desktop.services.ocr_service import OcrService


CLOUD_TEMPLATES: dict[str, dict[str, str]] = {
    "openai": {
        "endpoint": "https://api.openai.com/v1/chat/completions",
        "model": "gpt-4o-mini",
        "signup": "https://platform.openai.com/signup",
    },
    "tongyi": {
        "endpoint": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "model": "qwen-vl-max-latest",
        "signup": "https://dashscope.aliyun.com/",
    },
    "zhipu": {
        "endpoint": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "model": "glm-4v-plus",
        "signup": "https://open.bigmodel.cn/",
    },
    "custom": {
        "endpoint": "",
        "model": "",
        "signup": "",
    },
}


class SettingsPage(QWidget):
    def __init__(
        self,
        get_settings: Callable[[], Settings],
        save_settings: Callable[[Settings], None],
        on_theme_changed: Callable[[str], None],
        on_language_changed: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.get_settings = get_settings
        self.save_settings = save_settings
        self.on_theme_changed = on_theme_changed
        self.on_language_changed = on_language_changed
        self.semester_start = QDateEdit()
        self.total_weeks = QSpinBox()
        self.total_weeks.setRange(1, 40)
        self.week_rule_hint = QLabel("当前周次将根据学期开始日期自动计算。")
        self.week_rule_hint.setWordWrap(True)
        self.ocr_engine = QComboBox()
        self.ocr_engine.addItems(["auto", "local", "windows_native", "cloud_vision"])
        self.ocr_language = QComboBox()
        self.ocr_language.addItems(["zh", "en", "mixed"])
        self.cloud_provider = QComboBox()
        self.cloud_provider.addItems(["openai", "tongyi", "zhipu", "custom"])
        self.cloud_provider.currentTextChanged.connect(self.on_provider_changed)
        self.cloud_api_url = QLineEdit()
        self.cloud_api_url.setPlaceholderText("https://api.example.com/v1/chat/completions")
        self.cloud_api_key = QLineEdit()
        self.cloud_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.cloud_api_key.setPlaceholderText("输入云端 AI API Key")
        self.cloud_model = QLineEdit()
        self.cloud_model.setPlaceholderText("模型名（可自动填充）")
        self.cloud_signup_link = QLabel("")
        self.cloud_signup_link.setOpenExternalLinks(True)
        self.cloud_signup_link.setWordWrap(True)
        self.remind_enabled = QCheckBox("开启桌面提醒")
        self.remind_daily_schedule = QCheckBox("开启每日课程提醒")
        self.remind_ddl = QCheckBox("开启DDL提醒")
        self.remind_minutes = QSpinBox()
        self.remind_minutes.setRange(5, 1440)
        self.export_path = QLabel("")
        self.export_path.setWordWrap(True)
        self.data_root_path = QLabel(str(DATA_ROOT))
        self.data_root_path.setWordWrap(True)
        self.theme = QComboBox()
        self.theme.addItems(["light", "dark"])
        self.language = QComboBox()
        self.language.addItems(["zh", "en"])
        self.period_table = QTableWidget(10, 3)
        self.period_table.setHorizontalHeaderLabels(["节次", "开始时间", "结束时间"])
        self._build_ui()
        self.load()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        
        container = QWidget()
        scroll_layout = QVBoxLayout(container)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        
        frame = QFrame()
        frame.setProperty("card", "true")
        layout = QVBoxLayout(frame)
        form = QFormLayout()
        
        # 使用 setFieldGrowthPolicy 防止挤压
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        
        form.addRow("学期开始", self.semester_start)
        form.addRow("学期总周数", self.total_weeks)
        form.addRow("周次规则", self.week_rule_hint)
        form.addRow("OCR引擎", self.ocr_engine)
        form.addRow("OCR语言", self.ocr_language)
        form.addRow("云端服务商", self.cloud_provider)
        form.addRow("云端AI地址", self.cloud_api_url)
        form.addRow("云端AI密钥", self.cloud_api_key)
        form.addRow("云端模型", self.cloud_model)
        form.addRow("注册链接", self.cloud_signup_link)
        form.addRow("", self.remind_enabled)
        form.addRow("", self.remind_daily_schedule)
        form.addRow("", self.remind_ddl)
        form.addRow("提前提醒(分钟)", self.remind_minutes)
        export_wrap = QHBoxLayout()
        choose_export = QPushButton("选择导出目录")
        choose_export.clicked.connect(self.choose_export_path)
        export_wrap.addWidget(self.export_path, 1)
        export_wrap.addWidget(choose_export)
        export_widget = QWidget()
        export_widget.setLayout(export_wrap)
        form.addRow("默认导出目录", export_widget)
        
        data_root_wrap = QHBoxLayout()
        choose_data_root = QPushButton("更改存储路径")
        choose_data_root.clicked.connect(self.choose_data_root_path)
        open_data_root = QPushButton("打开存储目录")
        open_data_root.clicked.connect(self.open_data_root_path)
        data_root_wrap.addWidget(self.data_root_path, 1)
        data_root_wrap.addWidget(choose_data_root)
        data_root_wrap.addWidget(open_data_root)
        data_root_widget = QWidget()
        data_root_widget.setLayout(data_root_wrap)
        form.addRow("数据存储路径", data_root_widget)

        form.addRow("主题", self.theme)
        form.addRow("语言", self.language)
        layout.addLayout(form)
        layout.addWidget(QLabel("节次时间配置"))
        
        self.period_table.setMinimumHeight(350)
        layout.addWidget(self.period_table)
        
        scroll_layout.addWidget(frame)
        scroll_area.setWidget(container)
        root.addWidget(scroll_area)
        
        buttons = QHBoxLayout()
        save = QPushButton("保存设置")
        save.setProperty("primary", "true")
        save.clicked.connect(self.save)
        buttons.addStretch()
        buttons.addWidget(save)
        root.addLayout(buttons)

    def load(self) -> None:
        settings = self.get_settings()
        self.semester_start.setDate(settings_date(settings.semester_start))
        self.total_weeks.setValue(getattr(settings, "total_weeks", 20))
        engine = "cloud_vision" if settings.ocr_engine == "online" else settings.ocr_engine
        self.ocr_engine.setCurrentText(engine)
        self.ocr_language.setCurrentText(settings.ocr_language)
        self.cloud_provider.setCurrentText(settings.cloud_provider or "openai")
        self.cloud_api_url.setText(settings.cloud_api_url)
        self.cloud_api_key.setText(settings.cloud_api_key)
        self.cloud_model.setText(settings.cloud_model)
        self.refresh_signup_link(self.cloud_provider.currentText())
        self.remind_enabled.setChecked(settings.remind_enabled)
        self.remind_daily_schedule.setChecked(settings.remind_daily_schedule)
        self.remind_ddl.setChecked(settings.remind_ddl)
        self.remind_minutes.setValue(settings.remind_minutes)
        self.export_path.setText(settings.export_path or "未设置")
        self.theme.setCurrentText(settings.theme)
        self.language.setCurrentText(settings.language)
        period_map = CalendarService.period_map(settings)
        for index in range(10):
            period = index + 1
            start, end = period_map.get(period, ("08:00", "08:45"))
            self.period_table.setItem(index, 0, QTableWidgetItem(str(period)))
            self.period_table.setItem(index, 1, QTableWidgetItem(start))
            self.period_table.setItem(index, 2, QTableWidgetItem(end))

    def save(self) -> None:
        period_map: dict[str, list[str]] = {}
        for row in range(self.period_table.rowCount()):
            period = self.period_table.item(row, 0).text()
            start = self.period_table.item(row, 1).text()
            end = self.period_table.item(row, 2).text()
            period_map[period] = [start, end]
        settings = Settings(
            semester_start=self.semester_start.date().toString("yyyy-MM-dd"),
            total_weeks=self.total_weeks.value(),
            current_week=1,
            auto_calculate_week=True,
            ocr_engine=self.ocr_engine.currentText(),
            ocr_language=self.ocr_language.currentText(),
            cloud_provider=self.cloud_provider.currentText(),
            cloud_api_url=self.cloud_api_url.text().strip(),
            cloud_api_key=self.cloud_api_key.text().strip(),
            cloud_model=self.cloud_model.text().strip(),
            remind_enabled=self.remind_enabled.isChecked(),
            remind_minutes=self.remind_minutes.value(),
            remind_daily_schedule=self.remind_daily_schedule.isChecked(),
            remind_ddl=self.remind_ddl.isChecked(),
            export_path="" if self.export_path.text() == "未设置" else self.export_path.text(),
            theme=self.theme.currentText(),
            language=self.language.currentText(),
            period_config_json=json.dumps(period_map, ensure_ascii=False),
        )
        self.save_settings(settings)
        self.on_theme_changed(settings.theme)
        self.on_language_changed(settings.language)
        QMessageBox.information(self, "提示", "设置已保存")

    def choose_export_path(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择默认导出目录", "")
        if not directory:
            return
        self.export_path.setText(directory)

    def choose_data_root_path(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择数据存储目录", str(DATA_ROOT))
        if not directory:
            return
        
        reply = QMessageBox.question(
            self, 
            "确认更改", 
            f"确定将数据存储路径更改为：\n{directory}\n\n注意：更改将在重启软件后生效。您需要手动将旧路径下的数据移动到新路径，或者在新路径开始全新使用。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            settings = QSettings(ORGANIZATION_NAME, APP_NAME)
            settings.setValue("data_root", directory)
            self.data_root_path.setText(directory)
            QMessageBox.information(self, "提示", "设置已保存，请重启软件以使更改生效。")

    def open_data_root_path(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_ROOT)))

    def on_provider_changed(self, provider: str) -> None:
        template = CLOUD_TEMPLATES.get(provider, CLOUD_TEMPLATES["custom"])
        if provider != "custom":
            if not self.cloud_api_url.text().strip() or self.cloud_api_url.text().strip() in {
                CLOUD_TEMPLATES["openai"]["endpoint"],
                CLOUD_TEMPLATES["tongyi"]["endpoint"],
                CLOUD_TEMPLATES["zhipu"]["endpoint"],
            }:
                self.cloud_api_url.setText(template["endpoint"])
            if not self.cloud_model.text().strip() or self.cloud_model.text().strip() in {
                CLOUD_TEMPLATES["openai"]["model"],
                CLOUD_TEMPLATES["tongyi"]["model"],
                CLOUD_TEMPLATES["zhipu"]["model"],
            }:
                self.cloud_model.setText(template["model"])
        self.refresh_signup_link(provider)

    def refresh_signup_link(self, provider: str) -> None:
        link = CLOUD_TEMPLATES.get(provider, CLOUD_TEMPLATES["custom"]).get("signup", "")
        if link:
            self.cloud_signup_link.setText(f'<a href="{link}">{link}</a>')
        else:
            self.cloud_signup_link.setText("自定义服务商无需固定注册链接")

def settings_date(raw: str):
    return QDate.fromString(raw, "yyyy-MM-dd")
