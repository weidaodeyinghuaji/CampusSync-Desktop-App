import sys
from pathlib import Path
from PySide6.QtCore import QSettings

APP_NAME = "校园日程助手"
ORGANIZATION_NAME = "CampusSync"

def get_data_root() -> Path:
    """获取持久化数据根目录，优先从系统设置读取"""
    settings = QSettings(ORGANIZATION_NAME, APP_NAME)
    saved_path = settings.value("data_root", "")
    
    if saved_path:
        path = Path(saved_path)
    else:
        # 默认路径
        if sys.platform == "win32":
            import os
            path = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local")) / ORGANIZATION_NAME
        else:
            path = Path.home() / f".{ORGANIZATION_NAME.lower()}"
    
    path.mkdir(parents=True, exist_ok=True)
    return path

DATA_ROOT = get_data_root()
BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
ICON_DIR = ASSETS_DIR / "icons"

# 数据与日志目录
DATA_DIR = DATA_ROOT / "data"
LOG_DIR = DATA_ROOT / "logs"
DB_FILE = DATA_DIR / "campus_schedule.db"
EXPORT_DIR = DATA_ROOT / "exports"

# 确保子目录存在
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
