import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem

from campussync_desktop.models import Settings
from campussync_desktop.services.ocr_service import OcrService
from campussync_desktop.ui.pages.import_page import ImportPage


def _ensure_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_auto_ocr_prefers_local_on_windows(monkeypatch) -> None:
    service = OcrService(engine="auto")
    monkeypatch.setattr("campussync_desktop.services.ocr_service.os.name", "nt")
    calls: list[str] = []

    def fake_local(image_path, progress_callback=None) -> str:
        calls.append("local")
        return "本地 OCR"

    def fake_windows(image_path) -> str:
        calls.append("windows")
        return "系统 OCR"

    monkeypatch.setattr(service, "_recognize_with_tesseract", fake_local)
    monkeypatch.setattr(service, "_recognize_with_windows_native", fake_windows)

    result = service.recognize_text(__file__)

    assert result == "本地 OCR"
    assert calls == ["local"]


def test_auto_ocr_falls_back_to_windows_native_on_windows(monkeypatch) -> None:
    service = OcrService(engine="auto")
    monkeypatch.setattr("campussync_desktop.services.ocr_service.os.name", "nt")
    calls: list[str] = []

    def fake_local(image_path, progress_callback=None) -> str:
        calls.append("local")
        raise RuntimeError("本地 OCR 不可用")

    def fake_windows(image_path) -> str:
        calls.append("windows")
        return "系统 OCR"

    monkeypatch.setattr(service, "_recognize_with_tesseract", fake_local)
    monkeypatch.setattr(service, "_recognize_with_windows_native", fake_windows)

    result = service.recognize_text(__file__)

    assert result == "系统 OCR"
    assert calls == ["local", "windows"]


def test_import_page_confirm_import_accepts_ocr_style_values(monkeypatch) -> None:
    _ensure_app()
    imported = {}

    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: None)

    page = ImportPage(
        lambda courses: imported.setdefault("courses", courses),
        lambda message: None,
        lambda: Settings(),
    )
    page.table.setRowCount(1)
    values = ["高数", "周一", "第1节", "第2节", "教一101", "张老师", "1-16周", "单周"]
    for column, value in enumerate(values):
        page.table.setItem(0, column, QTableWidgetItem(value))

    page.confirm_import()

    courses = imported["courses"]
    assert len(courses) == 1
    assert courses[0].weekday == 1
    assert courses[0].start_period == 1
    assert courses[0].end_period == 2
    assert courses[0].odd_even == "odd"


def test_local_python_ocr_supports_three_value_runtime_response(monkeypatch, tmp_path) -> None:
    service = OcrService(engine="local")

    class FakeRapidOCR:
        def __call__(self, image):
            return (
                [
                    (
                        [[0, 0], [10, 0], [10, 10], [0, 10]],
                        "高数",
                        0.99,
                        "extra",
                    )
                ],
                [0.01, 0.02],
                {"engine": "rapidocr"},
            )

    monkeypatch.setattr("campussync_desktop.services.ocr_service.RapidOCR", lambda: FakeRapidOCR())
    monkeypatch.setattr(service, "preprocess", lambda image_path: [Image.new("RGB", (20, 20), "white")])

    result = service.recognize_text(tmp_path / "schedule.png")

    assert result == "高数"
