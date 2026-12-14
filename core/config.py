"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
from pathlib import Path
import os
import sys

APP_NAME = "Nexus AI"
APP_ID = "NexusAIChat"
APP_AUTHOR = "PHẠM HỮU TIẾN"
APP_VERSION = "1.0.0"

if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

custom_data_dir = os.environ.get("NEXUS_DATA_DIR")

if custom_data_dir:
    USER_DATA_DIR = Path(custom_data_dir)
else:
    if sys.platform == "win32":
        if getattr(sys, "frozen", False):
            local_root = os.environ.get("LOCALAPPDATA")
            default_dir = Path(local_root) / "NexusAI" / "InstalledData" if local_root else BASE_DIR / "data"
        else:
            app_data_root = os.environ.get("APPDATA")
            default_dir = Path(app_data_root) / APP_ID if app_data_root else BASE_DIR / "data"
    else:
        default_dir = Path.home() / ".local" / "share" / APP_ID

    try:
        default_dir.mkdir(parents=True, exist_ok=True)
        test_file = default_dir / ".perm_check"
        test_file.touch()
        test_file.unlink(missing_ok=True)
        USER_DATA_DIR = default_dir
    except (PermissionError, OSError):
        USER_DATA_DIR = BASE_DIR / "data"

USER_DATA_DIR.mkdir(parents=True, exist_ok=True)

# Mã định danh riêng cho mỗi thư mục dữ liệu. Thư mục mới (lần chạy đầu) nhận mã mới,
# nên API key lưu trong Windows Credential Manager của bản cũ sẽ không bị dùng lại.
# Thư mục dữ liệu cũ (đã có DB nhưng chưa có mã) giữ nguyên key cũ ("legacy").
_INSTALL_ID_FILE = USER_DATA_DIR / ".install_id"
try:
    if _INSTALL_ID_FILE.exists():
        INSTALL_ID = _INSTALL_ID_FILE.read_text(encoding="utf-8").strip() or "legacy"
    else:
        if (USER_DATA_DIR / "nexus_chat.db").exists():
            INSTALL_ID = "legacy"
        else:
            import uuid
            INSTALL_ID = uuid.uuid4().hex
        _INSTALL_ID_FILE.write_text(INSTALL_ID, encoding="utf-8")
except OSError:
    INSTALL_ID = "legacy"

DB_PATH = USER_DATA_DIR / "nexus_chat.db"
SETTINGS_PATH = USER_DATA_DIR / "settings.json"
BACKUP_DIR = USER_DATA_DIR / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

UI_DIR = BASE_DIR / "ui"
ASSETS_DIR = BASE_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"

LOGS_DIR = USER_DATA_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOGS_DIR / "nexus_chat.log"
