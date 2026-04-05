from __future__ import annotations


def build_stylesheet(theme: str) -> str:
    is_dark = theme == "dark"
    background = "#111827" if is_dark else "#F9FAFB"
    panel = "#1F2937" if is_dark else "#FFFFFF"
    text = "#F3F4F6" if is_dark else "#111827"
    muted = "#9CA3AF" if is_dark else "#6B7280"
    border = "#374151" if is_dark else "#E5E7EB"
    accent = "#2563EB"
    return f"""
    QWidget {{
        font-family: 'Microsoft YaHei';
        font-size: 14px;
        color: {text};
    }}
    QMainWindow, #root {{
        background: {background};
    }}
    #header {{
        min-height: 56px;
        max-height: 56px;
        background: {panel};
        border-bottom: 1px solid {border};
    }}
    #statusBar {{
        min-height: 32px;
        max-height: 32px;
        background: {panel};
        border-top: 1px solid {border};
        color: {muted};
        font-size: 12px;
    }}
    #sidebar {{
        min-width: 256px;
        max-width: 256px;
        background: qlineargradient(spread:pad, x1:0, y1:0, x2:0, y2:1, stop:0 #2563EB, stop:1 #1D4ED8);
    }}
    QPushButton[nav='true'] {{
        border: none;
        border-radius: 10px;
        padding: 12px 16px;
        text-align: left;
        color: #DBEAFE;
        background: transparent;
        font-weight: 600;
    }}
    QPushButton[nav='true']:checked {{
        background: white;
        color: #2563EB;
    }}
    QPushButton[nav='true']:hover {{
        background: rgba(255, 255, 255, 0.2);
    }}
    QFrame[card='true'] {{
        background: {panel};
        border: 1px solid {border};
        border-radius: 10px;
    }}
    QPushButton[primary='true'] {{
        background: {accent};
        color: white;
        border-radius: 8px;
        border: 1px solid {accent};
        padding: 8px 12px;
        font-weight: 600;
    }}
    QPushButton[primary='true']:hover {{
        background: #1D4ED8;
    }}
    QLineEdit, QComboBox, QDateTimeEdit, QSpinBox {{
        background: {panel};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 6px 8px;
    }}
    QTableWidget {{
        background: {panel};
        border: 1px solid {border};
        border-radius: 8px;
        gridline-color: {border};
    }}
    """
